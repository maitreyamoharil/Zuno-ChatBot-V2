"""Profile-aware discovery after explicit category confirmation."""

import re
import logging

from Nodes.chat_reply import (SENTENCE_END, explicit_turn_language, localized,
                              short_sentence, valid_chat_reply)
from Nodes.common import node_result, start_node
from Orchestration.core import run_task
from Services.llm import LLMError
from state import conversation_profile, discovery_questions_asked, MAX_DISCOVERY_QUESTIONS


STOP_REQUEST = re.compile(r"\b(?:just tell|stop asking|no more questions|summari[sz]e|give me (?:the )?(?:guidance|answer)|seedha batao|bas batao|aur sawaal nahi)\b", re.IGNORECASE)
logger = logging.getLogger(__name__)

GENERIC_QUESTION = re.compile(
    r"\b(?:put that another way|tell me (?:a little |a bit )?more|elaborate|explain (?:a bit |a little )?more|"
    r"(?:thoda|thodi) aur (?:bata|samjha)|aur (?:batao|samjhao)|clarify (?:that|your concern))\b",
    re.IGNORECASE,
)


def shown_questions(state: dict) -> set[str]:
    """Compare only questions shown by ZUNO, not the user's own questions."""
    questions = set()
    for message in state.get("chat_history", []):
        if message.get("role") != "assistant":
            continue
        text = message.get("content", "")
        start = 0
        for ending in SENTENCE_END.finditer(text):
            sentence = text[start:ending.end()].strip()
            if sentence.endswith("?"):
                questions.add(sentence.casefold())
            start = ending.end()
    return questions


def usable_discovery_reply(state: dict, result) -> str:
    """Keep a specific question even when its accompanying acknowledgement is too long."""
    reply = " ".join(result.reply.split())
    explicit = explicit_turn_language(state.get("latest_user_message", ""))
    if explicit and result.response_language and result.response_language != explicit:
        return ""
    if state.get("response_language") == "english" and explicit_turn_language(reply) == "hinglish":
        return ""
    if re.search(r"[\u0900-\u097f]", reply):
        return ""
    questions = []
    start = 0
    for ending in SENTENCE_END.finditer(reply):
        sentence = reply[start:ending.end()].strip()
        start = ending.end()
        if sentence.endswith("?"):
            questions.append(sentence)
    if not questions:
        # A standalone courtesy, profile answer or boundary may be a statement.
        if (result.turn_intent != "discovery" and "InitialQueryIdentification" not in state.get("executed_nodes", [])
                and valid_chat_reply(reply)):
            return reply
        return ""
    if len(questions) != 1:
        return ""
    question = short_sentence(questions[0], question=True)
    if not question or GENERIC_QUESTION.search(question) or question.casefold() in shown_questions(state):
        return ""
    if valid_chat_reply(reply):
        return reply
    # The bad acknowledgement must not discard a good question.
    return question


def career_recovery_question(state: dict) -> str:
    """Last-resort, topic-specific questions if the model fails its one rewrite."""
    profile = conversation_profile(state.get("user_details") or {})
    latest = state.get("latest_user_message", "").casefold()
    history = " ".join(item.get("content", "") for item in state.get("chat_history", []) if item.get("role") == "user").casefold()
    placement = bool(re.search(r"\b(?:job|placement|interview|graduate|graduation|engineering|naukri)\b", latest + " " + history))
    candidates = []
    if placement and not re.search(r"\b(?:appl(?:y|ied|ications)|resume|cv)\b", history):
        candidates.append(("Have you started applying for jobs?", "Aapne job applications shuru ki hain?"))
    if placement and not profile.get("skills") and not re.search(r"\b(?:preparation|preparing|practice|taiyari|tayyari)\b", history):
        candidates.append(("How is your job preparation going?", "Job ki preparation kaisi chal rahi hai?"))
    if not placement:
        candidates.append(("What worries you most about your career?", "Career mein sabse zyada chinta kiski hai?"))
    if not profile.get("target_role") and not profile.get("target_industry"):
        candidates.append(("Which roles are you interested in?", "Aapko kaunse roles pasand hain?"))
    candidates.extend((
        ("What worries you most about your career?", "Career mein sabse zyada chinta kiski hai?"),
        ("What's your biggest career obstacle?", "Career mein sabse badi rukawat kya hai?"),
        ("What career outcome are you hoping for?", "Career se aapki kya expectations hain?"),
        ("What have you tried so far?", "Ab tak aapne kya try kiya hai?"),
    ))
    previous = shown_questions(state)
    for english, hinglish in candidates:
        # Check both translations to avoid repeats after a language switch.
        if not {english.casefold(), hinglish.casefold()}.intersection(previous):
            return localized(state, english, hinglish)
    return ""


async def career_conversation_node(state: dict) -> dict:
    node_name = "CareerConversation"
    state = start_node(state, node_name)
    result = await run_task("adaptive_career_turn", state)

    stop_requested = bool(STOP_REQUEST.search(state.get("latest_user_message", "")))
    at_limit = discovery_questions_asked(state) >= MAX_DISCOVERY_QUESTIONS
    if not (result.reconsider_focus or result.ready_to_summarize or stop_requested or at_limit):
        reply = usable_discovery_reply(state, result)
        if not reply:
            logger.info("Repairing invalid or generic adaptive career reply.")
            try:
                result = await run_task("adaptive_career_turn", state, retry=True, rejected_reply=result.reply)
            except LLMError:
                logger.warning("Career reply repair unavailable; using contextual recovery.")
            if not (result.reconsider_focus or result.ready_to_summarize):
                reply = usable_discovery_reply(state, result) or career_recovery_question(state)
        if not (result.reconsider_focus or result.ready_to_summarize):
            if reply:
                return node_result(state, node_name, reply, workflow_stage="career_discovery", open_button=False)
            # Do not loop on generic clarifications if nothing new can be asked.
            return node_result(state, node_name, localized(state, "Select Summarize Now to continue.",
                               "Summarize Now select kijiye."), workflow_stage="ready_to_summarize", open_button=True)

    # A correction reopens identification; any new category needs confirmation.
    if result.reconsider_focus:
        return node_result(
            state, node_name, result.reply,
            workflow_stage="identify", identified_category=None, category_locked=False,
            initial_query="", open_button=False, discovery_questions_asked=0,
        )

    finish = result.ready_to_summarize or stop_requested or at_limit
    if not finish:
        return node_result(
            state, node_name, result.reply,
            workflow_stage="career_discovery", open_button=False,
        )

    return node_result(state, node_name, result.reply, workflow_stage="ready_to_summarize", open_button=True)
