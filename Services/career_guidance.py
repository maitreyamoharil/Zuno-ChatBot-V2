"""Generate career guidance and answer questions about the saved result."""

import json

from pydantic import BaseModel, Field, ValidationError

from Nodes.chat_reply import MAX_FOLLOW_UP_WORDS, REPLY_FALLBACK, valid_chat_reply
from Nodes.common import ask_llm, format_history
from Nodes.schemas import GuidanceSections
from Services.career_gateway import DirectionResult, fetch_overview
from SystemPrompt import CAREER_GUIDANCE_PROMPT, CHAT_REPLY_RULES


class FollowUpReply(BaseModel):
    reply: str = Field(min_length=1)


async def generate_guidance(state: dict) -> dict:
    overview = await fetch_overview(state["user_id"])
    career_context = {
        "reference": overview.reference.isoformat(),
        "results": [result.model_dump() for result in overview.results],
        "unavailable_sub_engines": sorted(overview.errors),
    }
    direction = next((result for result in overview.results if result.sub_engine == "direction"), None)
    engine = None
    if direction is not None:
        try:
            engine = DirectionResult.model_validate(direction.model_dump()).model_dump()
        except ValidationError:
            pass  # The overview can supply a different answer shape for direction.
    user_messages = [item for item in state["chat_history"] if item.get("role") == "user"]
    context = (
        f"Original concern:\n{state.get('initial_query', '')}\n\n"
        f"Conversation summary:\n{json.dumps(state['summary'], ensure_ascii=False)}\n\n"
        f"Career engine overview:\n{json.dumps(career_context, ensure_ascii=False)}\n\n"
        f"Question and answer pairs:\n{json.dumps(state.get('counter_answers', []), ensure_ascii=False)}\n\n"
        f"Recent user messages:\n{format_history(user_messages, limit=35)}"
    )
    sections = await ask_llm(
        GuidanceSections,
        CAREER_GUIDANCE_PROMPT,
        context,
        state=state,
    )
    return {"sections": sections.model_dump(), "engine": engine}


async def answer_follow_up(state: dict) -> str:
    context = (
        f"Conversation summary:\n{json.dumps(state['summary'], ensure_ascii=False)}\n\n"
        f"Saved guidance:\n{json.dumps(state['guidance'], ensure_ascii=False)}\n\n"
        f"Recent conversation:\n{format_history(state['chat_history'], limit=35)}\n\n"
        f"Latest user question:\n{state['latest_user_message']}"
    )
    prompt = (
        "Answer the user's follow-up about their ongoing career conversation or saved guidance. "
        "Use the supplied conversation and guidance as context. Treat engine scores as estimates. "
        "Give the single most useful takeaway. If needed, ask one question of at most six words.\n\n"
        + CHAT_REPLY_RULES
    )
    result = await ask_llm(FollowUpReply, prompt, context, state=state)
    reply = result.reply.strip()
    if valid_chat_reply(reply, max_question_words=MAX_FOLLOW_UP_WORDS):
        return reply

    retry = "Use one or two plain-text sentences of at most eight words each.\n\n"
    result = await ask_llm(FollowUpReply, retry + prompt, context, state=state)
    reply = result.reply.strip()
    if valid_chat_reply(reply, max_question_words=MAX_FOLLOW_UP_WORDS):
        return reply
    return REPLY_FALLBACK
