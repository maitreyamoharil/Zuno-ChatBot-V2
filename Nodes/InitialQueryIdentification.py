"""Node 1: identify the main concern and explicitly lock its category."""

from Nodes.chat_reply import REPLY_FALLBACK, chat_reply, short_sentence
from Nodes.common import node_result, start_node
from Orchestration.core import run_task
from Orchestration.domains import DOMAINS
from state import ADAPTIVE_CAREER_FLOW

PERSONAL_INVITATION = "What would you like to talk about today?"
BOUNDARY = "I can help you think through personal concerns."


def confirmation_question(category: str | None) -> str:
    domain = DOMAINS.get(category)
    if domain:
        if " " in domain.label:
            return f"Shall we focus on {domain.label.lower()}?"
        return f"Shall we make {domain.label.lower()} our focus for today?"
    return "What would you like to focus on?"


def career_confirmation(state: dict) -> str:
    """Name the concern and require an explicit category lock before discovery."""
    first_name = str(state.get("user_name") or "").strip().split()
    acknowledgement = "You're concerned about your career."
    if first_name:
        acknowledgement = short_sentence(f"You're concerned about your career, {first_name[0]}.") or acknowledgement
    return chat_reply(acknowledgement, "Shall we lock in career for today?")


async def initial_query_identification_node(state: dict) -> dict:
    node_name = "InitialQueryIdentification"
    state = start_node(state, node_name)
    latest_message = state.get("latest_user_message", "").strip()
    adaptive = state.get("career_flow_version") == ADAPTIVE_CAREER_FLOW

    # A category has already been proposed; we are waiting for confirmation/correction.
    if state.get("workflow_stage") == "confirm_category":
        proposed_category = state.get("identified_category")
        result = await run_task("confirm_category", state)

        if result.decision == "confirm":
            if adaptive and proposed_category == "career":
                return node_result(
                    state, node_name, "", category_locked=True,
                    workflow_stage="career_discovery",
                )
            return node_result(
                state,
                node_name,
                chat_reply(short_sentence(result.response), "We can start with what matters most."),
                category_locked=True,
                workflow_stage="insights",
            )

        if result.decision == "profile_question":
            return node_result(state, node_name, short_sentence(result.response) or REPLY_FALLBACK)

        if result.decision == "correct" and result.corrected_category:
            corrected = result.corrected_category
            return node_result(
                state,
                node_name,
                career_confirmation(state) if adaptive and corrected == "career" else chat_reply(short_sentence(result.response), confirmation_question(corrected)),
                identified_category=corrected,
                initial_query=latest_message if corrected != proposed_category else state.get("initial_query"),
                category_locked=False,
                workflow_stage="confirm_category",
            )

        if result.decision in {"small_talk", "out_of_scope"}:
            fallback = "I am here to talk things through." if result.decision == "small_talk" else BOUNDARY
            response = chat_reply(
                short_sentence(result.response) or fallback, confirmation_question(proposed_category)
            )
            return node_result(state, node_name, response)

        # An ambiguous answer (including a plain "no") must not lock the topic.
        response = chat_reply(
            "We can choose a different topic together.",
            short_sentence(result.response, question=True) or PERSONAL_INVITATION,
        )
        return node_result(state, node_name, response)

    # First message: identify a likely category, but do not lock it yet.
    result = await run_task("identify_intent", state)

    if result.category in DOMAINS:
        category = result.category
        response = career_confirmation(state) if adaptive and category == "career" else chat_reply(
            short_sentence(result.acknowledgement),
            short_sentence(result.confirmation_question, question=True)
            or confirmation_question(category),
        )
        return node_result(
            state,
            node_name,
            response,
            initial_query=state.get("initial_query") or latest_message,
            identified_category=category,
            category_locked=False,
            workflow_stage="confirm_category",
        )

    if result.category == "profile_question":
        return node_result(state, node_name, short_sentence(result.acknowledgement) or REPLY_FALLBACK)

    if result.category == "small_talk":
        response = chat_reply(
            short_sentence(result.small_talk_reply) or "I am here to talk things through.",
            PERSONAL_INVITATION,
        )
        return node_result(state, node_name, response, workflow_stage="identify")

    if result.category == "unclear":
        response = chat_reply(
            short_sentence(result.acknowledgement),
            short_sentence(result.clarification_question, question=True)
            or "Could you tell me a little more?",
        )
        return node_result(state, node_name, response, workflow_stage="identify")

    response = chat_reply(
        short_sentence(result.boundary_message) or BOUNDARY,
        PERSONAL_INVITATION,
    )
    return node_result(state, node_name, response, workflow_stage="identify")
