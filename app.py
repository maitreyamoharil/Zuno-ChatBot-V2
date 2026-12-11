"""FastAPI entry point for the persistent ZUNO two-API workflow."""

import asyncio
import copy
import logging
import re
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field

from config import ALLOWED_ORIGINS, GEMINI_API_KEY, GEMINI_MODEL
from graph import chat_graph, summary_graph
from Services.storage import init_db, load_session, save_session
from state import create_initial_state

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("zuno-api")

app = FastAPI(
    title="ZUNO Conversation API",
    description=(
        "A persistent, turn-based LangGraph API. POST /api/chat gathers insight; "
        "POST /api/summarize creates and saves the final summary once."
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


class ChatRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    user_id: str = Field(min_length=1, max_length=120)
    session_id: str = Field(min_length=1, max_length=120)
    message: str = Field(min_length=1, max_length=3000)
    # These may be supplied at session creation or updated on any chat request.
    user_name: str | None = Field(default=None, max_length=120)
    user_details: dict[str, Any] = Field(default_factory=dict)


class SummarizeRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    user_id: str = Field(min_length=1, max_length=120)
    session_id: str = Field(min_length=1, max_length=120)


@app.on_event("startup")
async def startup_event():
    init_db()


def make_api_response(state: dict) -> dict:
    """Expose workflow progress and enough profile metadata to debug data flow."""
    questions = state.get("counter_questions", [])
    answers = state.get("counter_answers", [])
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
        "workflow_stage": state.get("workflow_stage"),
        "category": state.get("identified_category"),
        "category_locked": state.get("category_locked", False),
        "open_button": state.get("open_button", False),
        "question_progress": {
            "answered": len(answers),
            "total": len(questions),
            "remaining": max(0, len(questions) - len(answers)),
        },
        "summary": state.get("summary") or None,
        "summary_saved": state.get("summary_saved", False),
    }


def add_name_to_first_personal_reply(state: dict, response: str) -> str:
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

    response = response.strip()
    # Keep first-person openings grammatically correct: "Aarav, I'm glad..."
    first_person_openings = ("I ", "I'm", "I've", "I'll", "I'd")
    if not response.startswith(first_person_openings) and response[0].isupper():
        response = response[0].lower() + response[1:]
    return f"{first_name}, {response}"


async def get_session_lock(session_id: str) -> asyncio.Lock:
    """Return a stable per-session lock for this API process."""
    async with SESSION_LOCKS_LOCK:
        if session_id not in SESSION_LOCKS:
            SESSION_LOCKS[session_id] = asyncio.Lock()
        return SESSION_LOCKS[session_id]


async def get_session_or_error(session_id: str, user_id: str):
    """Load a persisted session and enforce ownership/lifecycle checks."""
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

    if status == "closed":
        raise HTTPException(
            status_code=410,
            detail=(
                "This consultation is already completed and closed. "
                "Start a new session for another discussion."
            ),
        )

    return state, await get_session_lock(session_id)


@app.get("/health")
async def health_check():
    return {
        "status": "ok",
        "service": "ZUNO Conversation API",
        "gemini_configured": bool(GEMINI_API_KEY),
        "gemini_model": GEMINI_MODEL,
    }


@app.post("/api/sessions", status_code=201)
async def create_session(request: SessionCreateRequest):
    """Create a new consultation and persist its opening state."""
    user_id = request.user_id.strip()
    user_name = (request.user_name or "").strip()
    session_id = str(uuid4())
    created_at = datetime.now(timezone.utc).isoformat()

    state = create_initial_state(
        user_id=user_id,
        session_id=session_id,
        created_at=created_at,
        user_name=user_name,
        user_details=request.user_details,
    )

    first_name = user_name.split()[0] if user_name else ""
    greeting = (
        f"Hi {first_name}, I'm ZUNO. " if first_name else "Hi, I'm ZUNO. "
    ) + "Think of this as a space to talk something through. What's been on your mind lately?"

    state["chat_history"].append({"role": "assistant", "content": greeting})
    state["response"] = greeting
    save_session(state, status="active")

    return make_api_response(state)


@app.post("/api/chat")
async def chat(request: ChatRequest):
    """API 1: run identification and insight nodes until open_button is true."""
    session_id = request.session_id.strip()
    user_id = request.user_id.strip()
    _, session_lock = await get_session_or_error(session_id, user_id)

    async with session_lock:
        # Reload inside the lock so we always work from the latest persisted version.
        current_state, status = load_session(session_id)
        if current_state is None:
            raise HTTPException(status_code=404, detail="Session not found.")
        if current_state.get("user_id") != user_id:
            raise HTTPException(status_code=403, detail="Session ownership check failed.")
        if status == "closed":
            raise HTTPException(status_code=410, detail="This consultation is already completed and closed.")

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
            result = await chat_graph.ainvoke(working_state)
        except Exception as exc:
            logger.exception("Chat graph failed for session %s", session_id)
            if "GEMINI_API_KEY is missing" in str(exc):
                raise HTTPException(
                    status_code=503,
                    detail="Gemini API key is not configured on the server.",
                ) from exc
            raise HTTPException(
                status_code=502,
                detail=(
                    "ZUNO could not process this message. Check the server logs "
                    "and Gemini API configuration."
                ),
            ) from exc

        assistant_message = result.get("response", "")
        if assistant_message:
            # If the name was supplied on /api/chat instead of /api/sessions,
            # make sure the first suitable assistant reply still feels personal.
            assistant_message = add_name_to_first_personal_reply(result, assistant_message)
            result["response"] = assistant_message
            result.setdefault("chat_history", []).append(
                {"role": "assistant", "content": assistant_message}
            )

        # Save after every turn. This is what lets an active chat survive a restart.
        save_session(result, status="active")
        return make_api_response(result)


@app.post("/api/summarize")
async def summarize(request: SummarizeRequest):
    """API 2: create the summary, save it, then mark the session closed."""
    session_id = request.session_id.strip()
    user_id = request.user_id.strip()
    _, session_lock = await get_session_or_error(session_id, user_id)

    async with session_lock:
        current_state, status = load_session(session_id)
        if current_state is None:
            raise HTTPException(status_code=404, detail="Session not found.")
        if current_state.get("user_id") != user_id:
            raise HTTPException(status_code=403, detail="Session ownership check failed.")
        if status == "closed" or current_state.get("summary_saved"):
            raise HTTPException(
                status_code=410,
                detail="This consultation has already been summarized and closed.",
            )

        if (
            not current_state.get("open_button")
            or current_state.get("workflow_stage") != "ready_to_summarize"
        ):
            raise HTTPException(
                status_code=409,
                detail=(
                    "The consultation is not ready yet. Continue the conversation "
                    "until open_button is true."
                ),
            )

        working_state = copy.deepcopy(current_state)
        working_state["executed_nodes"] = []

        try:
            result = await summary_graph.ainvoke(working_state)
        except Exception as exc:
            logger.exception("Summary graph failed for session %s", session_id)
            if "GEMINI_API_KEY is missing" in str(exc):
                raise HTTPException(
                    status_code=503,
                    detail="Gemini API key is not configured on the server.",
                ) from exc
            raise HTTPException(
                status_code=502,
                detail=(
                    "The summary could not be created or saved. "
                    "The session remains active; retry this endpoint."
                ),
            ) from exc

        # The summary node stores the final assistant message in chat_history and
        # saves the completed consultation before this session is marked closed.
        save_session(result, status="closed")
        response = make_api_response(result)
        response["session_closed"] = True
        return response
