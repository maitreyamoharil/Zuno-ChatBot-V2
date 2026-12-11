"""A reusable pool of 25 questions covering common career situations.

Gemini selects 5-10 question IDs from this bank for each user. The bank itself is
intentionally broad; the user's initial concern, history, and profile decide which
questions are relevant.
"""

CAREER_QUESTION_BANK = [
    {
        "id": 1,
        "topic": "current_stage",
        "question": (
            "Which best describes where you are right now: studying, recently graduated, "
            "working, looking for work, taking a career break, returning after a break, "
            "or considering a career switch?"
        ),
        "use_when": "The user's present career stage is not already clear.",
    },
    {
        "id": 2,
        "topic": "education",
        "question": "What are you currently studying, or what is your highest relevant qualification?",
        "use_when": "Education or qualifications matter and are not already known.",
    },
    {
        "id": 3,
        "topic": "field_of_study_or_work",
        "question": "Which subject, field, or kind of work are you currently in, or hoping to enter?",
        "use_when": "The user's field or target area is unclear.",
    },
    {
        "id": 4,
        "topic": "experience",
        "question": (
            "How much relevant experience do you have, including full-time work, "
            "internships, freelance work, or substantial projects?"
        ),
        "use_when": "Experience level affects the advice or next steps.",
    },
    {
        "id": 5,
        "topic": "current_or_last_role",
        "question": (
            "What is your current or most recent role, and what do your main "
            "responsibilities involve?"
        ),
        "use_when": "The user is or has been employed and the role is not clear.",
    },
    {
        "id": 6,
        "topic": "industry",
        "question": "Which industry or type of organisation are you working in or targeting?",
        "use_when": "Industry context would help understand the situation.",
    },
    {
        "id": 7,
        "topic": "career_gap",
        "question": (
            "Have you had a career break? If so, roughly how long has it been, "
            "and what has that period looked like for you?"
        ),
        "use_when": "The user mentions a gap or the timeline suggests one.",
    },
    {
        "id": 8,
        "topic": "returning_to_work",
        "question": (
            "Are you looking to return to work after a break, and what kind of role "
            "or flexibility would make that realistic?"
        ),
        "use_when": "The user is considering returning after a break.",
    },
    {
        "id": 9,
        "topic": "trigger",
        "question": "What happened recently that made you start thinking more seriously about your career?",
        "use_when": "The trigger or timing behind the concern is not clear.",
    },
    {
        "id": 10,
        "topic": "main_difficulty",
        "question": "What feels most difficult or unsatisfying about your career situation right now?",
        "use_when": "The main pain point needs to be understood in the user's own words.",
    },
    {
        "id": 11,
        "topic": "workplace_issue",
        "question": (
            "Is there a particular issue at work, such as workload, management, "
            "recognition, relationships, or lack of growth, that is affecting you?"
        ),
        "use_when": "The concern seems connected to the current workplace.",
    },
    {
        "id": 12,
        "topic": "switch_motivation",
        "question": "What is prompting you to consider leaving your current role or field?",
        "use_when": "The user is thinking about switching roles, companies, or fields.",
    },
    {
        "id": 13,
        "topic": "target_direction",
        "question": "Do you have another role, field, or direction in mind, or are you still exploring?",
        "use_when": "The user's desired direction is not yet clear.",
    },
    {
        "id": 14,
        "topic": "career_goals",
        "question": "What would you like your career to look like over the next one to three years?",
        "use_when": "The user's medium-term goals or definition of progress are unclear.",
    },
    {
        "id": 15,
        "topic": "strengths",
        "question": "Which skills or strengths do you feel most confident using?",
        "use_when": "Strengths are relevant to choosing a path or building confidence.",
    },
    {
        "id": 16,
        "topic": "skill_gaps",
        "question": "Are there skills, qualifications, or experiences you feel you still need to build?",
        "use_when": "A capability gap may be affecting the user's options.",
    },
    {
        "id": 17,
        "topic": "practical_experience",
        "question": (
            "What practical experience have you had so far, such as projects, "
            "internships, volunteering, freelance work, or a portfolio?"
        ),
        "use_when": "The user is a student, graduate, early-career professional, or changing fields.",
    },
    {
        "id": 18,
        "topic": "job_search_activity",
        "question": "What steps have you taken to find opportunities so far, and where are you looking?",
        "use_when": "The user is actively looking for a job or internship.",
    },
    {
        "id": 19,
        "topic": "applications_and_interviews",
        "question": "How have applications or interviews been going, if you have started applying?",
        "use_when": "The user has begun applying and needs help diagnosing the process.",
    },
    {
        "id": 20,
        "topic": "barriers",
        "question": (
            "What has been the biggest obstacle so far: getting shortlisted, interviews, "
            "confidence, skills, clarity, or something else?"
        ),
        "use_when": "The user is stuck or facing repeated setbacks.",
    },
    {
        "id": 21,
        "topic": "growth_and_progression",
        "question": (
            "In your current or recent experience, what opportunities have you had "
            "for learning, growth, or progression?"
        ),
        "use_when": "The concern includes career growth, stagnation, or promotion.",
    },
    {
        "id": 22,
        "topic": "workplace_environment",
        "question": (
            "Are aspects of your workplace or team, such as management, culture, "
            "workload, or recognition, influencing how you feel about your career?"
        ),
        "use_when": "The user's work environment may be contributing to the concern.",
    },
    {
        "id": 23,
        "topic": "timeline",
        "question": "Is there a particular timeline or deadline shaping your career decision?",
        "use_when": "Urgency, exams, notice periods, finances, or deadlines may matter.",
    },
    {
        "id": 24,
        "topic": "practical_constraints_and_previous_attempts",
        "question": (
            "What have you already tried or considered, and are there practical constraints "
            "such as income needs, location, family commitments, or available time that we "
            "should take into account?"
        ),
        "use_when": "The user needs a realistic plan that accounts for constraints and prior attempts.",
    },
    {
        "id": 25,
        "topic": "desired_outcome",
        "question": "What would a genuinely helpful outcome from this conversation look like for you?",
        "use_when": "The user's immediate expectation or desired result is not yet clear.",
    },
]

CAREER_QUESTION_BY_ID = {item["id"]: item for item in CAREER_QUESTION_BANK}

# Used only as a fallback if the model returns fewer than five valid question IDs.
CAREER_FALLBACK_ORDER = [
    1, 9, 10, 14, 25, 2, 3, 4, 5, 12, 13, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 6, 7, 8, 11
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
