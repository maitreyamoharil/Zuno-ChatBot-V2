"""Node 2: ask tailored follow-up questions and stay with the locked concern."""

import re

from Nodes.chat_reply import MAX_FOLLOW_UP_WORDS, chat_reply, localized, reply_fallback, short_sentence
from Nodes.common import node_result, start_node
from Orchestration.core import run_task
from Orchestration.domains import DOMAINS
from Nodes.career_question_bank import (
    CAREER_FALLBACK_ORDER,
    CAREER_QUESTION_BY_ID,
)
from Services.llm import LLMError
from state import ADAPTIVE_CAREER_FLOW, conversation_profile


GENERIC_QUESTION = "What matters most to you?"
SUMMARY_INVITATION = "Select Summarize Now whenever you feel ready."
CAREER_QUESTION_COUNT = 5
FINAL_YEAR_EDUCATION = re.compile(r"final[ -]year(?:\s+(?:of\s+|in\s+)?(.+))?", re.IGNORECASE)


def summary_invitation(state: dict) -> str:
    return localized(state, SUMMARY_INVITATION, "Ready hain toh Summarize Now select kijiye.")


HINGLISH_BANK_QUESTIONS = (
    "Aapka current career stage kya hai?", "Aapka study field kya hai?",
    "Aapka current work field kya hai?", "Aapka experience kitna hai?",
    "Aapka last role kya tha?", "Kaunsi industry aapko pasand hai?",
    "Career break kab shuru hua?", "Wapas jaane mein kya madad karega?",
    "Yeh baat ab kyun aayi?", "Sabse zyada chinta kiski hai?",
    "Kaam mein sabse mushkil kya hai?", "Career change kyun soch rahe hain?",
    "Kaunsi career direction pasand hai?", "Aapka long-term career goal kya hai?",
    "Kaunsi skill sabse strong hai?", "Kaunsi skill develop karna chahenge?",
    "Aapka practical experience kya hai?", "Job search kaise kar rahe hain?",
    "Applications kaisi chal rahi hain?", "Sabse badi rukawat kya rahi?",
    "Kin opportunities se growth mili?", "Team ka kya asar padta hai?",
    "Decision ki deadline kya hai?", "Agla step kis cheez se rukega?",
    "Yeh chat kaise useful hogi?",
)

HINGLISH_DOMAIN_FALLBACKS = {
    "relationship": ("Relationship mein sabse mushkil kya hai?", "Ispar kaise baat ki hai?", "Relationship kaise behtar ho sakta hai?", "Kis support ki zaroorat hai?", "Kaunsa next step aasaan lagega?"),
    "health": ("Iska aap par kya asar hai?", "Haal mein kya notice kiya?", "Kis support ki zaroorat hai?"),
    "wealth": ("Aapka long-term goal kya hai?", "Iski zaroorat kab padegi?", "Kis uncertainty ki chinta hai?"),
    "finance": ("Kaunsa kharcha sabse urgent hai?", "Kaunsi deadline sabse important hai?", "Aapne kya try kiya hai?"),
    "growth": ("Kaunsa change sabse important hai?", "Kya cheez rok rahi hai?", "Pehle kis cheez se madad mili?"),
    "other": ("Abhi sabse zaroori kya hai?", "Kis baat par uncertainty hai?", "Decision lene mein kya madad karega?"),
}


def fixed_question(state: dict, question: str, question_id: int | None = None) -> str:
    if state.get("response_language") != "hinglish":
        return question
    if question_id in CAREER_QUESTION_BY_ID:
        return HINGLISH_BANK_QUESTIONS[question_id - 1]
    category = state.get("identified_category")
    domain = DOMAINS.get(category)
    if domain and question in domain.fallback:
        return HINGLISH_DOMAIN_FALLBACKS[category][domain.fallback.index(question)]
    return localized(state, question, "Aapke liye sabse zaroori kya hai?") if question == GENERIC_QUESTION else question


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
    """Ask the model to choose five relevant questions from the fixed 25-question bank."""
    result = await run_task("plan_discovery", state)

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
        replacements = await run_task(
            "replace_career_questions", state, selected=questions,
            excluded=excluded.union(result.excluded_question_ids), missing=missing,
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
            opening = short_sentence(localized(state, f"You're in your final year of {study_subject}.", f"Aap {study_subject} ke final year mein hain."))
        opening = opening or localized(state, "You're in your final year.", "Aap final year mein hain.")
    return opening, selected_ids, questions


async def create_other_question_plan(state: dict) -> tuple[str, list[str]]:
    """Keep the existing shorter question plan for non-career categories."""
    fallback = DOMAINS[state["identified_category"]].fallback
    result = await run_task("plan_discovery", state, fallback=fallback)
    clean_questions = (
        short_sentence(question, question=True, max_words=MAX_FOLLOW_UP_WORDS)
        for question in result.questions
    )
    questions = list(dict.fromkeys(question for question in clean_questions if question))[:5]
    excluded = set(result.excluded_fallback_numbers)

    if state.get("career_flow_version") == ADAPTIVE_CAREER_FLOW and result.ready_to_summarize:
        return short_sentence(result.opening_message), []

    # New sessions may choose fewer than three valid questions. An empty plan
    # without an explicit readiness signal still uses the existing safe fallback.
    minimum = len(questions) if state.get("career_flow_version") == ADAPTIVE_CAREER_FLOW and questions else 3
    for number, question in enumerate(fallback, start=1):
        if len(questions) >= minimum:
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
    domain = DOMAINS.get(category)
    fallback = domain.fallback if domain else ()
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

        if not questions:
            return node_result(state, node_name, chat_reply(opening, summary_invitation(state), state),
                               current_question="", workflow_stage="ready_to_summarize", open_button=True)
        first_question = fixed_question(state, questions[0], question_ids[0] if question_ids else None)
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
            chat_reply("", summary_invitation(state), state),
            current_question="",
            workflow_stage="ready_to_summarize",
            open_button=True,
        )

    current_index = len(answers)
    original_question = state.get("current_question") or questions[current_index]
    intent = await run_task("assess_discovery_answer", state)

    if intent.intent == "profile_question":
        return node_result(state, node_name, short_sentence(intent.reply) or reply_fallback(state))

    if intent.intent != "answer_current":
        current_question = fixed_question(state, display_question(questions, question_ids, current_index, category), question_ids[current_index] if current_index < len(question_ids) else None)
        current_question = short_sentence(intent.localized_question, question=True, max_words=MAX_FOLLOW_UP_WORDS) or current_question
        if intent.intent == "small_talk":
            statement = short_sentence(intent.reply)
        else:
            statement = {
                "new_personal_topic": localized(state, "Let's stay with this topic.", "Chaliye isi topic par baat karte hain."),
                "out_of_scope": localized(state, "Let's focus on your concern.", "Chaliye aapki concern par focus karte hain."),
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
        next_question = fixed_question(state, display_question(questions, question_ids, next_index, category), question_ids[next_index] if next_index < len(question_ids) else None)
        next_question = short_sentence(intent.localized_question, question=True, max_words=MAX_FOLLOW_UP_WORDS) or next_question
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

    response = chat_reply(acknowledgement, summary_invitation(state), state)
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
