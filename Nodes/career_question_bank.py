"""A reusable pool of 25 questions covering common career situations.

The model selects five question IDs from this bank for each user. The bank is
intentionally broad; the user's initial concern, history, and profile decide which
questions are relevant.
"""

CAREER_QUESTION_BANK = [
    {
        "id": 1,
        "topic": "current_stage",
        "question": "Where are you in your career?",
        "use_when": "The user's present career stage is not already clear.",
    },
    {
        "id": 2,
        "topic": "education",
        "question": "What's your field of study?",
        "use_when": "Education or qualifications matter and are not already known.",
    },
    {
        "id": 3,
        "topic": "field_of_study_or_work",
        "question": "What field do you work in?",
        "use_when": "The user's current field is relevant and unknown.",
    },
    {
        "id": 4,
        "topic": "experience",
        "question": "How much experience do you have?",
        "use_when": "Experience level affects the advice or next steps.",
    },
    {
        "id": 5,
        "topic": "current_or_last_role",
        "question": "What's your most recent role?",
        "use_when": "The user is or has been employed and the role is not clear.",
    },
    {
        "id": 6,
        "topic": "industry",
        "question": "Which industry interests you?",
        "use_when": "The user's target industry is relevant and unknown.",
    },
    {
        "id": 7,
        "topic": "career_gap",
        "question": "When did your career break start?",
        "use_when": "The user has mentioned a break and its length is unknown.",
    },
    {
        "id": 8,
        "topic": "returning_to_work",
        "question": "What would support your return?",
        "use_when": "The user is considering returning after a break.",
    },
    {
        "id": 9,
        "topic": "trigger",
        "question": "What brought this up?",
        "use_when": "The trigger or timing behind the concern is not clear.",
    },
    {
        "id": 10,
        "topic": "main_difficulty",
        "question": "What concerns you most?",
        "use_when": "The main pain point needs to be understood in the user's own words.",
    },
    {
        "id": 11,
        "topic": "workplace_issue",
        "question": "What's hardest at work?",
        "use_when": "The concern seems connected to the current workplace.",
    },
    {
        "id": 12,
        "topic": "switch_motivation",
        "question": "Why consider a career change?",
        "use_when": "The user is thinking about switching roles, companies, or fields.",
    },
    {
        "id": 13,
        "topic": "target_direction",
        "question": "Which career direction interests you?",
        "use_when": "The user's desired direction is not yet clear.",
    },
    {
        "id": 14,
        "topic": "career_goals",
        "question": "What's your long-term career goal?",
        "use_when": "The user's medium-term goals or definition of progress are unclear.",
    },
    {
        "id": 15,
        "topic": "strengths",
        "question": "Which skill feels strongest?",
        "use_when": "Strengths are relevant to choosing a path or building confidence.",
    },
    {
        "id": 16,
        "topic": "skill_gaps",
        "question": "Which skill would you build next?",
        "use_when": "A capability gap may be affecting the user's options.",
    },
    {
        "id": 17,
        "topic": "practical_experience",
        "question": "What hands-on experience do you have?",
        "use_when": "The user is a student, graduate, early-career professional, or changing fields.",
    },
    {
        "id": 18,
        "topic": "job_search_activity",
        "question": "What's your job search approach?",
        "use_when": "The user is actively looking for a job or internship.",
    },
    {
        "id": 19,
        "topic": "applications_and_interviews",
        "question": "How are your applications going?",
        "use_when": "The user has begun applying and needs help diagnosing the process.",
    },
    {
        "id": 20,
        "topic": "barriers",
        "question": "What's been your biggest obstacle?",
        "use_when": "The user is stuck or facing repeated setbacks.",
    },
    {
        "id": 21,
        "topic": "growth_and_progression",
        "question": "What opportunities helped you grow?",
        "use_when": "The concern includes career growth, stagnation, or promotion.",
    },
    {
        "id": 22,
        "topic": "workplace_environment",
        "question": "How does your team affect you?",
        "use_when": "The user's work environment may be contributing to the concern.",
    },
    {
        "id": 23,
        "topic": "timeline",
        "question": "What's the deadline for deciding?",
        "use_when": "Urgency, exams, notice periods, finances, or deadlines may matter.",
    },
    {
        "id": 24,
        "topic": "practical_constraints",
        "question": "What could limit your next step?",
        "use_when": "A practical constraint matters and is not already known.",
    },
    {
        "id": 25,
        "topic": "desired_outcome",
        "question": "What would make this chat useful?",
        "use_when": "The user's immediate expectation or desired result is not yet clear.",
    },
]

CAREER_QUESTION_BY_ID = {item["id"]: item for item in CAREER_QUESTION_BANK}

# Used only as a fallback if the model returns fewer than five valid question IDs.
CAREER_FALLBACK_ORDER = [
    10, 13, 23, 24, 25, 15, 16, 14, 9, 20, 17, 4, 6, 2, 3, 1, 5, 21, 11, 22, 12, 18, 19, 7, 8
]


def format_career_question_bank() -> str:
    """Format the full bank so Gemini can choose relevant question IDs."""
    lines = []
    for item in CAREER_QUESTION_BANK:
        lines.append(
            f"ID {item['id']} [{item['topic']}]: {item['question']} "
            f"(Use when: {item['use_when']})"
        )
    return "\n".join(lines)
