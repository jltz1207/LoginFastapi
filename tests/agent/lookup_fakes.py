"""The real LOOKUP graph with a scripted model and no retrieval, grading or web access."""

from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import tool
from langgraph.checkpoint.memory import MemorySaver

from app.agent.graphs import lookup_rag
from app.agent.runtime_config import get_agent_config
from app.agent.state import Chunk, LookupAgentState


def weight(messages) -> int:
    """Fake token count: 1 token per 4 characters."""
    return sum(len(str(m.content)) for m in messages) // 4


class ScriptedLLM:
    """Plays `replies` in order ("search" requests a web search, anything else is an answer),
    records every prompt and reports the prompt's size as `usage_metadata`."""

    def __init__(self):
        self.replies = []
        self.prompts = []

    async def ainvoke(self, messages, *args, **kwargs):
        self.prompts.append(list(messages))
        reply = self.replies.pop(0)
        usage = {"input_tokens": weight(messages), "output_tokens": 0, "total_tokens": weight(messages)}
        if reply != "search":
            return AIMessage(content=reply, usage_metadata=usage)
        call = {"name": "fake_search", "args": {"query": "q"}, "id": f"call-{len(self.prompts)}"}
        return AIMessage(content="", tool_calls=[call], usage_metadata=usage)


class LookupThread:
    """One conversation thread on the LOOKUP graph."""

    def __init__(self, monkeypatch, search_result="web result"):
        self.llm = ScriptedLLM()
        self.searches = 0

        @tool
        def fake_search(query: str) -> str:
            """Search the web."""
            self.searches += 1
            return search_result

        async def retrieve(state):
            return {"documents": [Chunk(chunk_id="d", content="doc")], "tool_calls_count": 0, "token_count": 0}

        monkeypatch.setattr(lookup_rag.LLMFactory, "get_model", lambda *args, **kwargs: self.llm)
        monkeypatch.setattr(lookup_rag, "retrieval_execution", retrieve)
        monkeypatch.setattr(lookup_rag, "grader_execution", lambda state: {"grade": 10})
        self.graph = lookup_rag.LookupRagGraphFactory.build(MemorySaver(), tools=[fake_search])
        self.config = get_agent_config("u", "k")

    async def ask(self, question, *replies) -> dict:
        self.llm.replies = list(replies)
        state = LookupAgentState(
            user_id="u", tenant_id="t", knowledge_base_id="k", query=question,
            chat_history=[HumanMessage(content=question)],
        )
        return await self.graph.ainvoke(state, self.config)
