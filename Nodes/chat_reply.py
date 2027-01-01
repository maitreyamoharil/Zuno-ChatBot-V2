"""Keep consultation replies short enough for compact chat bubbles."""

import re


SENTENCE_END = re.compile(r"[.!?。！？؟…।॥]")
QUESTION_END = frozenset("?？؟")
MARKDOWN_BLOCK = re.compile(r"(?:[-+*#>]|\d+[.)])\s|\x60")
EXTRA_ASK = re.compile(
    r"[,;:]\s*(?:and\s+)?(?:what|where|when|why|how|who|which)\b"
    r"|\band\s+(?:what|where|when|why|how|who|which|can you|do you|did you)\b",
    re.IGNORECASE,
)
MAX_SENTENCE_WORDS = 8
MAX_FOLLOW_UP_WORDS = 6
MAX_SENTENCE_CHARACTERS = 65
MAX_REPLY_CHARACTERS = 132


def short_sentence(
    text: str, *, question: bool = False, max_words: int = MAX_SENTENCE_WORDS
) -> str:
    """Accept a short, complete sentence suitable for the requested slot."""
    text = " ".join(text.split())
    word_count = len(text.split())
    if (
        not text
        or len(text) > MAX_SENTENCE_CHARACTERS
        or word_count > max_words
        or not any(character.isalnum() for character in text)
        or MARKDOWN_BLOCK.match(text)
    ):
        return ""

    endings = list(SENTENCE_END.finditer(text))
    if len(endings) != 1 or endings[0].end() != len(text):
        return ""
    if (text[-1] in QUESTION_END) != question:
        return ""
    if question and EXTRA_ASK.search(text):
        return ""
    return text


def valid_chat_reply(text: str, *, max_question_words: int = MAX_SENTENCE_WORDS) -> bool:
    """Check the complete reply after any formatting or personalization."""
    if not text or len(text) > MAX_REPLY_CHARACTERS or len(text.splitlines()) != 1:
        return False
    endings = list(SENTENCE_END.finditer(text))
    if not 1 <= len(endings) <= 2 or endings[-1].end() != len(text):
        return False

    start = 0
    for ending in endings:
        sentence = text[start:ending.end()].lstrip()
        is_question = ending.group() in QUESTION_END
        if (
            (is_question and ending.end() != len(text))
            or not short_sentence(
                sentence,
                question=is_question,
                max_words=max_question_words if is_question else MAX_SENTENCE_WORDS,
            )
        ):
            return False
        start = ending.end()
    return True


REPLY_FALLBACK = "Could you put that another way?"


def explicit_turn_language(message: str) -> str | None:
    """Resolve unambiguous short replies and Hindi grammar without guessing English prose."""
    normalized = message.casefold().strip(" \t\r\n.!?,")
    if normalized in {"yes", "no", "hi", "hello", "thanks", "thank you", "yep", "nope"}:
        return "english"
    if normalized in {"haan", "han", "haa", "nahi", "nahin", "nai", "namaste", "shukriya"}:
        return "hinglish"
    if re.search(r"[\u0900-\u097f]", message):
        return "hinglish"
    markers = set(re.findall(r"\b(?:aap|aapko|mujhe|mera|meri|mere|yaar|kyun|kyunki|kya|kaise|raha|rahi|wali|wala|hone|hoga|hain|nahi|nahin|batao|samajh|thoda|karna|karne|karein)\b", normalized))
    return "hinglish" if len(markers) >= 2 else None


def localized(state: dict, english: str, hinglish: str) -> str:
    """Match fixed application copy to the model's resolved turn language."""
    return hinglish if state.get("response_language") == "hinglish" else english


def reply_fallback(state: dict) -> str:
    return localized(state, REPLY_FALLBACK, "Kya aap thoda aur samjha sakte hain?")


def chat_reply(acknowledgement: str, essential: str, state: dict | None = None) -> str:
    """Keep the essential sentence when the model omits the acknowledgement."""
    acknowledgement = short_sentence(acknowledgement) or localized(
        state or {}, "Let's take this one step at a time.", "Chaliye, ek ek karke baat karte hain."
    )
    return f"{acknowledgement} {essential}"
