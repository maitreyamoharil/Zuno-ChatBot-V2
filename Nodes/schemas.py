"""Structured response schemas for the chatbot's LLM calls."""

from typing import Literal

from pydantic import BaseModel, Field


Category = Literal["career", "relationship"]


class InitialClassification(BaseModel):
    category: Literal[
        "career", "relationship", "small_talk", "unclear", "out_of_scope"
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


class CategoryConfirmation(BaseModel):
    decision: Literal[
        "confirm", "correct", "unclear", "small_talk", "out_of_scope"
    ]
    corrected_category: Category | None = None
    response: str = Field(
        description="A short, natural response in the user's language."
    )


class CareerQuestionSelection(BaseModel):
    opening_message: str = Field(
        description="One short, warm transition into the selected career questions."
    )
    question_ids: list[int] = Field(
        description=(
            "Select exactly 5 unique question IDs from the supplied 25-question bank. "
            "Order them from most useful to least useful. Never invent IDs."
        )
    )


class InsightQuestionSet(BaseModel):
    opening_message: str = Field(
        description="One short, natural transition into the discovery questions."
    )
    questions: list[str] = Field(
        description="Three to five focused, non-repetitive questions specific to the concern."
    )


class TopicIntent(BaseModel):
    intent: Literal[
        "answer_current", "small_talk", "new_personal_topic", "out_of_scope", "unclear"
    ]
    acknowledgement: str = Field(
        description="One specific sentence acknowledging a relevant answer; otherwise empty."
    )
    reply: str = Field(
        description="A short natural reply for small talk; otherwise empty."
    )


class ConversationSummary(BaseModel):
    your_question: str
    what_we_understand: list[str]
    possible_underlying_factors: list[str]
