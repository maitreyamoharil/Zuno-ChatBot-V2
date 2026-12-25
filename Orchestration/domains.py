"""Consultation topics and their discovery and guidance capabilities."""

from dataclasses import dataclass
from typing import Literal

Category = Literal["career", "relationship", "health", "wealth", "finance", "growth", "other"]


@dataclass(frozen=True)
class Domain:
    label: str
    scope: str
    discovery: str
    summary: str
    guardrails: str
    fallback: tuple[str, ...] = ()
    guidance_engine: Literal["career"] | None = None


DOMAINS: dict[Category, Domain] = {
    "career": Domain(
        "Career", "Jobs, work, career changes, and studies tied to a career choice.",
        "Focus on work goals, experience, constraints, and tradeoffs.",
        "Capture the career decision, relevant experience, and constraints.",
        "Keep career options exploratory and avoid promises about hiring or outcomes.",
        guidance_engine="career",
    ),
    "relationship": Domain(
        "Relationships", "Partners, family, friendships, and other personal relationships.",
        "Explore communication, boundaries, and the change the user wants.",
        "Capture the user's perspective and what they hope will change.",
        "Avoid assigning motives, blame, or pressuring reconciliation.",
        ("What's hardest about this relationship?", "How have you discussed it?",
         "What would improve this relationship?", "What support would help?",
         "What next step feels manageable?"),
    ),
    "health": Domain(
        "Health", "Physical or mental wellbeing and navigating care.",
        "Explore the concern, its impact on daily life, and available support.",
        "Summarize the user's experiences and care questions in their own terms.",
        "Avoid diagnosis, treatment instructions, and medication changes.",
        ("How is this affecting you?", "What have you noticed lately?",
         "What support would help?"),
    ),
    "wealth": Domain(
        "Wealth", "Investing goals and building or preserving long-term assets.",
        "Explore long-term goals, time horizon, and comfort with uncertainty.",
        "Capture the long-term goal, timing, and stated concerns about risk.",
        "Avoid personalized investment picks, return forecasts, and guarantees.",
        ("What's your long-term goal?", "When might you need it?",
         "What uncertainty concerns you most?"),
    ),
    "finance": Domain(
        "Finances", "Everyday income, expenses, budgeting, debt, bills, and cash flow.",
        "Explore immediate priorities, deadlines, and cash flow constraints.",
        "Capture the immediate money decision, obligations, and stated constraints.",
        "Avoid requesting account numbers or credentials and giving regulated advice.",
        ("Which expense feels most urgent?", "What deadline matters most?",
         "What have you tried?"),
    ),
    "growth": Domain(
        "Personal growth", "Habits, confidence, personal learning, and self-development.",
        "Explore the change the user wants, barriers, and previous attempts.",
        "Capture the change the user wants and what has helped or gotten in the way.",
        "Avoid shame, diagnosis, or guarantees about personal change.",
        ("What change matters most?", "What gets in the way?", "What has helped before?"),
    ),
    "other": Domain(
        "This concern", "A meaningful personal concern outside the six named domains.",
        "Explore the user's situation, priorities, and what they want to understand.",
        "Capture the user's concern, priorities, and unresolved decision.",
        "Stay within general personal support and respect specialist boundaries.",
        ("What matters most right now?", "What feels uncertain?", "What would help you decide?"),
    ),
}

DOMAIN_OPTIONS = "\n".join(f"- {category}: {domain.scope}" for category, domain in DOMAINS.items())
