import json
import uuid
from typing import AsyncGenerator

from fastapi import APIRouter, Query
from fastapi.params import Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.agent.dependencies import build_initial_state, get_compiled_graph
from app.agent.runtime_config import get_agent_config
from app.agent.state import Chunk
from app.core.logging import get_logger
from app.db.session import get_db, get_db_ctx
from app.models.asistantMessage import AsistantMessage, RoleEnum
from app.models.user import User
from app.routing.branches.common import FINAL_ANSWER_TAG
from app.schemas.chats import ChatMessageResponse, ChatRequestModel
from app.services.chatSources import build_sources, fetch_filenames, ids_without_filename
from app.services.jwtService import getCurrentUser
from app.services.knowledgeBaseService import get_owned_knowledge_base

from langgraph.graph.state import CompiledStateGraph

router = APIRouter(tags=["Chats"])
logger = get_logger(__name__)
# node names whose start we surface to the client as a lightweight status update
STATUS_NODES = {
    # LOOKUP graph (also the `lookup` branch of the routed graph)
    "retrieve_docs", "grade_docs", "rewrite_question", "web_searcher", "generate", "finalize",
    # routed graph
    "resolve", "route", "global", "metadata", "multi_hop", "no_retrieval", "meta",
}
# routed graph: the node that decides the route; its end is surfaced as a `route` event
ROUTE_NODE = "route"
# nodes that produce the user-facing answer; `finalize` takes over when the tool budget runs out
ANSWER_NODES = ("generate", "finalize")
# routed graph: every branch ends in `respond`, whose output `answer` is the final answer for any route
RESPOND_NODE = "respond"


# nodes whose output `documents` (Chunks) are the sources of the answer; the last one to finish wins
DOCUMENT_NODES = ("retrieve_docs", "web_searcher", "global", "multi_hop", "no_retrieval", "meta")
# METADATA answers from SQL rows (`sql_documents`), not Chunks
SQL_DOCUMENT_NODE = "metadata"

# how often a turn is renumbered when another turn of the same thread took its sequence number
SAVE_ATTEMPTS = 5


async def _collect_sources(
    documents: list[Chunk],
    sql_documents: list[dict],
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    knowledge_base_id: uuid.UUID,
) -> list[dict]:
    """Retrieved chunks only carry a document id, so their file names are read here, in a short session."""
    filenames = {}
    document_ids = ids_without_filename(documents)
    if document_ids:
        try:
            async with get_db_ctx() as db:
                filenames = await fetch_filenames(db, document_ids, tenant_id, user_id, knowledge_base_id)
        except Exception as e:
            # a source without its file name is better than losing the answer
            logger.exception("chat.source_filenames_failed", error_type=type(e).__name__)
    return build_sources(documents, sql_documents, filenames)


def _sse(payload: dict) -> str:
    return f"data: {json.dumps(payload)}\n\n"


def _is_answer_token(event: dict, node_name: str | None) -> bool:
    """LOOKUP streams from its answer nodes; routed branches tag their final-answer LLM call
    (MULTI_HOP decompose / GLOBAL map calls run in the same node and must not be streamed)."""
    return node_name in ANSWER_NODES or FINAL_ANSWER_TAG in event.get("tags", [])


async def _save_turn(user_id: uuid.UUID, knowledge_base_id: uuid.UUID, messages: list[dict]) -> None:
    """Append one turn to the thread, in its own short session.

    `messages` are `AsistantMessage` fields without the sequence number. Two turns saved at
    the same time can read the same max; the unique constraint rejects the later one, which
    then reads the new max and tries again.
    """
    get_max_seq_num = select(func.max(AsistantMessage.sequence_number)).where(
        AsistantMessage.user_id == user_id,
        AsistantMessage.knowledge_base_id == knowledge_base_id,
    )
    for attempt in range(1, SAVE_ATTEMPTS + 1):
        try:
            async with get_db_ctx() as db:
                max_seq_num = (await db.execute(get_max_seq_num)).scalar() or 0
                for sequence_number, fields in enumerate(messages, start=max_seq_num + 1):
                    db.add(
                        AsistantMessage(
                            user_id=user_id,
                            knowledge_base_id=knowledge_base_id,
                            sequence_number=sequence_number,
                            **fields,
                        )
                    )
                await db.commit()
            return
        except IntegrityError:
            if attempt == SAVE_ATTEMPTS:
                raise
            logger.warning("chat.sequence_conflict", attempt=attempt)


@router.get("/messages", response_model=list[ChatMessageResponse])
async def list_messages(
    knowledge_base_id: uuid.UUID,
    limit: int = Query(default=200, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(getCurrentUser),
):
    """The latest `limit` messages of the caller's thread for one knowledge base, oldest first."""
    await get_owned_knowledge_base(db, knowledge_base_id, current_user)
    stmt = (
        select(AsistantMessage)
        .where(
            AsistantMessage.user_id == current_user.id,
            AsistantMessage.tenant_id == current_user.tenant_id,
            AsistantMessage.knowledge_base_id == knowledge_base_id,
            AsistantMessage.deleted_at.is_(None),
        )
        .order_by(AsistantMessage.sequence_number.desc())
        .limit(limit)
    )
    latest = (await db.execute(stmt)).scalars().all()
    return [ChatMessageResponse.model_validate(message) for message in reversed(latest)]


@router.post("/chat")
async def chat(
    requestModel: ChatRequestModel,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(getCurrentUser),
    graph: CompiledStateGraph = Depends(get_compiled_graph)
):
    knowledge_base_id = requestModel.knowledge_base_id
    await get_owned_knowledge_base(db, knowledge_base_id, current_user)
    # `get_db` keeps its session open until the response is finished, and an open transaction
    # pins a pooled connection. End it here so a stream does not hold one for its whole
    # duration. The commit expires `current_user`, so copy what the stream needs first.
    user_id, tenant_id = current_user.id, current_user.tenant_id
    await db.commit()

    clean_user_question = requestModel.question.strip()
    init_state = build_initial_state(
        user_id=str(user_id),
        tenant_id=str(tenant_id),
        knowledge_base_id=str(knowledge_base_id),
        question=clean_user_question,
    )
    config = get_agent_config(user_id=user_id, knowledge_base_id=knowledge_base_id)

    async def event_stream() -> AsyncGenerator[str, None]:
        full_answer = ""
        model_used = "unknown model"
        documents = []
        sql_documents = []
        input_tokens = 0
        output_tokens = 0
        try:
            async for event in graph.astream_events(input=init_state, config=config, version="v2"):
                kind = event["event"]
                node_name = event.get("metadata", {}).get("langgraph_node")

                if kind == "on_chain_start" and event["name"] in STATUS_NODES:
                    yield _sse({"type": "status", "node": event["name"]})

                elif kind == "on_chain_end" and event["name"] == ROUTE_NODE:
                    route = (event["data"]["output"] or {}).get("route")
                    if route:
                        yield _sse({"type": "route", "route": route})

                elif kind == "on_chat_model_stream" and _is_answer_token(event, node_name):
                    chunk_content = event["data"]["chunk"].text
                    if chunk_content:
                        full_answer += chunk_content
                        yield _sse({"type": "token", "content": chunk_content})

                elif kind == "on_chain_end" and event["name"] == RESPOND_NODE:
                    answer = (event["data"]["output"] or {}).get("answer", "")
                    if not full_answer and answer:
                        # META / METADATA answer from a template or a SQL result, with no LLM to stream
                        yield _sse({"type": "token", "content": answer})
                    # `respond` holds the whole answer; prefer it to the concatenated tokens
                    full_answer = answer or full_answer

                elif kind == "on_chain_end" and event["name"] in DOCUMENT_NODES:
                    documents = (event["data"]["output"] or {}).get("documents", documents)

                elif kind == "on_chain_end" and event["name"] == SQL_DOCUMENT_NODE:
                    sql_documents = (event["data"]["output"] or {}).get("sql_documents", sql_documents)

                elif kind == "on_chat_model_end":
                    # every LLM call of the run (resolver, router, grader, decompose, map, answer…):
                    # the stored token counts are the real cost of the turn, not just the answer call
                    message = event["data"].get("output")
                    usage = getattr(message, "usage_metadata", None) or {}
                    input_tokens += usage.get("input_tokens", 0)
                    output_tokens += usage.get("output_tokens", 0)
                    if FINAL_ANSWER_TAG in event.get("tags", []):
                        metadata = getattr(message, "response_metadata", None) or {}
                        model_used = metadata.get("model_name") or metadata.get("model") or model_used

                elif kind == "on_chain_end" and event["name"] in ANSWER_NODES:
                    output = event["data"]["output"] or {}
                    model_used = output.get("model_used", model_used)
        except Exception as e:
            logger.exception("chat.graph_failed", error_type=type(e).__name__)
            # internal details stay in the log; the client only learns that the turn failed
            yield _sse({"type": "error", "message": "The assistant failed to answer. Please try again."})
        # stream finished — persist both turns now that we have the full answer
        turn = [{"tenant_id": tenant_id, "role": RoleEnum.USER, "content": clean_user_question}]
        if full_answer:
            # a failed turn keeps the question but must not store an empty answer
            sources = await _collect_sources(documents, sql_documents, tenant_id, user_id, knowledge_base_id)
            turn.append(
                {
                    "tenant_id": tenant_id,
                    "role": RoleEnum.AI,
                    "content": full_answer,
                    "model": model_used,
                    "prompt_tokens": input_tokens,
                    "completion_tokens": output_tokens,
                    "sources": sources,
                }
            )
        try:
            await _save_turn(user_id, knowledge_base_id, turn)
        except Exception as e:
            logger.exception("chat.save_failed", error_type=type(e).__name__)
            yield _sse({"type": "error", "message": "The conversation could not be saved."})

        yield _sse({"type": "done"})

    return StreamingResponse(event_stream(), media_type="text/event-stream")
