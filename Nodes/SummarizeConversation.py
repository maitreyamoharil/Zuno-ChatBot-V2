"""Node 3: create the consultation summary."""

from Nodes.common import ask_llm, format_history, node_result, start_node
from Nodes.schemas import ConversationSummary
from SystemPrompt import SUMMARIZE_CONVERSATION_NODE_PROMPT


async def summarize_conversation_node(state: dict) -> dict:
    node_name = "SummarizeConversation"
    state = start_node(state, node_name)

    user_messages = [item for item in state.get("chat_history", []) if item.get("role") == "user"]
    context = f"""
Locked category: {state.get('identified_category')}
Original concern: {state.get('initial_query')}

Question and answer pairs:
{state.get('counter_answers', [])}

User messages:
{format_history(user_messages, limit=60)}
"""
    result = await ask_llm(
        ConversationSummary,
        SUMMARIZE_CONVERSATION_NODE_PROMPT,
        context,
        state=state,
    )

    understanding = "\n".join(f"- {point}" for point in result.what_we_understand)
    response = f"**Your Question**\n\n{result.your_question}\n\n**What We Understand**\n\n{understanding}"
    completed_history = list(state.get("chat_history", []))
    completed_history.append({"role": "assistant", "content": response})

    return node_result(
        state,
        node_name,
        response,
        summary=result.model_dump(),
        chat_history=completed_history,
        summary_saved=True,
        workflow_stage="completed",
        open_button=False,
    )
