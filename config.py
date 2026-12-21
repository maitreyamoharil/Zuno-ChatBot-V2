"""Application settings loaded from the backend environment."""

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "gemini").strip().lower() or "gemini"
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "").strip().rstrip("/")
LLM_MODEL = os.getenv("LLM_MODEL", "").strip()
LLM_API_KEY = os.getenv("LLM_API_KEY", "").strip()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash").strip()
GEMINI_THINKING_LEVEL = os.getenv("GEMINI_THINKING_LEVEL", "low").strip().lower()
USER_LOOKUP_URL = os.getenv("USER_LOOKUP_URL", "").strip().rstrip("/")
CAREER_GATEWAY_URL = os.getenv("CAREER_GATEWAY_URL", "").strip().rstrip("/")
CAREER_GATEWAY_API_KEY = os.getenv("CAREER_GATEWAY_API_KEY", "").strip()

if LLM_PROVIDER not in {"gemini", "runpod"}:
    raise ValueError("LLM_PROVIDER must be gemini or runpod.")

if LLM_PROVIDER == "gemini" and GEMINI_THINKING_LEVEL not in {"low", "medium", "high"}:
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
