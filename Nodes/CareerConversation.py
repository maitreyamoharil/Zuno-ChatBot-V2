"""Profile-aware discovery after explicit category confirmation."""

import re

from Nodes.common import node_result, start_node
from Orchestration.core import run_task


STOP_REQUEST = re.compile(r"\b(?:just tell|stop asking|no more questions|summari[sz]e|give me (?:the )?(?:guidance|answer)|seedha batao|bas batao|aur sawaal nahi)\b", re.IGNORECASE)


async def career_conversation_node(state: dict) -> dict:
    node_name = "CareerConversation"
    state = start_node(state, node_name)
    result = await run_task("adaptive_career_turn", state)

    # A correction reopens identification; any new category needs confirmation.
    if result.reconsider_focus:
        return node_result(
            state, node_name, result.reply,
            workflow_stage="identify", identified_category=None, category_locked=False,
            initial_query="", open_button=False, discovery_questions_asked=0,
        )

    finish = result.ready_to_summarize or bool(STOP_REQUEST.search(state.get("latest_user_message", "")))
    if not finish:
        return node_result(
            state, node_name, result.reply,
            workflow_stage="career_discovery", open_button=False,
        )

    return node_result(state, node_name, result.reply, workflow_stage="ready_to_summarize", open_button=True)
