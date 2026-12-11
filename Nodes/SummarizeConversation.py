"""Node 3: create and persist the consultation summary."""

from datetime import datetime, timezone

from Nodes.common import ask_gemini, format_history, node_result, start_node
from Nodes.schemas import ConversationSummary
from Services.storage import save_consultation
from SystemPrompt import SUMMARIZE_CONVERSATION_NODE_PROMPT


def format_summary(summary: dict) -> str:
    """Format the structured summary for the summary screen."""
    understanding = "\n".join(
        f"- {item}" for item in summary.get("what_we_understand", [])
    ) or "- We may need a little more context to understand this fully."
    factors = "\n".join(
        f"- {item}" for item in summary.get("possible_underlying_factors", [])
    ) or "- There isn't enough information yet to suggest an underlying factor."

    return (
        "Here’s what we’ve understood from our conversation.\n\n"
        f"**Your Question**\n{summary.get('your_question', '')}\n\n"
        f"**What We Understand**\n{understanding}\n\n"
        f"**Possible Underlying Factors**\n{factors}"
    )


async def summarize_conversation_node(state: dict) -> dict:
    node_name = "SummarizeConversation"
    state = start_node(state, node_name)

    context = f"""
User ID: {state.get('user_id')}
User name: {state.get('user_name')}
Additional user details: {state.get('user_details', {})}
Session ID: {state.get('session_id')}
Locked category: {state.get('identified_category')}
Original concern: {state.get('initial_query')}

Question and answer pairs:
{state.get('counter_answers', [])}

Full conversation history:
{format_history(state.get('chat_history', []), limit=60)}

Create the required three-section summary. Use only information actually provided by
the user. Keep possible underlying factors tentative and clearly distinguish them from
facts. Do not give a final verdict or decide for the user.
"""
    result = await ask_gemini(
        ConversationSummary,
        SUMMARIZE_CONVERSATION_NODE_PROMPT,
        context,
        state=state,
    )

    summary = result.model_dump()
    response = format_summary(summary)
    completed_at = datetime.now(timezone.utc).isoformat()
    completed_history = list(state.get("chat_history", []))
    completed_history.append({"role": "assistant", "content": response})

    record = {
        "user_id": state["user_id"],
        "session_id": state["session_id"],
        "user_name": state.get("user_name", ""),
        "user_details": state.get("user_details", {}),
        "created_at": state["created_at"],
        "completed_at": completed_at,
        "category": state.get("identified_category"),
        "initial_query": state.get("initial_query"),
        "counter_questions": state.get("counter_questions", []),
        "counter_question_ids": state.get("counter_question_ids", []),
        "counter_answers": state.get("counter_answers", []),
        "chat_history": completed_history,
        "summary": summary,
    }

    # This write is idempotent by session_id. A retry won't create duplicate records.
    save_consultation(record)

    return node_result(
        state,
        node_name,
        response,
        summary=summary,
        chat_history=completed_history,
        summary_saved=True,
        workflow_stage="completed",
        open_button=False,
    )
