"""Small, explicit state shared by the ZUNO conversation workflow."""

from typing import Any, TypedDict


CAREER_PROFILE_FIELDS = (
    "name", "career_stage", "employment_status", "education", "field_of_study",
    "occupation", "current_role", "job_title", "current_field", "target_industry",
    "career_break_length", "target_role", "deadline",
)


def normalize_career_profile(value: object) -> dict[str, Any]:
    """Keep the lookup's profile fields and its additional metadata."""
    profile: dict[str, Any] = {}
    if not isinstance(value, dict):
        return profile

    for field in CAREER_PROFILE_FIELDS:
        detail = value.get(field)
        if isinstance(detail, str) and (clean_detail := " ".join(detail.split())[:120].rstrip()):
            profile[field] = clean_detail

    metadata = value.get("metadata")
    if isinstance(metadata, dict) and metadata:
        profile["metadata"] = metadata

    engines = value.get("stored_engines")
    if isinstance(engines, list):
        labels = [
            label.strip()[:80].rstrip()
            for label in engines[:12]
            if isinstance(label, str) and label.strip()
        ]
        if labels:
            profile["stored_engines"] = list(dict.fromkeys(labels))

    return profile


def conversation_profile(user_details: dict[str, Any]) -> dict[str, Any]:
    """Combine fetched career facts with details supplied by the caller."""
    fetched = normalize_career_profile(user_details.get("career_profile"))
    metadata = fetched.pop("metadata", {})
    profile = {**metadata, **fetched}
    profile.pop("name", None)
    profile.update({
        key: value for key, value in user_details.items()
        if key != "career_profile" and value is not None
        and (not isinstance(value, str) or value.strip())
    })
    return profile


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
