"""Node 2: ask tailored follow-up questions and stay with the locked concern."""

from Nodes.common import ask_gemini, format_history, node_result, start_node
from Nodes.career_question_bank import (
    CAREER_FALLBACK_ORDER,
    CAREER_QUESTION_BY_ID,
    format_career_question_bank,
)
from Nodes.schemas import CareerQuestionSelection, InsightQuestionSet, TopicIntent
from SystemPrompt import (
    CAREER_QUESTION_SELECTION_PROMPT,
    MORE_INSIGHTS_NODE_PROMPT,
    TOPIC_INTENT_PROMPT,
)


FALLBACK_QUESTIONS = {
    "relationship": [
        "What happened that made this concern important to you now?",
        "How have you and the other person communicated about it so far?",
        "What would you ideally like to change or understand about this relationship?",
    ]
}


def join_acknowledgement(acknowledgement: str, question: str) -> str:
    acknowledgement = acknowledgement.strip()
    if acknowledgement:
        return f"{acknowledgement}\n\n{question}"
    return question


def select_valid_career_questions(question_ids: list[int]) -> tuple[list[int], list[str]]:
    """Keep unique valid IDs and guarantee a plan of at least five questions."""
    selected_ids: list[int] = []

    for question_id in question_ids:
        try:
            question_id = int(question_id)
        except (TypeError, ValueError):
            continue

        if question_id in CAREER_QUESTION_BY_ID and question_id not in selected_ids:
            selected_ids.append(question_id)
        if len(selected_ids) == 10:
            break

    # Defensive fallback: the model is instructed to return 5-10 IDs, but this
    # guarantees a usable plan if it returns too few or invalid IDs.
    for question_id in CAREER_FALLBACK_ORDER:
        if len(selected_ids) >= 5:
            break
        if question_id not in selected_ids:
            selected_ids.append(question_id)

    questions = [CAREER_QUESTION_BY_ID[qid]["question"] for qid in selected_ids]
    return selected_ids, questions


async def create_career_question_plan(state: dict) -> tuple[str, list[int], list[str]]:
    """Ask Gemini to choose 5-10 relevant questions from the fixed 25-question bank."""
    context = f"""
USER NAME: {state.get('user_name') or 'Not provided'}
USER DETAILS: {state.get('user_details') or {}}
LOCKED CATEGORY: career
USER'S INITIAL CONCERN: {state.get('initial_query')}
LATEST USER MESSAGE: {state.get('latest_user_message')}

FULL CONVERSATION SO FAR:
{format_history(state.get('chat_history', []), limit=40)}

THE 25-QUESTION CAREER BANK:
{format_career_question_bank()}

Select 5 to 10 unique IDs for this specific user. Do not select questions the user has
already answered or profile details that are already supplied. Return IDs in the order
that they should be asked. Also write one short opening_message.
"""
    result = await ask_gemini(
        CareerQuestionSelection,
        CAREER_QUESTION_SELECTION_PROMPT,
        context,
        state=state,
    )

    selected_ids, questions = select_valid_career_questions(result.question_ids)
    opening_message = result.opening_message.strip()
    return opening_message, selected_ids, questions


async def create_other_question_plan(state: dict) -> tuple[str, list[str]]:
    """Keep the existing shorter question plan for non-career categories."""
    context = f"""
Locked category: {state.get('identified_category')}
User's original concern: {state.get('initial_query')}
User details: {state.get('user_details') or {}}
Conversation so far:
{format_history(state.get('chat_history', []), limit=40)}

Create 3 to 5 concise follow-up questions specific to this concern. Avoid asking for
information already supplied. Explore the situation, what has happened, what the user
has tried, and what they hope to understand or change. Ask only one question per turn.
"""
    result = await ask_gemini(
        InsightQuestionSet,
        MORE_INSIGHTS_NODE_PROMPT,
        context,
        state=state,
    )
    questions = [q.strip() for q in result.questions if q and q.strip()][:5]
    fallback = FALLBACK_QUESTIONS.get(state.get("identified_category"), [])

    for question in fallback:
        if len(questions) >= 3:
            break
        if question not in questions:
            questions.append(question)

    if not questions:
        questions = [
            "Could you walk me through what's been happening and what feels most important to understand?"
        ]

    return result.opening_message.strip(), questions


async def more_insights_node(state: dict) -> dict:
    node_name = "MoreInsights"
    state = start_node(state, node_name)

    # Build the question plan once, after the user confirms the topic. If an active
    # pre-v3.1 career session has an old 3-5 question plan but no bank IDs, refresh it
    # using the full conversation history so it gets the new 5-10 question behaviour.
    category = state.get("identified_category")
    needs_new_career_plan = (
        category == "career" and not state.get("counter_question_ids")
    )
    if not state.get("counter_questions") or needs_new_career_plan:

        if category == "career":
            opening, question_ids, questions = await create_career_question_plan(state)
        else:
            opening, questions = await create_other_question_plan(state)
            question_ids = []

        first_question = questions[0]
        response = join_acknowledgement(opening, first_question)

        return node_result(
            state,
            node_name,
            response,
            counter_questions=questions,
            counter_question_ids=question_ids,
            counter_answers=[],
            current_question=first_question,
            workflow_stage="insights",
            open_button=False,
        )

    questions = list(state.get("counter_questions", []))
    answers = list(state.get("counter_answers", []))
    current_question = state.get("current_question", "")

    if questions and len(answers) >= len(questions):
        return node_result(
            state,
            node_name,
            "We've covered the important parts of this. You can select **Summarize Now** whenever you're ready.",
            current_question="",
            workflow_stage="ready_to_summarize",
            open_button=True,
        )

    context = f"""
Locked category: {state.get('identified_category')}
Original concern: {state.get('initial_query')}
User name: {state.get('user_name') or 'Not provided'}
User details: {state.get('user_details') or {}}
Pending question: {current_question}
Latest user message: {state.get('latest_user_message', '')}
Recent conversation:
{format_history(state.get('chat_history', []), limit=40)}

Classify the latest message. A relevant answer or clarification is answer_current. A
brief courtesy exchange is small_talk. A different personal concern is new_personal_topic.
General trivia or an unrelated task is out_of_scope. If uncertain, choose unclear.
"""
    intent = await ask_gemini(
        TopicIntent,
        TOPIC_INTENT_PROMPT,
        context,
        state=state,
    )

    if intent.intent == "small_talk":
        small_talk = intent.reply.strip() or "I'm here with you."
        return node_result(
            state,
            node_name,
            f"{small_talk}\n\nWhen you're ready: {current_question}",
            workflow_stage="insights",
        )

    if intent.intent == "new_personal_topic":
        response = (
            "That sounds like a separate concern, and it deserves its own space. "
            "Let's keep this conversation focused on the topic we agreed to explore. "
            f"For now: {current_question}"
        )
        return node_result(state, node_name, response, workflow_stage="insights")

    if intent.intent == "out_of_scope":
        response = (
            "I'd like to keep our conversation centred on the personal situation we're "
            f"working through. Let's return to this: {current_question}"
        )
        return node_result(state, node_name, response, workflow_stage="insights")

    if intent.intent == "unclear":
        response = (
            "I may have missed how that connects to what we're exploring. "
            f"Could you say a little more about this? {current_question}"
        )
        return node_result(state, node_name, response, workflow_stage="insights")

    # Save the latest message only when it is relevant to the pending question.
    answers.append(
        {
            "question": current_question,
            "answer": state.get("latest_user_message", ""),
        }
    )
    next_index = len(answers)
    acknowledgement = intent.acknowledgement.strip() or "Thanks, that adds useful context."

    if next_index < len(questions):
        next_question = questions[next_index]
        response = join_acknowledgement(acknowledgement, next_question)
        return node_result(
            state,
            node_name,
            response,
            counter_answers=answers,
            current_question=next_question,
            workflow_stage="insights",
            open_button=False,
        )

    response = (
        f"{acknowledgement}\n\nI have enough context to bring the main points together. "
        "You can select **Summarize Now** whenever you're ready."
    )
    return node_result(
        state,
        node_name,
        response,
        counter_answers=answers,
        current_question="",
        workflow_stage="ready_to_summarize",
        open_button=True,
    )
