"""Node 1: identify the main concern and explicitly lock its category."""

from Nodes.chat_reply import REPLY_FALLBACK, chat_reply, short_sentence
from Nodes.common import ask_llm, node_result, start_node
from Nodes.schemas import InitialClassification, CategoryConfirmation
from SystemPrompt import INITIAL_QUERY_NODE_PROMPT, CATEGORY_CONFIRMATION_PROMPT


CATEGORY_LABELS = {
    "career": "Career",
    "relationship": "Relationships",
}

PERSONAL_INVITATION = "What would you like to talk about today?"
BOUNDARY = "I can help you think through personal concerns."


def confirmation_question(category: str | None) -> str:
    label = CATEGORY_LABELS.get(category)
    if label:
        return f"Shall we make {label.lower()} our focus for today?"
    return "What would you like to focus on?"


async def initial_query_identification_node(state: dict) -> dict:
    node_name = "InitialQueryIdentification"
    state = start_node(state, node_name)
    latest_message = state.get("latest_user_message", "").strip()

    # A category has already been proposed; we are waiting for confirmation/correction.
    if state.get("workflow_stage") == "confirm_category":
        proposed_category = state.get("identified_category")
        context = f"""
Proposed topic: {proposed_category}
Latest user message: {latest_message}
Conversation so far:
{state.get('chat_history', [])}

Determine whether the user confirmed the proposed topic, corrected it, made small talk,
asked something unrelated, or gave an unclear response. Do not infer confirmation from
an ambiguous 'no' or unrelated statement.
"""
        result = await ask_llm(
            CategoryConfirmation,
            CATEGORY_CONFIRMATION_PROMPT,
            context,
            state=state,
        )

        if result.decision == "confirm":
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
                chat_reply(short_sentence(result.response), confirmation_question(corrected)),
                identified_category=corrected,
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
    context = f"""
Latest user message: {latest_message}
Conversation so far:
{state.get('chat_history', [])}

Identify the main personal concern, if one is present. If it is clearly about career or
relationships, acknowledge the underlying concern and propose a category for confirmation.
Do not ask a deeper discovery question yet.
"""
    result = await ask_llm(
        InitialClassification,
        INITIAL_QUERY_NODE_PROMPT,
        context,
        state=state,
    )

    if result.category in CATEGORY_LABELS:
        category = result.category
        response = chat_reply(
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
