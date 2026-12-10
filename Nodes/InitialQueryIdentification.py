"""Node 1: identify the main concern and explicitly lock its category."""

from Nodes.common import ask_gemini, node_result, start_node
from Nodes.schemas import InitialClassification, CategoryConfirmation
from SystemPrompt import INITIAL_QUERY_NODE_PROMPT, CATEGORY_CONFIRMATION_PROMPT


CATEGORY_LABELS = {
    "career": "Career",
    "relationship": "Relationships",
}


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
        result = await ask_gemini(
            CategoryConfirmation,
            CATEGORY_CONFIRMATION_PROMPT,
            context,
            state=state,
        )

        if result.decision == "confirm":
            return node_result(
                state,
                node_name,
                result.response or "Great. Let's focus on this and work through it step by step.",
                category_locked=True,
                workflow_stage="insights",
            )

        if result.decision == "correct" and result.corrected_category:
            corrected = result.corrected_category
            return node_result(
                state,
                node_name,
                result.response
                or f"Thanks for clarifying. Shall we make {CATEGORY_LABELS[corrected]} the focus of this conversation?",
                identified_category=corrected,
                category_locked=False,
                workflow_stage="confirm_category",
            )

        if result.decision == "small_talk":
            response = result.response.strip() or "I'm here and ready to help."
            category_label = CATEGORY_LABELS.get(proposed_category, proposed_category)
            response += (
                f" Just to make sure we're focused on the right thing, "
                f"shall we make {category_label} the focus of this conversation?"
            )
            return node_result(state, node_name, response)

        if result.decision == "out_of_scope":
            response = result.response.strip() or (
                "I want to keep our conversation centred on what you're working through."
            )
            category_label = CATEGORY_LABELS.get(proposed_category, proposed_category)
            response += f" Shall we continue with {category_label} as the focus?"
            return node_result(state, node_name, response)

        # An ambiguous answer (including a plain "no") must not lock the topic.
        response = result.response.strip() or (
            "No problem. What would you prefer to focus on instead: your career or your relationships?"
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
    result = await ask_gemini(
        InitialClassification,
        INITIAL_QUERY_NODE_PROMPT,
        context,
        state=state,
    )

    if result.category in CATEGORY_LABELS:
        category = result.category
        acknowledgement = result.acknowledgement.strip()
        confirmation = result.confirmation_question.strip()

        if not confirmation:
            confirmation = (
                f"From what you've shared, the main concern seems to centre on your "
                f"{category}. Shall we make {CATEGORY_LABELS[category]} the focus of this conversation?"
            )

        response = " ".join(part for part in [acknowledgement, confirmation] if part)
        return node_result(
            state,
            node_name,
            response,
            initial_query=state.get("initial_query") or latest_message,
            identified_category=category,
            category_locked=False,
            workflow_stage="confirm_category",
        )

    if result.category == "small_talk":
        response = result.small_talk_reply.strip() or "I'm here and ready to help."
        response += " What's been on your mind lately?"
        return node_result(state, node_name, response, workflow_stage="identify")

    if result.category == "unclear":
        acknowledgement = result.acknowledgement.strip()
        question = result.clarification_question.strip() or (
            "Could you tell me a little more about what's been happening?"
        )
        response = " ".join(part for part in [acknowledgement, question] if part)
        return node_result(state, node_name, response, workflow_stage="identify")

    response = result.boundary_message.strip() or (
        "I'm here to help you think through a personal situation or decision. "
        "What's been on your mind lately?"
    )
    return node_result(state, node_name, response, workflow_stage="identify")
