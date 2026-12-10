"""Node 2: ask focused questions and keep the chat on its locked concern."""

from Nodes.common import ask_gemini, format_history, node_result, start_node
from Nodes.schemas import InsightQuestionSet, TopicIntent
from SystemPrompt import MORE_INSIGHTS_NODE_PROMPT, TOPIC_INTENT_PROMPT

FALLBACK_QUESTIONS = {
    "career": [
        "What part of your current career situation feels most difficult right now?",
        "What have you tried or considered so far, and what happened?",
        "What would a helpful change or outcome look like over the next few months?",
    ],
    "relationship": [
        "What happened that made this concern important to you now?",
        "How have you and the other person communicated about it so far?",
        "What would you ideally like to change or understand about this relationship?",
    ],
}


def join_acknowledgement(acknowledgement: str, question: str) -> str:
    acknowledgement = acknowledgement.strip()
    if acknowledgement:
        return f"{acknowledgement}\n\n{question}"
    return question


async def more_insights_node(state: dict) -> dict:
    node_name = "MoreInsights"
    state = start_node(state, node_name)

    # Create the question plan only once, after the topic is locked.
    if not state.get("counter_questions"):
        context = f"""
Locked category: {state.get('identified_category')}
User's original concern: {state.get('initial_query')}
Conversation so far:
{format_history(state.get('chat_history', []))}

Create 3 to 5 useful follow-up questions specific to this concern. Avoid information the
user has already supplied. Start with the most useful missing piece of context.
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

        first_question = questions[0]
        opening = result.opening_message.strip()
        response = join_acknowledgement(opening, first_question)

        return node_result(
            state,
            node_name,
            response,
            counter_questions=questions,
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
Pending question: {current_question}
Latest user message: {state.get('latest_user_message', '')}
Recent conversation:
{format_history(state.get('chat_history', []))}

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

    # Record the user's answer only when it is relevant to the pending question.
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
