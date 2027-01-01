"""Small, explicit state shared by the ZUNO conversation workflow."""

import re
from typing import Any, TypedDict


ADAPTIVE_CAREER_FLOW = 2
MAX_DISCOVERY_QUESTIONS = 5


def has_follow_up_question(reply: str) -> bool:
    return any(mark in reply for mark in ("?", "\uff1f", "\u061f"))


def discovery_questions_asked(state: dict) -> int:
    """Recover the question budget for sessions saved before the counter existed."""
    if "discovery_questions_asked" in state:
        return int(state["discovery_questions_asked"] or 0)
    if not state.get("category_locked"):
        return 0
    history = state.get("chat_history", [])
    if (state.get("career_flow_version") != ADAPTIVE_CAREER_FLOW or state.get("identified_category") != "career"
            or state.get("workflow_stage") == "insights"):
        # The first planned question marks the end of topic confirmation. Count
        # the displayed questions from there, including repeated unanswered ones.
        questions = state.get("counter_questions", [])
        if questions:
            start = next((i for i, message in enumerate(history) if message.get("role") == "assistant"
                          and questions[0].casefold() in message.get("content", "").casefold()), None)
            if start is not None:
                return sum(message.get("role") == "assistant" and has_follow_up_question(message.get("content", ""))
                           for message in history[start:])
        return min(len(questions), len(state.get("counter_answers", [])) + 1)
    start = next((i for i, message in enumerate(history) if message.get("role") == "user"
                  and message.get("content") == state.get("initial_query")), 0)
    return sum(message.get("role") == "assistant" and has_follow_up_question(message.get("content", ""))
               for message in history[start:])


CAREER_PROFILE_FIELDS = (
    "name", "career_stage", "employment_status", "education", "field_of_study",
    "occupation", "current_role", "job_title", "current_field", "target_industry",
    "career_break_length", "target_role", "deadline",
)

CAREER_CONTEXT_FIELDS = (*CAREER_PROFILE_FIELDS, "age", "skills", "interests", "experience", "career_goals")

# The user lookup permits arbitrary metadata, including Swagger-style additionalProp1
# objects and historical spelling variants. Resolve only recognized career facts.
def _key_token(key: str) -> str:
    return re.sub(r"[^a-z0-9]", "", key.casefold())


_CANONICAL_CAREER_KEYS = {_key_token(field): field for field in CAREER_CONTEXT_FIELDS}
_CAREER_FIELD_ALIASES = {
    "eduction": "education",
    "carrerstatus": "career_stage",
    "careerstatus": "career_stage",
    "carrerstage": "career_stage",
    "studyfield": "field_of_study",
}
_CAREER_WRAPPERS = {
    "metadata", "profile", "careerprofile", "career", "details", "userdetails",
    "educationdetails", "careerdetails", "userprofile",
}


def normalize_career_facts(value: object) -> dict[str, Any]:
    """Read recognized scalar/list facts from direct and nested profile metadata.

    Prefer a shallower fact over a nested one and canonical keys over aliases at
    each level. Do not flatten arbitrary subrecords or copy birth/contact data.
    """
    if not isinstance(value, dict):
        return {}
    facts: dict[str, Any] = {}
    queue = [(value, 0)]
    while queue:
        current, depth = queue.pop(0)
        entries = [(key, item) for key, item in current.items() if isinstance(key, str)]
        for aliases in (False, True):
            mapping = _CAREER_FIELD_ALIASES if aliases else _CANONICAL_CAREER_KEYS
            for key, detail in entries:
                field = mapping.get(_key_token(key))
                if not field or field in facts or (field == "name" and depth > 0):
                    continue
                if field == "age":
                    if not isinstance(detail, bool) and isinstance(detail, (int, str)):
                        text_age = str(detail).strip()
                        if text_age.isdecimal() and len(text_age) <= 3 and 0 < int(text_age) <= 120:
                            facts[field] = int(text_age)
                elif isinstance(detail, str) and (clean := " ".join(detail.split())[:120].rstrip()):
                    facts[field] = clean
                elif field in {"skills", "interests", "career_goals", "experience"} and isinstance(detail, list):
                    clean_items = [" ".join(item.split())[:120].rstrip() for item in detail[:20] if isinstance(item, str) and item.strip()]
                    if clean_items:
                        facts[field] = clean_items
        if depth < 6:
            for key, detail in entries:
                token = _key_token(key)
                if isinstance(detail, dict) and (
                    token in _CAREER_WRAPPERS or re.fullmatch(r"additionalprop\d+", token)
                ):
                    queue.append((detail, depth + 1))
    return facts


def normalize_career_profile(value: object) -> dict[str, Any]:
    """Keep the lookup's profile fields and its additional metadata."""
    profile: dict[str, Any] = {}
    if not isinstance(value, dict):
        return profile

    profile.update(normalize_career_facts(value))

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
    # Caller-provided facts take precedence over the lookup, including aliases
    # nested in metadata. Existing raw metadata is retained for legacy callers.
    profile.update(normalize_career_facts({
        key: value for key, value in user_details.items() if key != "career_profile"
    }))
    profile.pop("name", None)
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
    response_language: str

    # Topic identification and confirmation
    identified_category: str | None
    category_locked: bool
    career_flow_version: int
    discovery_questions_asked: int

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
    guidance: dict[str, Any] | None
    response: str


def create_initial_state(
    user_id: str,
    session_id: str,
    created_at: str,
    user_name: str = "",
    user_details: dict[str, Any] | None = None,
    career_flow_version: int = ADAPTIVE_CAREER_FLOW,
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
        "response_language": "english",
        "identified_category": None,
        "category_locked": False,
        "career_flow_version": career_flow_version,
        "discovery_questions_asked": 0,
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
        "guidance": None,
        "response": "",
    }
