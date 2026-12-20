from typing import Optional
from uuid import UUID

from app.agent.budget import BudgetLimits


def get_thread_id(user_id: UUID, knowledge_base_id: UUID) -> str:
    """One checkpointer thread per user and knowledge base."""
    return f"{str(user_id)}::{str(knowledge_base_id)}"


def get_agent_config(user_id:UUID, knowledge_base_id:UUID, tools:Optional[list] = None):
    thread_id = get_thread_id(user_id, knowledge_base_id)
    budget_limits = BudgetLimits()
    config = {
        "configurable":{
            "thread_id": thread_id,
            "budget_limits": budget_limits.model_dump()
        }
    }
    return config