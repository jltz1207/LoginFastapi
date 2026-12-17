"""LOOKUP on long threads: bounded prompts, working web search, untouched checkpoint."""

import asyncio

import pytest
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.prompt_values import ChatPromptValue
from lookup_fakes import LookupThread

from app.agent.history import PRIOR_MESSAGES_LIMIT
from app.agent.nodes import rewriter
from app.agent.state import LookupAgentState
from app.core.config import settings

FIXED_MESSAGES = 2  # the system prompt and the final question with its context


def assert_valid_tool_sequence(prompt):
    """Every tool request is followed by exactly its replies, and no reply stands alone."""
    expected = []
    for message in prompt:
        if message.type == "tool":
            assert message.tool_call_id in expected
            expected.remove(message.tool_call_id)
        else:
            assert not expected
            expected = [call["id"] for call in getattr(message, "tool_calls", [])]
    assert not expected


def test_prompt_stops_growing_and_the_checkpoint_stays_whole(monkeypatch):
    thread = LookupThread(monkeypatch)

    async def run():
        for n in range(30):
            state = await thread.ask(f"q{n}", "answer")
        return state

    state = asyncio.run(run())

    sizes = [len(p) for p in thread.llm.prompts]
    assert max(sizes) == sizes[-1] == FIXED_MESSAGES + PRIOR_MESSAGES_LIMIT + 1
    assert len(state["chat_history"]) == 60


@pytest.mark.parametrize("turns,answer_chars", [(60, 2_000), (3, 60_000)])
def test_web_search_still_runs_on_a_long_thread(monkeypatch, turns, answer_chars):
    """The second case is over MAX_TOKENS with only the kept messages."""
    assert turns * answer_chars / 4 > settings.MAX_TOKENS
    thread = LookupThread(monkeypatch)

    async def run():
        for n in range(turns):
            await thread.ask(f"q{n}", "a" * answer_chars)
        return await thread.ask("needs the web", "search", "from the web")

    state = asyncio.run(run())

    assert thread.searches == 1
    assert state["chat_history"][-1].content == "from the web"


def test_this_turns_own_tokens_still_exhaust_the_budget(monkeypatch):
    """Leaving earlier turns out must not disable the token budget itself."""
    thread = LookupThread(monkeypatch, search_result="r" * 60_000)
    config = thread.config["configurable"]["budget_limits"]
    config["max_tool_result_chars"] = 60_000
    config["max_tokens"] = 10_000

    state = asyncio.run(thread.ask("q", "search", "search", "final"))

    assert thread.searches == 1
    assert state["chat_history"][-1].content == "final"


def test_tool_loops_and_finalize_send_valid_prompts_on_a_long_thread(monkeypatch):
    thread = LookupThread(monkeypatch)
    over_budget = ["search"] * (settings.MAX_TOOL_CALLS + 1)

    async def run():
        for n in range(6):
            await thread.ask(f"loop {n}", "search", "search", "answer")
            await thread.ask(f"finalize {n}", *over_budget, "final")
            await thread.ask(f"plain {n}", "answer")
        before = thread.searches
        state = await thread.ask("last", *over_budget, "final")
        return state, thread.searches - before

    state, searches = asyncio.run(run())

    assert searches == settings.MAX_TOOL_CALLS
    for prompt in thread.llm.prompts:
        assert_valid_tool_sequence(prompt)
    # `finalize` sees every tool round of the current turn, including the skipped call's stub
    finalize_prompt = thread.llm.prompts[-1]
    current = finalize_prompt[[m.content for m in finalize_prompt].index("last") :]
    assert [m.type for m in current] == ["human"] + ["ai", "tool"] * len(over_budget) + ["human"]
    assert len(finalize_prompt) - len(current) <= 1 + PRIOR_MESSAGES_LIMIT
    assert_valid_tool_sequence(state["chat_history"])


def test_rewriter_prompt_is_bounded(monkeypatch):
    prompts = []

    def llm(prompt: ChatPromptValue):
        prompts.append(prompt.to_messages())
        return AIMessage("rewritten")

    monkeypatch.setattr(rewriter.LLMFactory, "get_model", lambda: llm)
    history = [m for n in range(30) for m in (HumanMessage(f"q{n}"), AIMessage(f"a{n}"))]
    state = LookupAgentState(
        user_id="u", tenant_id="t", knowledge_base_id="k", query="now", chat_history=[*history, HumanMessage("now")]
    )

    assert rewriter.rewriter_execution(state)["standalone_query"] == "rewritten"
    assert len(prompts[0]) == FIXED_MESSAGES + PRIOR_MESSAGES_LIMIT + 1
