"""Node 2: ask tailored follow-up questions and stay with the locked concern."""

import re

from pydantic import BaseModel, Field

from Nodes.chat_reply import MAX_FOLLOW_UP_WORDS, REPLY_FALLBACK, chat_reply, short_sentence
from Nodes.common import ask_llm, format_history, node_result, start_node
from Nodes.career_question_bank import (
    CAREER_FALLBACK_ORDER,
    CAREER_QUESTION_BY_ID,
    format_career_question_bank,
)
from Nodes.schemas import CareerQuestionSelection, InsightQuestionSet, TopicIntent
from Services.llm import LLMError
from state import conversation_profile
from SystemPrompt import (
    CAREER_QUESTION_SELECTION_PROMPT,
    MORE_INSIGHTS_NODE_PROMPT,
    TOPIC_INTENT_PROMPT,
)


FALLBACK_QUESTIONS = {"relationship": [
    "What's hardest about this relationship?",
    "How have you discussed it?",
    "What would improve this relationship?",
    "What support would help?",
    "What next step feels manageable?",
]}
GENERIC_QUESTION = "What matters most to you?"
SUMMARY_INVITATION = "Select Summarize Now whenever you feel ready."
CAREER_QUESTION_COUNT = 5
FINAL_YEAR_EDUCATION = re.compile(r"final[ -]year(?:\s+(?:of\s+|in\s+)?(.+))?", re.IGNORECASE)


class CareerPlan(CareerQuestionSelection):
    excluded_question_ids: list[int] = Field(
        default_factory=list,
        description="Bank IDs whose questions are already answered or do not apply.",
    )


class ReplacementCareerQuestions(BaseModel):
    questions: list[str] = Field(description="New career questions about missing information.")


class RelationshipPlan(InsightQuestionSet):
    excluded_fallback_numbers: list[int] = Field(
        default_factory=list,
        description="Numbers of fallback questions that are already answered or irrelevant.",
    )


class InsightTurn(TopicIntent):
    also_answered: list[int] = Field(
        default_factory=list,
        description="Numbers of upcoming questions fully answered in the latest message.",
    )


def career_fallback_context(state: dict, profile: dict, study_subject: str) -> tuple[list[int], set[int]]:
    """Use explicit career facts even if the model returns a malformed ID list."""
    user_messages = [
        item.get("content", "") for item in state.get("chat_history", [])
        if item.get("role") == "user"
    ]
    self_description = " ".join([
        state.get("initial_query") or "",
        *user_messages,
        state.get("latest_user_message") or "",
    ]).casefold()
    role = profile.get("current_role") or profile.get("job_title")
    occupation = str(profile.get("occupation") or "").strip().casefold()
    stage = " ".join(str(profile.get(key) or "") for key in (
        "career_stage", "employment_status", "education",
    )).strip().casefold()
    student = re.search(r"\b(?:student|final[ -]year)\b", f"{stage} {occupation}") or re.search(
        r"\bi(?: am|'m) (?:a |an )?(?:(?:final.year|college|university) )?student\b"
        r"|\bi(?: am|'m) studying\b",
        self_description,
    )
    working_role = re.search(
        r"\bi (?:work|am working) as (?:a |an )?\w+", self_description
    )
    role = role or working_role or (occupation and not student and occupation not in {
        "unemployed", "retired", "none", "unknown",
    })
    employed = role or re.search(r"\b(?:employed|working|full-time|part-time)\b", stage)

    excluded = set()
    if role:
        excluded.add(5)
    for field, question_id in (
        ("current_field", 3), ("target_industry", 6),
        ("career_break_length", 7), ("target_role", 13), ("deadline", 23),
    ):
        if profile.get(field):
            excluded.add(question_id)
    excluded.update(
        question_id for question_id, item in CAREER_QUESTION_BY_ID.items()
        if item["topic"] != "education" and profile.get(item["topic"])
    )
    if study_subject:
        excluded.add(2)
    if student or employed or profile.get("career_stage") or profile.get("employment_status"):
        excluded.add(1)

    if employed:
        return [10, 21, 14, 22, 23], excluded
    if student:
        excluded.update({3, 5, 11, 21, 22})
        return [13, 17, 15, 16, 23], excluded
    return [], excluded


def select_valid_career_questions(
    question_ids: list[int],
    known_exclusions: set[int],
    model_exclusions: list[int],
    preferred_ids: list[int],
) -> tuple[list[int], list[str]]:
    """Keep up to five unique bank questions that still apply."""
    selected_ids: list[int] = []

    excluded_ids = known_exclusions.union(model_exclusions)
    candidates = [
        qid for qid in [*question_ids, *preferred_ids, *CAREER_FALLBACK_ORDER]
        if qid not in excluded_ids
    ]
    for question_id in candidates:
        if question_id in CAREER_QUESTION_BY_ID and question_id not in selected_ids:
            selected_ids.append(question_id)
        if len(selected_ids) == CAREER_QUESTION_COUNT:
            break

    questions = [CAREER_QUESTION_BY_ID[qid]["question"] for qid in selected_ids]
    return selected_ids, questions


async def create_career_question_plan(state: dict) -> tuple[str, list[int], list[str]]:
    """Ask Gemini to choose five relevant questions from the fixed 25-question bank."""
    context = f"""
LOCKED CATEGORY: career
USER'S INITIAL CONCERN: {state.get('initial_query')}
LATEST USER MESSAGE: {state.get('latest_user_message')}

FULL CONVERSATION SO FAR:
{format_history(state.get('chat_history', []), limit=40)}

THE 25-QUESTION CAREER BANK:
{format_career_question_bank()}
"""
    result = await ask_llm(
        CareerPlan,
        CAREER_QUESTION_SELECTION_PROMPT,
        context,
        state=state,
    )

    profile = conversation_profile(state.get("user_details") or {})
    education = FINAL_YEAR_EDUCATION.fullmatch(str(profile.get("education") or "").strip())
    education_subject = education[1] if education and education[1] else ""
    if re.match(r"student\b", education_subject, re.IGNORECASE):
        education_subject = ""
    study_subject = str(profile.get("field_of_study") or education_subject)
    preferred, excluded = career_fallback_context(state, profile, study_subject)
    selected_ids, questions = select_valid_career_questions(
        result.question_ids, excluded, result.excluded_question_ids, preferred
    )
    if missing := CAREER_QUESTION_COUNT - len(questions):
        replacements = await ask_llm(
            ReplacementCareerQuestions,
            "Write distinct follow-up questions about this user's remaining career concerns. "
            "Ask for one missing detail per question, using at most six words. "
            "Avoid the selected and excluded topics, including rephrased bank questions. "
            "Use the profile and conversation to avoid asking for any known details.",
            f"{context}\nQuestions already selected: {questions}\n"
            f"Bank IDs to avoid: {sorted(excluded.union(result.excluded_question_ids))}\n"
            f"Number of new questions needed: {missing}",
            state=state,
        )
        reserved = {question.casefold() for question in questions}
        reserved.update(
            CAREER_QUESTION_BY_ID[qid]["question"].casefold()
            for qid in excluded.union(result.excluded_question_ids)
            if qid in CAREER_QUESTION_BY_ID
        )
        for raw_question in replacements.questions:
            question = short_sentence(raw_question, question=True, max_words=MAX_FOLLOW_UP_WORDS)
            if question and question.casefold() not in reserved:
                questions.append(question)
                reserved.add(question.casefold())
                selected_ids.append(-len(questions))
                if len(questions) == CAREER_QUESTION_COUNT:
                    break
        if len(questions) != CAREER_QUESTION_COUNT:
            raise LLMError(502, "ZUNO could not prepare five distinct career follow-up questions.")

    opening = short_sentence(result.opening_message)
    if not opening and education:
        if study_subject:
            opening = short_sentence(f"You're in your final year of {study_subject}.")
        opening = opening or "You're in your final year."
    return opening, selected_ids, questions


async def create_other_question_plan(state: dict) -> tuple[str, list[str]]:
    """Keep the existing shorter question plan for non-career categories."""
    fallback = FALLBACK_QUESTIONS.get(state.get("identified_category"), [])
    numbered_fallback = "\n".join(
        f"{number}. {question}" for number, question in enumerate(fallback, start=1)
    )
    context = f"""
Locked category: {state.get('identified_category')}
User's original concern: {state.get('initial_query')}
Conversation so far:
{format_history(state.get('chat_history', []), limit=40)}

Create 3 to 5 concise follow-up questions specific to this concern. Avoid asking for
information already supplied. Explore the situation, what has happened, what the user
has tried, and what they hope to understand or change. Ask only one question per turn.

If any of these fallback questions are already answered, irrelevant, or duplicate one
of your proposed questions, list their numbers in excluded_fallback_numbers.
{numbered_fallback}
"""
    result = await ask_llm(
        RelationshipPlan,
        MORE_INSIGHTS_NODE_PROMPT,
        context,
        state=state,
    )
    clean_questions = (
        short_sentence(question, question=True, max_words=MAX_FOLLOW_UP_WORDS)
        for question in result.questions
    )
    questions = list(dict.fromkeys(question for question in clean_questions if question))[:5]
    excluded = set(result.excluded_fallback_numbers)

    for number, question in enumerate(fallback, start=1):
        if len(questions) >= 3:
            break
        if number not in excluded and question not in questions:
            questions.append(question)

    if not questions:
        questions = [GENERIC_QUESTION]

    return short_sentence(result.opening_message), questions


def display_question(
    questions: list[str], question_ids: list[int], index: int, category: str | None
) -> str:
    """Render a short question, including for plans stored before validation."""
    if index < len(question_ids) and question_ids[index] in CAREER_QUESTION_BY_ID:
        return CAREER_QUESTION_BY_ID[question_ids[index]]["question"]
    question = short_sentence(questions[index], question=True, max_words=MAX_FOLLOW_UP_WORDS)
    if question:
        return question
    fallback = FALLBACK_QUESTIONS.get(category, [])
    question = fallback[index] if index < len(fallback) else GENERIC_QUESTION
    return question


async def more_insights_node(state: dict) -> dict:
    node_name = "MoreInsights"
    state = start_node(state, node_name)

    # Build the question plan once, after the user confirms the topic. If an active
    # pre-v3.1 career session has an old 3-5 question plan but no bank IDs, refresh it
    # using the full conversation history and the current career question bank.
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
        response = f"{opening} {first_question}".strip()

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
    question_ids = list(state.get("counter_question_ids", []))
    answers = list(state.get("counter_answers", []))

    if len(answers) >= len(questions):
        return node_result(
            state,
            node_name,
            chat_reply("", SUMMARY_INVITATION),
            current_question="",
            workflow_stage="ready_to_summarize",
            open_button=True,
        )

    current_index = len(answers)
    original_question = state.get("current_question") or questions[current_index]
    upcoming = "\n".join(
        f"{index + 1}. {questions[index]}"
        for index in range(current_index + 1, len(questions))
    )
    context = f"""
Locked category: {state.get('identified_category')}
Original concern: {state.get('initial_query')}
User name: {state.get('user_name') or 'Not provided'}
Pending question as last shown: {original_question}
Upcoming questions:
{upcoming or 'None'}
Latest user message: {state.get('latest_user_message', '')}
Recent conversation:
{format_history(state.get('chat_history', []), limit=40)}

Classify the latest message. A relevant answer or clarification is answer_current. A
brief courtesy exchange is small_talk. A different personal concern is new_personal_topic.
General trivia or an unrelated task is out_of_scope. If uncertain, choose unclear.
"""
    intent = await ask_llm(
        InsightTurn,
        TOPIC_INTENT_PROMPT,
        context,
        state=state,
    )

    if intent.intent == "profile_question":
        return node_result(state, node_name, short_sentence(intent.reply) or REPLY_FALLBACK)

    if intent.intent != "answer_current":
        current_question = display_question(questions, question_ids, current_index, category)
        if intent.intent == "small_talk":
            statement = short_sentence(intent.reply)
        else:
            statement = {
                "new_personal_topic": "Let's stay with this topic.",
                "out_of_scope": "Let's focus on your concern.",
                "unclear": "",
            }[intent.intent]
        return node_result(
            state,
            node_name,
            f"{statement} {current_question}".strip(),
            current_question=current_question,
            workflow_stage="insights",
        )

    # Credit details volunteered in this answer toward later slots in the same plan.
    upcoming_indices = range(current_index + 1, len(questions))
    volunteered = {number - 1 for number in intent.also_answered}
    answered_indices = [index for index in upcoming_indices if index in volunteered]
    remaining = [index for index in upcoming_indices if index not in volunteered]
    for question in [original_question, *(questions[index] for index in answered_indices)]:
        answers.append({"question": question, "answer": state.get("latest_user_message", "")})

    order = [*range(current_index + 1), *answered_indices, *remaining]
    questions = [questions[index] for index in order]
    if len(question_ids) == len(questions):
        question_ids = [question_ids[index] for index in order]

    next_index = len(answers)
    acknowledgement = short_sentence(intent.acknowledgement)

    if next_index < len(questions):
        next_question = display_question(questions, question_ids, next_index, category)
        return node_result(
            state,
            node_name,
            f"{acknowledgement} {next_question}".strip(),
            counter_questions=questions,
            counter_question_ids=question_ids,
            counter_answers=answers,
            current_question=next_question,
            workflow_stage="insights",
            open_button=False,
        )

    response = chat_reply(acknowledgement, SUMMARY_INVITATION)
    return node_result(
        state,
        node_name,
        response,
        counter_questions=questions,
        counter_question_ids=question_ids,
        counter_answers=answers,
        current_question="",
        workflow_stage="ready_to_summarize",
        open_button=True,
    )
