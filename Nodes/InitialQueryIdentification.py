"""Node 1: identify the main concern and explicitly lock its category."""

from Nodes.chat_reply import chat_reply, localized, reply_fallback, short_sentence
from Nodes.common import node_result, start_node
from Orchestration.core import run_task
from Orchestration.domains import DOMAINS
from state import ADAPTIVE_CAREER_FLOW

PERSONAL_INVITATION = "What would you like to talk about today?"
BOUNDARY = "I can help you think through personal concerns."


def confirmation_question(category: str | None, state: dict | None = None) -> str:
    domain = DOMAINS.get(category)
    if (state or {}).get("response_language") == "hinglish":
        label = domain.label.lower() if domain and category != "other" else "is baat"
        return f"Kya hum {label} par focus karein?"
    if domain:
        if " " in domain.label:
            return f"Shall we focus on {domain.label.lower()}?"
        return f"Shall we make {domain.label.lower()} our focus for today?"
    return "What would you like to focus on?"


def career_confirmation(state: dict) -> str:
    """Name the concern and require an explicit category lock before discovery."""
    first_name = str(state.get("user_name") or "").strip().split()
    acknowledgement = localized(state, "You're concerned about your career.", "Aap apne career ko lekar pareshan hain.")
    if first_name:
        acknowledgement = short_sentence(localized(state, f"You're concerned about your career, {first_name[0]}.",
            f"{first_name[0]}, aapko career ki chinta hai.")) or acknowledgement
    return chat_reply(acknowledgement, localized(state, "Shall we lock in career for today?", "Kya career par focus karein?"), state)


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
                chat_reply(short_sentence(result.response), localized(state, "We can start with what matters most.", "Chaliye zaroori baat se shuru karte hain."), state),
                category_locked=True,
                workflow_stage="insights",
            )

        if result.decision == "profile_question":
            return node_result(state, node_name, short_sentence(result.response) or reply_fallback(state))

        if result.decision == "correct" and result.corrected_category:
            corrected = result.corrected_category
            return node_result(
                state,
                node_name,
                career_confirmation(state) if adaptive and corrected == "career" else chat_reply(short_sentence(result.response), confirmation_question(corrected, state), state),
                identified_category=corrected,
                initial_query=latest_message if corrected != proposed_category else state.get("initial_query"),
                category_locked=False,
                workflow_stage="confirm_category",
            )

        if result.decision in {"small_talk", "out_of_scope"}:
            fallback = localized(state, "I am here to talk things through.", "Main aapki baat sunne ke liye hoon.") if result.decision == "small_talk" else localized(state, BOUNDARY, "Main personal concerns mein madad kar sakta hoon.")
            response = chat_reply(
                short_sentence(result.response) or fallback, confirmation_question(proposed_category, state), state
            )
            return node_result(state, node_name, response)

        # An ambiguous answer (including a plain "no") must not lock the topic.
        response = chat_reply(
            localized(state, "We can choose a different topic together.", "Hum koi doosra topic chun sakte hain."),
            short_sentence(result.response, question=True) or localized(state, PERSONAL_INVITATION, "Aaj aap kis baare mein baat karenge?"), state,
        )
        return node_result(state, node_name, response)

    # First message: identify a likely category, but do not lock it yet.
    result = await run_task("identify_intent", state)

    if result.category in DOMAINS:
        category = result.category
        response = career_confirmation(state) if adaptive and category == "career" else chat_reply(
            short_sentence(result.acknowledgement),
            short_sentence(result.confirmation_question, question=True)
            or confirmation_question(category, state), state,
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
        return node_result(state, node_name, short_sentence(result.acknowledgement) or reply_fallback(state))

    if result.category == "small_talk":
        if latest_message.casefold().strip(" .!?,") in {"hi", "hello", "hey", "namaste"}:
            # The opening message already introduced ZUNO; don't reintroduce it.
            response = localized(state, "Hey! What's on your mind?", "Namaste! Aaj kya chal raha hai?")
            return node_result(state, node_name, response, workflow_stage="identify")
        response = chat_reply(
            short_sentence(result.small_talk_reply) or localized(state, "I am here to talk things through.", "Main aapki baat sunne ke liye hoon."),
            localized(state, PERSONAL_INVITATION, "Aaj aap kis baare mein baat karenge?"), state,
        )
        return node_result(state, node_name, response, workflow_stage="identify")

    if result.category == "unclear":
        response = chat_reply(
            short_sentence(result.acknowledgement),
            short_sentence(result.clarification_question, question=True)
            or localized(state, "Could you tell me a little more?", "Kya aap thoda aur bata sakte hain?"), state,
        )
        return node_result(state, node_name, response, workflow_stage="identify")

    response = chat_reply(
        short_sentence(result.boundary_message) or localized(state, BOUNDARY, "Main personal concerns mein madad kar sakta hoon."),
        localized(state, PERSONAL_INVITATION, "Aaj aap kis baare mein baat karenge?"), state,
    )
    return node_result(state, node_name, response, workflow_stage="identify")
