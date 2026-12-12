"""Application settings and the shared Gemini model."""

import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash").strip()
GEMINI_THINKING_LEVEL = os.getenv("GEMINI_THINKING_LEVEL", "low").strip().lower()
CAREER_GATEWAY_URL = os.getenv("CAREER_GATEWAY_URL", "").strip().rstrip("/")
CAREER_GATEWAY_API_KEY = os.getenv("CAREER_GATEWAY_API_KEY", "").strip()

if GEMINI_THINKING_LEVEL not in {"low", "medium", "high"}:
    raise ValueError("GEMINI_THINKING_LEVEL must be low, medium, or high.")

DATABASE_FILE = Path(
    os.getenv("DATABASE_FILE", str(BASE_DIR / "data" / "zuno.db"))
)

ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "ALLOWED_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"
    ).split(",")
    if origin.strip()
]


@lru_cache(maxsize=1)
def get_llm() -> ChatGoogleGenerativeAI:
    """Create one cached Gemini model instance."""
    if not GEMINI_API_KEY or GEMINI_API_KEY == "PASTE_YOUR_GEMINI_API_KEY_HERE":
        raise RuntimeError(
            "GEMINI_API_KEY is missing. Add your Google AI Studio API key to .env."
        )

    return ChatGoogleGenerativeAI(
        model=GEMINI_MODEL,
        api_key=GEMINI_API_KEY,
        thinking_level=GEMINI_THINKING_LEVEL,
    )
