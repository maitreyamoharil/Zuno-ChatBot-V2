"""Answer questions about saved Career guidance."""

from Nodes.chat_reply import MAX_FOLLOW_UP_WORDS, reply_fallback, valid_chat_reply
from Orchestration.core import run_task


async def answer_follow_up(state: dict) -> str:
    result = await run_task("answer_follow_up", state)
    reply = result.reply.strip()
    if valid_chat_reply(reply, max_question_words=MAX_FOLLOW_UP_WORDS):
        return reply

    result = await run_task("answer_follow_up", state, retry=True)
    reply = result.reply.strip()
    if valid_chat_reply(reply, max_question_words=MAX_FOLLOW_UP_WORDS):
        return reply
    return reply_fallback(state)
