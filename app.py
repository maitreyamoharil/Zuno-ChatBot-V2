"""FastAPI entry point for ZUNO conversations and career guidance."""

import asyncio
import copy
import logging
import re
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field

from config import ALLOWED_ORIGINS, GEMINI_API_KEY, GEMINI_MODEL, LLM_MODEL, LLM_PROVIDER
from graph import chat_graph, summary_graph
from Nodes.chat_reply import (
    MAX_FOLLOW_UP_WORDS,
    MAX_SENTENCE_WORDS,
    REPLY_FALLBACK,
    chat_reply,
    localized,
    reply_fallback,
    short_sentence,
    valid_chat_reply,
)
from Services.career_gateway import CareerGatewayError, fetch_user
from Services.career_guidance import answer_follow_up
from Orchestration.core import (URGENT_SAFETY_REPLY, URGENT_SAFETY_REPLY_HINGLISH,
                                UrgentSafetyTurn, generate_guidance, is_urgent_safety_reply)
from Orchestration.domains import DOMAINS
from Services.llm import LLMError, configuration_issue
from Services.storage import init_db, load_session, save_session
from state import (ADAPTIVE_CAREER_FLOW, MAX_DISCOVERY_QUESTIONS, create_initial_state,
                   discovery_questions_asked, has_follow_up_question, normalize_career_profile)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("zuno-api")

app = FastAPI(
    title="ZUNO Conversation API",
    description=(
        "A persistent, turn-based LangGraph API. POST /api/chat gathers insight; "
        "POST /api/summarize saves the summary before career guidance."
    ),
    version="3.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# SQLite stores the actual session state. Locks only protect simultaneous requests
# for the same session inside this running API process.
SESSION_LOCKS: dict[str, asyncio.Lock] = {}
SESSION_LOCKS_LOCK = asyncio.Lock()


class SessionCreateRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    user_id: str = Field(min_length=1, max_length=120)
    user_name: str | None = Field(default=None, max_length=120)
    user_details: dict[str, Any] = Field(default_factory=dict)
    lookup_user_details: bool = False


class ChatRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    user_id: str = Field(min_length=1, max_length=120)
    session_id: str = Field(min_length=1, max_length=120)
    message: str = Field(min_length=1, max_length=3000)
    # These may be supplied at session creation or updated on any chat request.
    user_name: str | None = Field(default=None, max_length=120)
    user_details: dict[str, Any] = Field(default_factory=dict)


class UserRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    user_id: str = Field(min_length=1, max_length=120)


class SessionRequest(UserRequest):
    session_id: str = Field(min_length=1, max_length=120)


class CareerGuidanceRequest(SessionRequest):
    model_config = ConfigDict(extra="forbid")


@app.on_event("startup")
async def startup_event():
    init_db()


def adaptive_career(state: dict) -> bool:
    return state.get("career_flow_version") == ADAPTIVE_CAREER_FLOW and state.get("identified_category") == "career"


def can_summarize(state: dict) -> bool:
    if is_urgent_safety_reply(state.get("response")):
        return False
    return bool(state.get("open_button") and state.get("workflow_stage") == "ready_to_summarize")


def enforce_discovery_limit(previous: dict, result: dict, reply: str) -> str:
    """Count actual questions, not answers. No sixth question can be displayed."""
    if not result.get("category_locked") or is_urgent_safety_reply(reply):
        return reply
    if result.get("workflow_stage") not in {"career_discovery", "insights", "ready_to_summarize"}:
        return reply
    asked = discovery_questions_asked(previous) if previous.get("category_locked") and previous.get("identified_category") == result.get("identified_category") else 0
    if asked >= MAX_DISCOVERY_QUESTIONS or result.get("workflow_stage") == "ready_to_summarize":
        result.update(workflow_stage="ready_to_summarize", open_button=True, current_question="")
        reply = localized(result, "We have enough context now. Select Summarize Now to continue.",
                          "Ab hamare paas kaafi context hai. Summarize Now select kijiye.")
    elif has_follow_up_question(reply):
        asked += 1
    result["discovery_questions_asked"] = min(asked, MAX_DISCOVERY_QUESTIONS)
    return reply


def make_api_response(state: dict) -> dict:
    """Expose workflow progress and enough profile metadata to debug data flow."""
    questions = state.get("counter_questions", [])
    answers = state.get("counter_answers", [])
    stage = state.get("workflow_stage")
    domain = DOMAINS.get(state.get("identified_category"))
    guidance_coming_soon = bool(
        stage == "completed" and state.get("summary_saved") and domain and not domain.guidance_engine
    )
    return {
        "user_id": state["user_id"],
        "session_id": state["session_id"],
        "user_name": state.get("user_name", ""),
        "profile_received": bool(state.get("user_name") or state.get("user_details")),
        "user_details_keys": list((state.get("user_details") or {}).keys()),
        "current_node": state.get("current_node"),
        "node_status": state.get("node_status"),
        "executed_nodes": state.get("executed_nodes", []),
        "message": state.get("response", ""),
        "response_language": state.get("response_language", "english"),
        "workflow_stage": stage,
        "category": state.get("identified_category"),
        "category_locked": state.get("category_locked", False),
        "open_button": state.get("open_button", False),
        "summary_available": can_summarize(state),
        "discovery_questions_asked": min(discovery_questions_asked(state), MAX_DISCOVERY_QUESTIONS),
        "discovery_question_limit": MAX_DISCOVERY_QUESTIONS,
        "question_progress": {
            "answered": len(answers),
            "total": len(questions),
            "remaining": max(0, len(questions) - len(answers)),
        },
        "summary": state.get("summary") or None,
        "summary_saved": state.get("summary_saved", False),
        "proceed_available": stage == "summarized" or guidance_coming_soon,
        "guidance_coming_soon": guidance_coming_soon,
        "career_flow_version": state.get("career_flow_version", 1),
    }


def session_snapshot(state: dict, status: str) -> dict:
    return {
        **make_api_response(state),
        "session_closed": status == "closed",
        "chat_history": state.get("chat_history", []),
        "guidance": state.get("guidance"),
    }


def add_name_to_first_personal_reply(
    state: dict, response: str, *, max_question_words: int = MAX_SENTENCE_WORDS
) -> str:
    """Use the name once if it arrived after the session's initial greeting."""
    full_name = str(state.get("user_name") or "").strip()
    if not full_name or not response.strip():
        return response

    first_name = re.sub(r"[^\w'-]", "", full_name.split()[0], flags=re.UNICODE)
    if not first_name:
        return response

    previous_assistant_messages = [
        item.get("content", "")
        for item in state.get("chat_history", [])
        if item.get("role") == "assistant"
    ]
    text_to_check = "\n".join(previous_assistant_messages + [response])
    name_pattern = rf"(?<![\w]){re.escape(first_name)}(?![\w])"

    # If the opening greeting or model response already used the name, don't repeat it.
    if re.search(name_pattern, text_to_check, flags=re.IGNORECASE):
        return response

    body = response.strip()
    # Keep first-person openings grammatically correct: "Aarav, I'm glad..."
    first_person_openings = ("I ", "I'm", "I've", "I'll", "I'd")
    if not body.startswith(first_person_openings) and body[0].isupper():
        body = body[0].lower() + body[1:]
    personalized = f"{first_name}, {body}"
    if valid_chat_reply(personalized, max_question_words=max_question_words):
        return personalized
    return response


async def get_session_lock(session_id: str) -> asyncio.Lock:
    """Return a stable per-session lock for this API process."""
    async with SESSION_LOCKS_LOCK:
        if session_id not in SESSION_LOCKS:
            SESSION_LOCKS[session_id] = asyncio.Lock()
        return SESSION_LOCKS[session_id]


def get_session_or_error(session_id: str, user_id: str, *, allow_closed: bool = False):
    """Load a persisted session and enforce ownership and lifecycle checks."""
    state, status = load_session(session_id)

    if state is None:
        raise HTTPException(
            status_code=404,
            detail="Session not found. Create a new session first.",
        )

    if state.get("user_id") != user_id:
        raise HTTPException(
            status_code=403,
            detail="This session does not belong to the supplied user_id.",
        )

    if status == "closed" and not allow_closed:
        raise HTTPException(
            status_code=410,
            detail=(
                "This consultation is already completed and closed. "
                "Start a new session for another discussion."
            ),
        )

    # Recover active sessions from the earlier challenge/optional-engine flow.
    # Their old guidance did not contain the full engine results; regenerate it
    # through the mandatory Proceed action, preserving any saved summary.
    guidance = state.get("guidance") or {}
    if status != "closed" and adaptive_career(state) and (
        state.get("workflow_stage") == "challenge_ready" or "engine_used" in guidance
    ):
        summarized = bool(state.get("summary_saved") and state.get("summary"))
        urgent = is_urgent_safety_reply(state.get("response"))
        state.update(guidance=None,
                     workflow_stage="summarized" if summarized else ("career_discovery" if urgent else "ready_to_summarize"),
                     open_button=not summarized and not urgent)

    if (status != "closed" and state.get("category_locked")
            and state.get("workflow_stage") in {"career_discovery", "insights"}
            and not is_urgent_safety_reply(state.get("response"))
            and discovery_questions_asked(state) > MAX_DISCOVERY_QUESTIONS):
        # A previously looping consultation has already exceeded the cap. On
        # restore, proceed directly to summary instead of asking for another reply.
        state.update(workflow_stage="ready_to_summarize", open_button=True, current_question="")

    return state, status


@app.get("/health")
async def health_check():
    return {
        "status": "ok",
        "service": "ZUNO Conversation API",
        "gemini_configured": bool(GEMINI_API_KEY),
        "gemini_model": GEMINI_MODEL,
        "llm_provider": LLM_PROVIDER,
        "llm_model": LLM_MODEL if LLM_PROVIDER == "runpod" else GEMINI_MODEL,
        "llm_configured": configuration_issue() is None,
    }


@app.post("/api/sessions", status_code=201)
async def create_session(request: SessionCreateRequest):
    """Create a new consultation and persist its opening state."""
    user_id = request.user_id.strip()
    user_name = (request.user_name or "").strip()
    user_details = dict(request.user_details)
    if request.lookup_user_details:
        try:
            profile = await fetch_user(user_id)
        except CareerGatewayError as exc:
            raise HTTPException(exc.status, str(exc)) from exc
        career_profile = normalize_career_profile(profile.model_dump(exclude={"user_id"}))
        user_details["career_profile"] = career_profile
        user_name = user_name or career_profile.get("name", "")
    session_id = str(uuid4())
    created_at = datetime.now(timezone.utc).isoformat()

    state = create_initial_state(
        user_id=user_id,
        session_id=session_id,
        created_at=created_at,
        user_name=user_name,
        user_details=user_details,
    )

    first_name = user_name.split()[0] if user_name else ""
    invitation = "What would you like to talk about today?"
    introduction = short_sentence(f"I'm ZUNO, here to talk things through, {first_name}.") if first_name else ""
    greeting = chat_reply(introduction or "I'm ZUNO, here to talk things through.", invitation)

    state["chat_history"].append({"role": "assistant", "content": greeting})
    state["response"] = greeting
    save_session(state, status="active")

    return make_api_response(state)


@app.post("/api/chat")
async def chat(request: ChatRequest):
    """API 1: run identification and insight nodes until open_button is true."""
    session_id = request.session_id.strip()
    user_id = request.user_id.strip()
    get_session_or_error(session_id, user_id)

    async with await get_session_lock(session_id):
        # Reload inside the lock so we always work from the latest persisted version.
        current_state, _ = get_session_or_error(session_id, user_id)

        stage = current_state.get("workflow_stage")
        if stage in {"summarized", "guidance_ready"}:
            raise HTTPException(409, "Open career guidance and select Revert back to chat to continue.")

        if (
            current_state.get("workflow_stage") == "ready_to_summarize"
            or current_state.get("open_button")
        ):
            raise HTTPException(
                status_code=409,
                detail=(
                    "Enough information has been collected. "
                    "Use POST /api/summarize to finish this consultation."
                ),
            )

        working_state = copy.deepcopy(current_state)
        working_state["discovery_questions_asked"] = discovery_questions_asked(current_state)
        message = request.message.strip()

        # Allow the application to refresh profile details during the conversation.
        if request.user_name and request.user_name.strip():
            working_state["user_name"] = request.user_name.strip()
        merged_details = dict(working_state.get("user_details") or {})
        merged_details.update(request.user_details or {})
        working_state["user_details"] = merged_details

        working_state["latest_user_message"] = message
        working_state["chat_history"].append({"role": "user", "content": message})
        working_state["executed_nodes"] = []
        working_state["response"] = ""

        try:
            if stage == "follow_up":
                working_state["response"] = await answer_follow_up(working_state)
                result = working_state
            else:
                result = await chat_graph.ainvoke(working_state)
        except UrgentSafetyTurn as exc:
            working_state["response_language"] = exc.language
            working_state["response"] = localized(working_state, URGENT_SAFETY_REPLY, URGENT_SAFETY_REPLY_HINGLISH)
            working_state["discovery_questions_asked"] = discovery_questions_asked(current_state)
            result = working_state
        except LLMError as exc:
            raise HTTPException(exc.status, str(exc)) from exc
        except Exception as exc:
            logger.exception("Chat graph failed for session %s", session_id)
            raise HTTPException(
                status_code=502,
                detail=(
                    "ZUNO could not process this message. Check the server logs "
                    "and LLM configuration."
                ),
            ) from exc

        assistant_message = result.get("response", "")
        if assistant_message:
            max_question_words = (
                MAX_FOLLOW_UP_WORDS if result.get("workflow_stage") in {"insights", "follow_up"}
                else MAX_SENTENCE_WORDS
            )
            if not is_urgent_safety_reply(assistant_message):
                if not valid_chat_reply(assistant_message, max_question_words=max_question_words):
                    assistant_message = reply_fallback(result)
                assistant_message = add_name_to_first_personal_reply(
                    result, assistant_message, max_question_words=max_question_words
                )
                assistant_message = enforce_discovery_limit(current_state, result, assistant_message)
            result["response"] = assistant_message
            result.setdefault("chat_history", []).append(
                {"role": "assistant", "content": assistant_message}
            )

        # Save after every turn. This is what lets an active chat survive a restart.
        save_session(result, status="active")
        return make_api_response(result)


@app.post("/api/summarize")
async def summarize(request: SessionRequest):
    """Save the summary and expose the domain's next step."""
    session_id = request.session_id.strip()
    user_id = request.user_id.strip()
    get_session_or_error(session_id, user_id)

    async with await get_session_lock(session_id):
        current_state, status = get_session_or_error(session_id, user_id)
        if current_state.get("summary_saved"):
            return session_snapshot(current_state, status)

        if not can_summarize(current_state):
            raise HTTPException(
                status_code=409,
                detail=(
                    "The consultation is not ready yet. Continue the conversation "
                    "until open_button is true."
                ),
            )

        working_state = copy.deepcopy(current_state)
        working_state["workflow_stage"] = "ready_to_summarize"
        working_state["discovery_questions_asked"] = min(discovery_questions_asked(current_state), MAX_DISCOVERY_QUESTIONS)
        working_state["executed_nodes"] = []

        try:
            result = await summary_graph.ainvoke(working_state)
        except LLMError as exc:
            raise HTTPException(exc.status, str(exc)) from exc
        except Exception as exc:
            logger.exception("Summary graph failed for session %s", session_id)
            raise HTTPException(
                status_code=502,
                detail=(
                    "The summary could not be created or saved. "
                    "The session remains active; retry this endpoint."
                ),
            ) from exc

        domain = DOMAINS.get(result.get("identified_category"))
        if domain and domain.guidance_engine:
            result["workflow_stage"] = "summarized"
            status = "active"
        else:
            status = "closed"
        save_session(result, status=status)
        return session_snapshot(result, status)


@app.get("/api/sessions/{session_id}")
async def read_session(session_id: str, user_id: str = Query(min_length=1, max_length=120)):
    state, status = get_session_or_error(session_id, user_id.strip(), allow_closed=True)
    return session_snapshot(state, status)


@app.post("/api/career-guidance")
async def career_guidance(request: CareerGuidanceRequest):
    get_session_or_error(request.session_id, request.user_id)
    async with await get_session_lock(request.session_id):
        state, status = get_session_or_error(request.session_id, request.user_id)
        if state.get("guidance"):
            return session_snapshot(state, status)
        if state.get("workflow_stage") != "summarized" or state.get("identified_category") != "career":
            raise HTTPException(409, "Complete the career summary before proceeding.")
        try:
            state["guidance"] = await generate_guidance(state)
            state["workflow_stage"] = "guidance_ready"
            state["open_button"] = False
        except (CareerGatewayError, LLMError) as exc:
            raise HTTPException(exc.status, str(exc)) from exc
        except Exception as exc:
            logger.exception("Career guidance failed for session %s", request.session_id)
            raise HTTPException(502, "Career guidance could not be generated. Try Proceed again.") from exc
        save_session(state)
        return session_snapshot(state, status)


@app.post("/api/sessions/{session_id}/resume")
async def resume_chat(session_id: str, request: UserRequest):
    get_session_or_error(session_id, request.user_id)
    async with await get_session_lock(session_id):
        state, status = get_session_or_error(session_id, request.user_id)
        if not state.get("guidance"):
            raise HTTPException(409, "Generate career guidance before returning to chat.")
        if state.get("workflow_stage") == "follow_up":
            return session_snapshot(state, status)
        prompt = localized(state, "What would you like to revisit?", "Aap kis baare mein dobara baat karenge?")
        message = {"role": "assistant", "content": prompt}
        if not state["chat_history"] or state["chat_history"][-1] != message:
            state["chat_history"].append(message)
        state["workflow_stage"] = "follow_up"
        state["open_button"] = False
        state["response"] = prompt
        save_session(state)
        return session_snapshot(state, status)


@app.post("/api/sessions/{session_id}/close")
async def close_chat(session_id: str, request: UserRequest):
    get_session_or_error(session_id, request.user_id, allow_closed=True)
    async with await get_session_lock(session_id):
        state, status = get_session_or_error(session_id, request.user_id, allow_closed=True)
        if status == "closed":
            return session_snapshot(state, status)
        if adaptive_career(state):
            raise HTTPException(409, "The next step is not implemented yet.")
        if not state.get("guidance"):
            raise HTTPException(409, "Generate career guidance before starting your journey.")
        state["workflow_stage"] = "completed"
        save_session(state, status="closed")
        return session_snapshot(state, "closed")
