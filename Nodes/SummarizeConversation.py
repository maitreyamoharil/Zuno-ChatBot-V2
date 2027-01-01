"""Node 3: create the consultation summary."""

from Nodes.common import node_result, start_node
from Nodes.chat_reply import localized
from Orchestration.core import run_task


async def summarize_conversation_node(state: dict) -> dict:
    node_name = "SummarizeConversation"
    state = start_node(state, node_name)

    result = await run_task("summarize_consultation", state)

    understanding = "\n".join(f"- {point}" for point in result.what_we_understand)
    question_heading = localized(state, "Your Question", "Aapka Sawaal")
    understanding_heading = localized(state, "What We Understand", "Humne Kya Samjha")
    response = f"**{question_heading}**\n\n{result.your_question}\n\n**{understanding_heading}**\n\n{understanding}"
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
