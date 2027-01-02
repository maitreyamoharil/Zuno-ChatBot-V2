"""Resolve workflow tasks before building context or calling a provider."""

from collections.abc import Callable
from dataclasses import dataclass

from pydantic import BaseModel

import SystemPrompt as prompts
from Nodes import schemas
from Nodes.chat_reply import explicit_turn_language
from Orchestration import context
from Orchestration.domains import DOMAINS, DOMAIN_OPTIONS
from Services import llm
from Services.career_engine import load_career_evidence
from state import ADAPTIVE_CAREER_FLOW


class UrgentSafetyTurn(Exception):
    """The current chat turn needs an immediate safety response."""

    def __init__(self, language: str = "english"):
        self.language = language


URGENT_SAFETY_REPLY = "Please contact local emergency services now."
URGENT_SAFETY_REPLY_HINGLISH = "Please abhi local emergency services se sampark karein."


def is_urgent_safety_reply(reply: str | None) -> bool:
    return reply in {URGENT_SAFETY_REPLY, URGENT_SAFETY_REPLY_HINGLISH}


URGENT_SAFETY_INSTRUCTIONS = (
    "Check the latest user message for immediate danger or imminent serious harm "
    "to the user or someone else, including a possible medical emergency. If it "
    "indicates immediate danger, set urgent_safety to true even if the message also "
    "answers a question or confirms the topic. Supply any required schema fields "
    "without progressing the consultation. For other turns, set urgent_safety to false."
)


@dataclass(frozen=True)
class Task:
    stage: str
    schema: type[BaseModel]
    prompt: str
    build_context: Callable[..., str]
    required: tuple[str, ...]
    category: str | None = None
    retry_prefix: str = ""


REPLACEMENTS = (
    "Write distinct follow-up questions about this user's remaining career concerns. "
    "Ask for one missing detail per question, using at most six words. "
    "Avoid the selected and excluded topics, including rephrased bank questions. "
    "Use the profile and conversation to avoid asking for any known details."
)

FOLLOW_UP = (
    "Answer the user's follow-up about their ongoing career conversation or saved guidance. "
    "Use the supplied conversation and guidance as context. Treat engine scores as estimates. "
    "Give the single most useful takeaway. If asked about placement, answer based on saved engine "
    "results and profile; do not mistake a role score for a placement chance or guarantee hiring. "
    "Do not restart discovery. If needed, ask one question of at most six words.\n\n"
    + prompts.CHAT_REPLY_RULES
)

TASKS = {
    "identify_intent": Task(
        "identify", schemas.InitialClassification, prompts.INITIAL_QUERY_NODE_PROMPT,
        context.identify, ("latest_user_message",),
    ),
    "adaptive_career_turn": Task(
        "career_discovery", schemas.CareerConversationTurn, prompts.ADAPTIVE_CAREER_PROMPT,
        context.adaptive_career, ("initial_query", "chat_history", "latest_user_message"), category="career",
        retry_prefix=("Your previous discovery reply was too long, repeated, generic, or in the wrong language. "
                      "Use the latest user message and known profile; do not ask the user to explain again. "
                      "If more discovery is genuinely needed, return one specific career question, at most eight words "
                      "and 65 characters. If you have enough context or the user wants direct guidance, answer any "
                      "direct question first, invite them to summarize, and set ready_to_summarize=true.\n\n"),
    ),
    "confirm_category": Task(
        "confirm_category", schemas.CategoryConfirmation, prompts.CATEGORY_CONFIRMATION_PROMPT,
        context.confirm, ("identified_category", "latest_user_message"),
    ),
    "replace_career_questions": Task(
        "insights", schemas.ReplacementCareerQuestions, REPLACEMENTS,
        context.replacements, ("initial_query",), category="career",
    ),
    "assess_discovery_answer": Task(
        "insights", schemas.InsightTurn, prompts.TOPIC_INTENT_PROMPT,
        context.assessment, ("identified_category", "counter_questions", "counter_answers", "latest_user_message"),
    ),
    "summarize_consultation": Task(
        "ready_to_summarize", schemas.ConversationSummary, prompts.SUMMARIZE_CONVERSATION_NODE_PROMPT,
        context.summary, ("identified_category", "initial_query", "counter_answers"),
    ),
    "generate_guidance": Task(
        "summarized", schemas.GuidanceSections, prompts.CAREER_GUIDANCE_PROMPT,
        context.guidance, ("summary", "chat_history"), category="career",
    ),
    "answer_follow_up": Task(
        "follow_up", schemas.FollowUpReply, FOLLOW_UP,
        context.follow_up, ("summary", "guidance", "chat_history", "latest_user_message"),
        category="career", retry_prefix="Use one or two plain-text sentences of at most eight words each.\n\n",
    ),
}

DISCOVERY_TASKS = {
    "career": Task(
        "insights", schemas.CareerPlan, prompts.CAREER_QUESTION_SELECTION_PROMPT,
        context.career_plan, ("initial_query", "identified_category"),
    ),
    **{
        category: Task(
            "insights", schemas.DomainPlan, prompts.MORE_INSIGHTS_NODE_PROMPT,
            context.domain_plan, ("initial_query", "identified_category"),
        )
        for category in DOMAINS if category != "career"
    },
}

GUIDANCE_ENGINES = {"career": load_career_evidence}


def resolve_task(name: str, state: dict) -> Task:
    category = state.get("identified_category")
    task = DISCOVERY_TASKS.get(category) if name == "plan_discovery" else TASKS.get(name)
    if task is None or task.stage != state.get("workflow_stage"):
        raise ValueError(f"Unavailable task for this workflow stage: {name}")
    if task.category and task.category != category:
        raise ValueError(f"Invalid category for {name}")
    for field in task.required:
        if state.get(field) is None:
            raise ValueError(f"Missing {field} for {name}")
    return task


async def run_task(name: str, state: dict, *, retry: bool = False, **inputs) -> BaseModel:
    task = resolve_task(name, state)
    if retry and not task.retry_prefix:
        raise ValueError(f"Retry prompt unavailable for {name}")
    user_context = task.build_context(state, **inputs)
    instructions = task.retry_prefix + task.prompt if retry else task.prompt
    if name in {"identify_intent", "confirm_category"}:
        instructions += (
            f"\n\nSupported domains:\n{DOMAIN_OPTIONS}\n"
            "For overlapping domains, use the user's immediate goal. Use unclear "
            "and ask one focused question if the primary goal is ambiguous. "
            "Use other only for a meaningful personal concern outside the named domains."
        )
    domain = DOMAINS.get(state.get("identified_category"))
    if domain and name not in {"identify_intent", "confirm_category"}:
        instructions += f"\n\nDomain guardrails: {domain.guardrails}"
        if name == "summarize_consultation":
            instructions += f"\nSummary emphasis: {domain.summary}"
        elif name in {"plan_discovery", "replace_career_questions", "assess_discovery_answer", "adaptive_career_turn"}:
            instructions += f"\nDiscovery focus: {domain.discovery}"
    if issubclass(task.schema, schemas.ChatTaskOutput):
        instructions += f"\n\n{URGENT_SAFETY_INSTRUCTIONS}"
        explicit_language = explicit_turn_language(state.get("latest_user_message", ""))
        if explicit_language:
            instructions += f"\nThe latest user message's resolved language is {explicit_language}. Reply in that language and set response_language accordingly."
    else:
        instructions += "\n\nThis action has no new user message. Use the previous resolved reply language for all user-facing text."
        explicit_language = None
    use_adaptive_profile = state.get("career_flow_version") == ADAPTIVE_CAREER_FLOW
    profile_state = context.adaptive_profile_state(state) if use_adaptive_profile else state
    system_prompt = f"{context.build_dynamic_system_prompt(profile_state)}\n\n{instructions}"
    result = await llm.generate_structured(task.schema, system_prompt, user_context)
    output = task.schema.model_validate(result)
    if isinstance(output, schemas.ChatTaskOutput):
        if explicit_language or output.response_language:
            state["response_language"] = explicit_language or output.response_language
        if output.urgent_safety:
            raise UrgentSafetyTurn(state.get("response_language", "english"))
    return output


async def generate_guidance(state: dict) -> dict:
    # Validate the stage and required inputs before making the external engine call.
    resolve_task("generate_guidance", state)
    domain = DOMAINS[state["identified_category"]]
    engine = GUIDANCE_ENGINES[domain.guidance_engine]
    evidence = await engine(state["user_id"])
    sections = await run_task("generate_guidance", state, career_context=evidence.prompt_context)
    guidance = {
        "sections": sections.model_dump(),
        "engine": evidence.direction.model_dump() if evidence.direction is not None else None,
    }
    if state.get("career_flow_version") == ADAPTIVE_CAREER_FLOW:
        # Save the validated overview so later questions use the same actual results.
        guidance["engine_overview"] = evidence.prompt_context
    return guidance
