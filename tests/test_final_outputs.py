import unittest
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient
from pydantic import ValidationError

import app as api
from Nodes.schemas import ConversationSummary, GuidanceSections
from Services import storage
from Services.career_gateway import CareerGatewayError, DirectionResult
from state import create_initial_state


SUMMARY = {
    "your_question": (
        "Could you move from retail into data analysis while keeping your current job? "
        "You want to know how to explore the switch with limited time."
    ),
    "what_we_understand": [
        "You currently work as a retail associate and want to explore a different field.",
        "You can spend around two hours each week exploring data analysis. "
        "That time needs to fit alongside your current job.",
    ],
}
GUIDANCE = {
    "overall_guidance": "Use your two hours a week to see whether data analysis interests you.",
    "career_outlook": "The engine suggests data analyst as one option worth exploring.",
    "what_you_need": "Check which spreadsheet skills entry-level analyst postings ask for.",
    "action_steps": "Compare two analyst job postings. Try one spreadsheet task they mention.",
}


def overview_with_direction(engine):
    return {
        "chart_of": {"user_id": "user"},
        "reference": "2026-12-19T00:00:00Z",
        "results": [{"sub_engine": "direction", **engine.model_dump()}],
    }


class FinalOutputTests(unittest.TestCase):
    def setUp(self):
        self.state = create_initial_state(
            "user", "test-session", "", user_details={"current_role": "Retail associate"}, career_flow_version=1
        )
        self.state.update(
            initial_query="Could I switch to data analysis?",
            identified_category="career",
            workflow_stage="ready_to_summarize",
            open_button=True,
            counter_answers=[{"question": "How much time can you spend?", "answer": "Two hours a week."}],
            chat_history=[
                {"role": "user", "content": "Could I switch to data analysis?"},
                {"role": "assistant", "content": "You already have professional SQL experience."},
            ],
        )
        self.status = "active"
        self.engine = DirectionResult.model_validate({
            "headline": "Directions to explore",
            "confidence": {"level": "medium"},
            "warnings": [],
            "answer": {
                "top_professions": [
                    {"standard_profession": "Data analyst", "industry": "Technology", "probability": 0.64}
                ],
                "top_categories": [{"industry": "Technology", "probability": 0.58}],
            },
        })
        self.client = TestClient(api.app)
        self.addCleanup(self.client.close)
        self.request = {"user_id": "user", "session_id": "test-session"}
        self.start_patch("Services.career_gateway.CAREER_GATEWAY_URL", new="http://example.com:8100")
        self.start_patch("Services.career_gateway.CAREER_GATEWAY_API_KEY", new="test-key")
        self.start_patch("app.load_session", side_effect=lambda _: (deepcopy(self.state), self.status))
        self.start_patch("app.save_session", side_effect=self.save_session)

    def start_patch(self, target, **kwargs):
        patcher = patch(target, **kwargs)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def save_session(self, state, status="active"):
        self.state = deepcopy(state)
        self.status = status

    def test_summary_then_guidance_preserve_frontend_shape(self):
        async def generate(schema, prompt, context):
            self.assertIn("Retail associate", prompt)
            self.assertIn("Two hours a week.", context)
            self.assertNotIn("professional SQL experience", context)
            if schema is ConversationSummary:
                return schema.model_validate(SUMMARY)
            self.assertIn("as exploratory estimates", prompt)
            self.assertIn('"standard_profession": "Data analyst"', context)
            return schema.model_validate(GUIDANCE)

        self.start_patch("Services.llm.generate_structured", side_effect=generate)
        engine_call = self.start_patch("Services.career_gateway.gateway_request", return_value=overview_with_direction(self.engine))

        summary_response = self.client.post("/api/summarize", json=self.request)
        self.assertEqual(summary_response.status_code, 200, summary_response.text)
        summary = summary_response.json()
        engine_call.assert_not_awaited()
        self.assertEqual(summary["summary"], SUMMARY)
        self.assertTrue(summary["proceed_available"])
        self.assertEqual(
            summary["message"],
            f"**Your Question**\n\n{SUMMARY['your_question']}\n\n"
            f"**What We Understand**\n\n- {SUMMARY['what_we_understand'][0]}\n"
            f"- {SUMMARY['what_we_understand'][1]}",
        )
        self.assertEqual(summary["chat_history"][-1]["content"], summary["message"])

        guidance_response = self.client.post("/api/career-guidance", json=self.request)
        self.assertEqual(guidance_response.status_code, 200, guidance_response.text)
        engine_call.assert_awaited_once_with(
            "POST",
            "/career/subengines/overview",
            base_url="http://example.com:8100",
            api_key="test-key",
            json={
                "user_id": "user",
                "as_of": datetime.now(timezone.utc).date().isoformat(),
                "horizon_months": 12,
                "birth_time_accuracy": "EXACT_REPORTED",
                "include_inputs": False,
            },
        )
        self.assertEqual(guidance_response.json()["guidance"], {
            "sections": GUIDANCE,
            "engine": self.engine.model_dump(),
        })

    def test_sparse_context_and_engine_warning(self):
        sparse_summary = {
            "your_question": "You want help choosing a career.",
            "what_we_understand": ["Your interests and experience are still unclear."],
        }
        sparse_guidance = {
            "overall_guidance": "Start by clarifying what you want from work.",
            "career_outlook": "The engine has too little information to suggest a direction.",
            "what_you_need": "Identify one task you enjoy doing.",
            "action_steps": "Write down two tasks you enjoyed this week. Pick one you would like to do more often.",
        }
        warning = "Too little profile data to rank roles."
        self.state.update(
            initial_query="What career should I choose?", user_details={}, counter_answers=[], chat_history=[]
        )
        engine = DirectionResult.model_validate({
            "headline": "Limited results",
            "confidence": {"level": "low"},
            "warnings": [warning],
            "answer": {"top_professions": [], "top_categories": []},
        })

        async def generate(schema, prompt, context):
            if schema is ConversationSummary:
                self.assertIn("If little is known, say what is still unclear.", prompt)
                return schema.model_validate(sparse_summary)
            self.assertIn(warning, context)
            self.assertIn('"level": "low"', context)
            self.assertIn("Reflect relevant warnings", prompt)
            return schema.model_validate(sparse_guidance)

        self.start_patch("Services.llm.generate_structured", side_effect=generate)
        self.start_patch("Services.career_gateway.gateway_request", return_value=overview_with_direction(engine))

        summary = self.client.post("/api/summarize", json=self.request)
        self.assertEqual(summary.status_code, 200, summary.text)
        self.assertEqual(summary.json()["summary"], sparse_summary)
        guidance = self.client.post("/api/career-guidance", json=self.request)
        self.assertEqual(guidance.status_code, 200, guidance.text)
        self.assertEqual(guidance.json()["guidance"], {"sections": sparse_guidance, "engine": engine.model_dump()})

    def test_guidance_can_use_a_legacy_summary(self):
        self.state.update(
            workflow_stage="summarized",
            summary={
                **SUMMARY,
                "possible_underlying_factors": ["Limited time may make it harder to try a new field."],
            },
        )
        self.start_patch("Services.llm.generate_structured", return_value=GuidanceSections(**GUIDANCE))
        self.start_patch("Services.career_gateway.gateway_request", return_value=overview_with_direction(self.engine))
        response = self.client.post("/api/career-guidance", json=self.request)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(len(response.json()["summary"]["what_we_understand"]), 2)

    def test_guidance_works_without_direction_rankings(self):
        self.state.update(workflow_stage="summarized", summary=SUMMARY)
        overview = {
            "chart_of": {"user_id": "user"},
            "reference": "2026-12-19T00:00:00Z",
            "results": [{
                "sub_engine": "timing",
                "headline": "Explore flexible options",
                "answer": {},
                "confidence": {"level": "medium"},
            }],
        }

        async def generate(schema, prompt, context):
            self.assertIn("Explore flexible options", context)
            return schema.model_validate(GUIDANCE)

        self.start_patch("Services.career_gateway.gateway_request", return_value=overview)
        self.start_patch("Services.llm.generate_structured", side_effect=generate)
        response = self.client.post("/api/career-guidance", json=self.request)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["guidance"], {"sections": GUIDANCE, "engine": None})

    def test_gateway_failures_retry_and_close_preserve_sqlite_record(self):
        directory = self.enterContext(TemporaryDirectory())
        self.start_patch("Services.storage.DATABASE_FILE", new=Path(directory) / "test.db")
        self.start_patch("app.load_session", new=storage.load_session)
        self.start_patch("app.save_session", new=storage.save_session)
        storage.init_db()
        self.state.update(workflow_stage="summarized", summary=SUMMARY, summary_saved=True, open_button=False)
        storage.save_session(self.state)

        full = overview_with_direction(self.engine)
        partial = deepcopy(full)
        partial["results"][0]["answer"] = {"available_information": "Compare requirements first."}
        partial["results"][0]["warnings"] = ["Rankings unavailable"]
        partial["errors"] = {"timing": "Internal upstream text"}
        gateway = self.start_patch("Services.career_gateway.gateway_request", side_effect=[
            CareerGatewayError(503, "The Career Engine is currently unavailable."),
            {**full, "results": []},
            {**full, "chart_of": {"user_id": "another-user"}},
            {**full, "reference": "invalid"},
            partial,
        ])

        async def generate(schema, prompt, context):
            if schema.__name__ == "FollowUpReply":
                self.assertIn(GUIDANCE["overall_guidance"], context)
                return {"reply": "Compare two analyst job postings first."}
            self.assertIn("Rankings unavailable", context)
            self.assertIn('"unavailable_sub_engines": ["timing"]', context)
            self.assertNotIn("Internal upstream text", context)
            return GUIDANCE

        provider = self.start_patch("Services.llm.generate_structured", side_effect=generate)
        session_id = self.request["session_id"]
        session_url = f"/api/sessions/{session_id}"
        identity = {"user_id": self.request["user_id"]}
        for status in (503, 502, 502, 502):
            response = self.client.post("/api/career-guidance", json=self.request)
            self.assertEqual(response.status_code, status, response.text)
            self.assertEqual(storage.load_session(session_id), (self.state, "active"))
        provider.assert_not_awaited()

        response = self.client.post("/api/career-guidance", json=self.request)
        self.assertEqual(response.status_code, 200, response.text)
        snapshot = response.json()
        self.assertEqual(snapshot["guidance"], {"sections": GUIDANCE, "engine": None})
        self.assertEqual(snapshot["workflow_stage"], "guidance_ready")
        self.assertEqual(self.client.get(session_url, params=identity).json(), snapshot)
        self.assertEqual(self.client.post("/api/career-guidance", json=self.request).json(), snapshot)
        self.assertEqual(gateway.await_count, 5)
        provider.assert_awaited_once()

        resumed = self.client.post(f"{session_url}/resume", json=identity)
        self.assertEqual(resumed.status_code, 200, resumed.text)
        self.assertEqual(resumed.json()["workflow_stage"], "follow_up")
        follow_up = self.client.post("/api/chat", json={**self.request, "message": "What should I try?"})
        self.assertEqual(follow_up.status_code, 200, follow_up.text)
        self.assertEqual(follow_up.json()["message"], "Compare two analyst job postings first.")
        self.assertEqual(gateway.await_count, 5)
        self.assertIsNone(storage.get_consultation(**self.request))

        closed = self.client.post(f"{session_url}/close", json=identity)
        self.assertEqual(closed.status_code, 200, closed.text)
        self.assertTrue(closed.json()["session_closed"])
        self.assertEqual(self.client.post(f"{session_url}/close", json=identity).json(), closed.json())
        self.assertEqual(self.client.get(session_url, params=identity).json(), closed.json())
        record = storage.get_consultation(**self.request)
        self.assertEqual(record["guidance"], snapshot["guidance"])
        self.assertEqual(record["summary"], SUMMARY)
        self.assertEqual(record["chat_history"][-1]["content"], follow_up.json()["message"])

    def test_invalid_model_output_is_rejected(self):
        cases = [
            (ConversationSummary, SUMMARY, "what_we_understand", []),
            (ConversationSummary, SUMMARY, "what_we_understand", ["One.", " "]),
            (ConversationSummary, SUMMARY, "what_we_understand", ["# Extra section"]),
            (ConversationSummary, SUMMARY, "your_question", " "),
            (ConversationSummary, SUMMARY, "your_question", "First paragraph.\n# Extra section"),
            (GuidanceSections, GUIDANCE, "action_steps", "One. Two. Three."),
            (GuidanceSections, GUIDANCE, "action_steps", "पहला। दूसरा। तीसरा।"),
            (GuidanceSections, GUIDANCE, "action_steps", "Read one posting.\nRead another."),
            (GuidanceSections, GUIDANCE, "action_steps", "w " * 37),
            (GuidanceSections, GUIDANCE, "action_steps", "w " * 21),
            (GuidanceSections, GUIDANCE, "action_steps", "a" * 241),
            (GuidanceSections, GUIDANCE, "action_steps", "- Read one posting."),
            (GuidanceSections, GUIDANCE, "action_steps", "   "),
        ]
        for schema, valid, field, invalid in cases:
            with self.subTest(schema=schema.__name__, field=field, invalid=invalid):
                with self.assertRaises(ValidationError):
                    schema.model_validate({**valid, field: invalid})

    def test_invalid_summary_keeps_session_ready_to_retry(self):
        async def generate(schema, prompt, context):
            return schema.model_validate({**SUMMARY, "what_we_understand": []})

        self.start_patch("Services.llm.generate_structured", side_effect=generate)
        with self.assertLogs("zuno-api", level="ERROR"):
            response = self.client.post("/api/summarize", json=self.request)

        self.assertEqual(response.status_code, 502)
        self.assertEqual(self.state["workflow_stage"], "ready_to_summarize")
        self.assertFalse(self.state["summary_saved"])
