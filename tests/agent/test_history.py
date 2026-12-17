"""What part of a long thread reaches the LLM (app/agent/history.py)."""

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from app.agent.history import PRIOR_MESSAGES_LIMIT, split_history, tokens_without_prior


def qa(n):
    return [HumanMessage(f"q{n}"), AIMessage(f"a{n}")]


def tool_turn(n, calls=1):
    """A question, one round of `calls` parallel tool calls, and the answer."""
    ids = [f"{n}-{i}" for i in range(calls)]
    return [
        HumanMessage(f"q{n}"),
        AIMessage("", tool_calls=[{"name": "search", "args": {}, "id": i} for i in ids]),
        *[ToolMessage("result", tool_call_id=i) for i in ids],
        AIMessage(f"a{n}"),
    ]


def contents(messages):
    return [m.content for m in messages]


def test_empty_history():
    assert split_history([]) == ([], [])


def test_short_thread_is_sent_whole():
    earlier, current = tool_turn(1), [HumanMessage("now")]

    assert split_history(earlier + current) == (earlier, current)


def test_only_recent_prior_messages_are_kept():
    history = [m for n in range(50) for m in qa(n)] + [HumanMessage("now")]

    prior, current = split_history(history)

    assert contents(prior) == ["q47", "a47", "q48", "a48", "q49", "a49"]
    assert contents(current) == ["now"]


def test_current_turn_is_never_cut():
    earlier, current = qa(1), tool_turn(9, calls=20)[:-1]

    assert split_history(earlier + current) == (earlier, current)


def test_prior_turn_larger_than_the_limit_keeps_its_question_and_answer():
    prior, _ = split_history(qa(1) + tool_turn(2, calls=PRIOR_MESSAGES_LIMIT) + [HumanMessage("now")])

    assert contents(prior) == ["q1", "a1", "q2", "a2"]


def test_tool_calls_left_dangling_by_a_crashed_run_are_not_sent():
    crashed = tool_turn(1)[:2]

    prior, _ = split_history(crashed + qa(2) + [HumanMessage("now")])

    assert contents(prior) == ["q1", "q2", "a2"]


@pytest.mark.parametrize("calls", range(1, 8))
@pytest.mark.parametrize("plain_turns", range(4))
def test_prior_messages_are_always_a_valid_sequence(calls, plain_turns):
    turns = [tool_turn(n, calls) for n in range(4)] + [qa(n) for n in range(4, 4 + plain_turns)]
    prior, _ = split_history([m for turn in turns for m in turn] + [HumanMessage("now")])

    assert 0 < len(prior) <= PRIOR_MESSAGES_LIMIT
    assert prior[0].type == "human"
    requested = [c["id"] for m in prior for c in getattr(m, "tool_calls", [])]
    assert requested == [m.tool_call_id for m in prior if m.type == "tool"]


def test_input_is_not_modified():
    history = tool_turn(1, calls=9) + [HumanMessage("now")]
    before = list(history)

    split_history(history)

    assert history == before


def test_prior_share_is_taken_out_of_the_token_count():
    prior, rest = [AIMessage("a" * 300)], [HumanMessage("b" * 100)]
    usage = {"input_tokens": 1000, "output_tokens": 50, "total_tokens": 1050}

    assert tokens_without_prior(usage, prior + rest, prior) == 300
    assert tokens_without_prior(usage, rest, []) == 1050
    assert tokens_without_prior({}, prior + rest, prior) == 0
