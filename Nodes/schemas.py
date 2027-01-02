"""Structured response schemas for the chatbot's LLM calls."""

import re
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field, StringConstraints

from Orchestration.domains import Category


class ChatTaskOutput(BaseModel):
    response_language: Literal["english", "hinglish"] | None = Field(
        default=None,
        description="Reply in English for English input; Roman-script Hinglish for Hindi or Hinglish input. Retain the previous language for neutral messages.",
    )
    urgent_safety: bool = Field(
        default=False,
        description="The latest user message indicates immediate danger or imminent serious harm.",
    )


class InitialClassification(ChatTaskOutput):
    category: Literal[
        Category, "profile_question", "small_talk", "unclear", "out_of_scope"
    ]
    acknowledgement: str = Field(
        description="A specific, brief acknowledgement of the user's actual concern."
    )
    small_talk_reply: str = Field(
        description="A natural short reply for courtesy messages; otherwise empty."
    )
    clarification_question: str = Field(
        description="One useful clarification question when the concern is unclear."
    )
    confirmation_question: str = Field(
        description="A natural topic-framing question asking the user to confirm the focus."
    )
    boundary_message: str = Field(
        description="A brief, polite response to an unrelated request."
    )


class CategoryConfirmation(ChatTaskOutput):
    decision: Literal[
        "confirm", "correct", "profile_question", "unclear", "small_talk", "out_of_scope"
    ]
    corrected_category: Category | None = None
    response: str = Field(
        description="A short, natural response in the user's language."
    )


class CareerQuestionSelection(ChatTaskOutput):
    opening_message: str = Field(
        description="One short, warm transition into the selected career questions."
    )
    question_ids: list[int] = Field(
        description=(
            "Select up to 5 unique applicable IDs from the supplied 25-question bank. "
            "Order them from most useful to least useful. Never invent IDs."
        )
    )


class InsightQuestionSet(ChatTaskOutput):
    opening_message: str = Field(
        description="One short, natural transition into the discovery questions."
    )
    questions: list[str] = Field(
        description="Three to five focused, non-repetitive questions specific to the concern."
    )


class TopicIntent(ChatTaskOutput):
    intent: Literal[
        "answer_current", "profile_question", "small_talk", "new_personal_topic", "out_of_scope", "unclear"
    ]
    acknowledgement: str = Field(
        description="One specific sentence acknowledging a relevant answer; otherwise empty."
    )
    reply: str = Field(
        description="A short natural reply for small talk; otherwise empty."
    )


_SENTENCE_END = re.compile(r"\.+(?=[\"'”’)]*(?:\s|$))|[!?。！？।॥]+")
_MARKDOWN_BLOCK = re.compile(r"(?:[-+*]|\d+[.)])\s|[#>\x60]|(?:-{3,}|\*{3,}|_{3,})$")


def _validate_final_text(text: str, max_words: int, max_sentences: int) -> str:
    if len(text.splitlines()) != 1 or _MARKDOWN_BLOCK.match(text):
        raise ValueError("Use one plain-text line without a heading or list marker.")
    if len(text.split()) > max_words:
        raise ValueError(f"Use at most {max_words} words.")

    parts = [part.strip(" \t\"'“”‘’()") for part in _SENTENCE_END.split(text)]
    sentences = [part for part in parts if part]
    if not 1 <= len(sentences) <= max_sentences:
        raise ValueError(f"Use at most {max_sentences} short sentences.")
    if any(len(sentence.split()) > 20 or len(sentence) > 140 for sentence in sentences):
        raise ValueError("Keep each sentence within 20 words and 140 characters.")
    return text


def _validate_summary_text(text: str) -> str:
    if len(text.splitlines()) != 1 or _MARKDOWN_BLOCK.match(text):
        raise ValueError("Use one plain-text paragraph without a heading or list marker.")
    return text


SummaryText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1),
    AfterValidator(_validate_summary_text),
]
GuidanceCard = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=240),
    AfterValidator(lambda text: _validate_final_text(text, 36, 2)),
]


class ConversationSummary(BaseModel):
    your_question: SummaryText = Field(description="The user's main question or concern and its context.")
    what_we_understand: list[SummaryText] = Field(
        min_length=1, description="Distinct takeaways grounded in the conversation and relevant profile facts."
    )


class GuidanceSections(BaseModel):
    overall_guidance: GuidanceCard = Field(description="Connect the guidance to the user's goal.")
    career_outlook: GuidanceCard = Field(
        description="Describe engine-supported career or placement prospects and their limits. Do not invent placement probabilities."
    )
    what_you_need: GuidanceCard = Field(description="Name a relevant skill or preparation step to check.")
    action_steps: GuidanceCard = Field(description="Give one or two practical actions the user can take soon.")


class CareerPlan(CareerQuestionSelection):
    excluded_question_ids: list[int] = Field(
        default_factory=list,
        description="Bank IDs whose questions are already answered or do not apply.",
    )


class ReplacementCareerQuestions(ChatTaskOutput):
    questions: list[str] = Field(description="New career questions about missing information.")


class DomainPlan(InsightQuestionSet):
    questions: list[str] = Field(description="Up to five relevant questions about missing facts; empty if ready to summarize.")
    ready_to_summarize: bool = Field(default=False, description="The concern and known context are sufficient; no further questions are necessary.")
    excluded_fallback_numbers: list[int] = Field(
        default_factory=list,
        description="Numbers of fallback questions that are already answered or irrelevant.",
    )


class InsightTurn(TopicIntent):
    localized_question: str = Field(
        default="",
        description="Restate the next unanswered planned question, or the pending question if the user did not answer it, in the chosen response language. At most six words. Empty if no question is needed.",
    )
    also_answered: list[int] = Field(
        default_factory=list,
        description="Numbers of upcoming questions fully answered in the latest message.",
    )


class FollowUpReply(ChatTaskOutput):
    reply: str = Field(min_length=1)


class CareerConversationTurn(ChatTaskOutput):
    reply: str = Field(min_length=1, description="One or two complete sentences, at most eight words and 65 characters each. Ask one specific new career question only when more discovery is needed. When ready to summarize, answer a direct question first, then invite the user to summarize. Never use a generic request to explain again.")
    turn_intent: Literal["discovery", "small_talk", "profile_question", "boundary"] = Field(default="discovery", description="Use discovery for the confirmed concern or career details. Use another value only for a standalone social, profile or unrelated message.")
    ready_to_summarize: bool = Field(
        default=False, description="The main concern and enough relevant context are known, five questions have been asked, or the user wants guidance now. Five is a maximum, not a target."
    )
    reconsider_focus: bool = Field(
        default=False, description="The user explicitly corrects an incorrect initial career interpretation."
    )
