"""How much of a thread's checkpointed `chat_history` goes into a prompt.

The checkpointer keeps every message of a thread, so sending `chat_history` as it is
makes each turn more expensive than the last one. These helpers only shape what the LLM
receives; nothing here changes the checkpoint.
"""

from langchain_core.messages import BaseMessage

# Messages from before the current turn that any LLM call may see (resolver, router, LOOKUP).
PRIOR_MESSAGES_LIMIT = 6


def split_history(chat_history: list[BaseMessage]) -> tuple[list[BaseMessage], list[BaseMessage]]:
    """`(prior, current)`: the recent messages of earlier turns, and the whole current turn.

    `prior` has at most `PRIOR_MESSAGES_LIMIT` messages and is cut between turns, never
    inside one: providers reject an `AIMessage` with `tool_calls` whose `ToolMessage`s are
    missing, a `ToolMessage` without its request, and (Gemini) a tool request that does not
    follow a user message. An earlier turn that does not fit, or whose tool calls were never
    answered because the run died, is reduced to its question and answer.

    The current turn is never cut. It starts at the last `HumanMessage`.
    """
    turns = _split_turns(chat_history)
    if not turns:
        return [], []

    prior: list[BaseMessage] = []
    for turn in reversed(turns[:-1]):
        room = PRIOR_MESSAGES_LIMIT - len(prior)
        if len(turn) > room or not _tool_calls_answered(turn):
            turn = _without_tool_exchanges(turn)
        if len(turn) > room:
            break
        prior = turn + prior
    return prior, turns[-1]


def tokens_without_prior(usage: dict, prompt: list[BaseMessage], prior: list[BaseMessage]) -> int:
    """The tokens of one LLM call, minus the part of the prompt taken by earlier turns.

    The per-turn budget must not depend on how long the earlier answers were. Providers
    only report the size of the whole prompt, so the share of `prior` is estimated by size.
    """
    total_tokens = usage.get("total_tokens", 0)
    prompt_size = _size(prompt)
    if not prior or not prompt_size:
        return total_tokens
    return total_tokens - round(usage.get("input_tokens", 0) * _size(prior) / prompt_size)


def _split_turns(chat_history: list[BaseMessage]) -> list[list[BaseMessage]]:
    turns: list[list[BaseMessage]] = []
    for message in chat_history:
        if message.type == "human" or not turns:
            turns.append([])
        turns[-1].append(message)
    return turns


def _tool_calls_answered(turn: list[BaseMessage]) -> bool:
    requested = {call["id"] for message in turn for call in getattr(message, "tool_calls", None) or []}
    answered = {message.tool_call_id for message in turn if message.type == "tool"}
    return requested == answered


def _without_tool_exchanges(turn: list[BaseMessage]) -> list[BaseMessage]:
    return [m for m in turn if m.type != "tool" and not getattr(m, "tool_calls", None)]


def _size(messages: list[BaseMessage]) -> int:
    # UTF-8 bytes: a CJK character is 3 bytes and about one token, 4 ASCII letters are 4 bytes
    # and about one token, so bytes track tokens in both far better than characters do
    return sum(
        len(f"{message.content}{getattr(message, 'tool_calls', None) or ''}".encode()) for message in messages
    )
