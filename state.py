"""Small, explicit state shared by the ZUNO conversation workflow."""

from typing import Any, TypedDict


class ConversationState(TypedDict):
    # Identity and profile context
    user_id: str
    session_id: str
    user_name: str
    user_details: dict[str, Any]
    created_at: str

    # Conversation history
    chat_history: list[dict[str, str]]
    latest_user_message: str
    initial_query: str

    # Topic identification and confirmation
    identified_category: str | None
    category_locked: bool

    # Follow-up questions and answers
    counter_questions: list[str]
    counter_question_ids: list[int]
    counter_answers: list[dict[str, str]]
    current_question: str

    # Workflow and UI control
    workflow_stage: str
    open_button: bool
    current_node: str
    node_status: str
    executed_nodes: list[str]

    # Final summary
    summary: dict[str, Any]
    summary_saved: bool
    response: str


def create_initial_state(
    user_id: str,
    session_id: str,
    created_at: str,
    user_name: str = "",
    user_details: dict[str, Any] | None = None,
) -> ConversationState:
    """Create a clean state for one new consultation."""
    return {
        "user_id": user_id,
        "session_id": session_id,
        "user_name": user_name,
        "user_details": user_details or {},
        "created_at": created_at,
        "chat_history": [],
        "latest_user_message": "",
        "initial_query": "",
        "identified_category": None,
        "category_locked": False,
        "counter_questions": [],
        "counter_question_ids": [],
        "counter_answers": [],
        "current_question": "",
        "workflow_stage": "identify",
        "open_button": False,
        "current_node": "WaitingForUser",
        "node_status": "Waiting for the user's first message.",
        "executed_nodes": [],
        "summary": {},
        "summary_saved": False,
        "response": "",
    }
