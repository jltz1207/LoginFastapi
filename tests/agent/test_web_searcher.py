"""web_searcher when Tavily fails: the turn keeps its documents and still gets an answer.

The failure is raised inside the real TavilySearchResults tool, which swallows it and
returns repr(exc) as a string. No network, LLM, Chroma or DB is touched.
"""

import asyncio

import pytest
from langchain_community.utilities.tavily_search import TavilySearchAPIWrapper
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableLambda

from app.agent.graphs import lookup_rag
from app.agent.nodes import searcher
from app.agent.state import Chunk, LookupAgentState

KEPT = Chunk(chunk_id="doc:0", content="退款期限為 30 天")


def _state(**overrides):
    values = dict(
        user_id="u", tenant_id="t", knowledge_base_id="kb", query="退款期限？",
        chat_history=[HumanMessage("退款期限？")], documents=[KEPT],
    )
    return LookupAgentState(**{**values, **overrides})


@pytest.fixture
def tavily_down(monkeypatch):
    async def fail(self, *args, **kwargs):
        raise RuntimeError("Error 432: usage limit exceeded")

    monkeypatch.setenv("TAVILY_API_KEY", "dummy")
    monkeypatch.setattr(TavilySearchAPIWrapper, "raw_results_async", fail)


@pytest.fixture
def warnings(monkeypatch):
    events = []
    monkeypatch.setattr(searcher.logger, "warning", lambda event, **kw: events.append(event))
    return events


def _search(monkeypatch, result):
    async def search(max_results, query):
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(searcher, "tavily_web_search", search)
    return asyncio.run(searcher.web_searcher(_state()))


def test_results_become_documents(monkeypatch, warnings):
    out = _search(monkeypatch, [{"title": "T", "content": "C", "url": "https://example.com"}])

    (chunk,) = out["documents"]
    assert (chunk.content, chunk.source) == ("T\nC", "https://example.com")
    assert warnings == []


@pytest.mark.parametrize(
    "result",
    ["HTTPError('432')", None, {"error": "x"}, ["oops"], ValueError("TAVILY_API_KEY is missing")],
    ids=["error-string", "none", "dict", "list-of-strings", "raises"],
)
def test_failed_search_keeps_the_current_documents(monkeypatch, warnings, result):
    assert "documents" not in _search(monkeypatch, result)
    assert warnings == ["agent.web_search_failed"]


def test_empty_result_list_keeps_the_current_documents(monkeypatch, warnings):
    assert "documents" not in _search(monkeypatch, [])
    assert warnings == []


def test_malformed_entries_are_skipped(monkeypatch, warnings):
    out = _search(monkeypatch, ["oops", {"title": "no content"}, {"content": "C"}])

    assert [(c.content, c.source) for c in out["documents"]] == [("C", "")]


def test_lookup_graph_still_answers_when_tavily_is_down(monkeypatch, tavily_down):
    seen = []

    async def retrieve(state):
        return {"documents": [KEPT]}

    def answer(messages):
        seen.append(messages)
        return AIMessage("30 天內可退款")

    monkeypatch.setattr(lookup_rag, "retrieval_execution", retrieve)
    monkeypatch.setattr(lookup_rag, "grader_execution", lambda state: {"grade": 2})
    monkeypatch.setattr(
        lookup_rag, "rewriter_execution",
        lambda state: {"loop_count": state.loop_count + 1, "standalone_query": state.query},
    )
    monkeypatch.setattr(lookup_rag.LLMFactory, "get_model", lambda tools=None: RunnableLambda(answer))
    graph = lookup_rag.LookupRagGraphFactory.build(checkpointer=None)

    out = asyncio.run(graph.ainvoke(_state(documents=[])))

    assert out["chat_history"][-1].content == "30 天內可退款"
    assert out["documents"] == [KEPT]
    (prompt,) = seen
    assert KEPT.content in prompt[-1].content
