from app.agent.state import Chunk, LookupAgentState
from app.agent.tools.web_search import tavily_web_search
from app.core.logging import get_logger

logger = get_logger(__name__)


async def web_searcher(state: LookupAgentState) -> dict:
    """Replace `documents` with web results; on failure keep them and let the graph go on.

    TavilySearchResults does not raise when the request fails: it returns repr(exc) as a
    string. It does raise when it cannot be built, e.g. without TAVILY_API_KEY.
    """
    query = state.standalone_query or state.resolved_query or state.query
    try:
        results = await tavily_web_search(max_results=5, query=query)
    except Exception as exc:
        logger.warning("agent.web_search_failed", error=repr(exc)[:500])
        return {}

    valid = [r for r in results if isinstance(r, dict) and r.get("content")] if isinstance(results, list) else []
    if not valid:
        if results != []:  # an empty list is a search that worked and found nothing
            logger.warning("agent.web_search_failed", error=repr(results)[:500])
        return {}
    return {
        "documents": [
            Chunk(
                chunk_id=None,
                content="\n".join(part for part in (r.get("title"), r["content"]) if part),
                source=r.get("url") or "",
            )
            for r in valid
        ]
    }
