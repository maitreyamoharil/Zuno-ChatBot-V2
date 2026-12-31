"""Exercise registered prompts through FastAPI with isolated SQLite storage."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import get_args
from unittest.mock import patch

from fastapi.testclient import TestClient

import app
from Nodes.schemas import Category, InitialClassification
from Orchestration.core import URGENT_SAFETY_REPLY, run_task
from Orchestration.domains import DOMAINS
from Services.storage import get_consultation, load_session, save_session


def classification(category, **extra):
    return dict(category=category, acknowledgement="", small_talk_reply="",
                clarification_question="", confirmation_question="", boundary_message="", **extra)


class TaskBoundaryTests(unittest.IsolatedAsyncioTestCase):
    def test_category_schema_matches_registry(self):
        self.assertEqual(set(get_args(Category)), set(DOMAINS))
        for category in DOMAINS:
            self.assertEqual(InitialClassification.model_validate(classification(category)).category, category)

    async def test_reject_invalid_routes_before_provider_call(self):
        with patch("Services.llm.generate_structured") as provider:
            for task, state in [
                ("unknown", {}),
                ("identify_intent", {"workflow_stage": "insights"}),
                ("identify_intent", {"workflow_stage": "identify"}),
                ("generate_guidance", {"workflow_stage": "summarized", "identified_category": "relationship"}),
            ]:
                with self.subTest(task=task, state=state), self.assertRaises(ValueError):
                    await run_task(task, state)
            provider.assert_not_awaited()


class ConsultationTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        self.enterContext(patch("Services.storage.DATABASE_FILE", Path(folder) / "test.db"))
        self.provider = self.enterContext(patch("Services.llm.generate_structured"))
        self.client = self.enterContext(TestClient(app.app))
        created = self.client.post("/api/sessions", json={"user_id": "test"})
        self.assertEqual(created.status_code, 201)
        self.identity = {"user_id": "test", "session_id": created.json()["session_id"]}

    def restore(self):
        response = self.client.get(
            "/api/sessions/" + self.identity["session_id"], params={"user_id": "test"}
        )
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_invalid_output_preserves_session(self):
        before = self.restore()
        self.provider.return_value = {"category": "invalid"}
        with self.assertLogs("zuno-api", level="ERROR"):
            response = self.client.post("/api/chat", json={**self.identity, "message": "Hello"})
        self.assertEqual(response.status_code, 502)
        self.assertEqual(self.restore(), before)

    def chat(self, message):
        response = self.client.post("/api/chat", json={**self.identity, "message": message})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def exercise_domain(self, domain, concern, plan, count):
        self.provider.side_effect = [
            classification(domain),
            {"decision": "confirm", "response": "Okay."},
            {"opening_message": "", **plan},
            *[{"intent": "answer_current", "acknowledgement": "", "reply": ""}] * count,
            {"your_question": concern, "what_we_understand": ["You want clarity."]},
        ]
        proposal = self.chat(concern)
        self.assertEqual(proposal["workflow_stage"], "confirm_category")
        self.assertEqual(proposal["category"], domain)
        discovery = self.chat("Yes")
        self.assertTrue(discovery["category_locked"])
        self.assertEqual(discovery["question_progress"]["total"], count)
        self.assertEqual(self.restore()["workflow_stage"], "insights")
        for index in range(count):
            reply = self.chat(f"Answer {index}")
            self.assertEqual(reply["question_progress"]["answered"], index + 1)
        self.assertTrue(reply["open_button"])
        response = self.client.post("/api/summarize", json=self.identity)
        self.assertEqual(response.status_code, 200, response.text)
        snapshot = self.restore()
        self.assertEqual(snapshot, response.json())
        self.assertEqual(snapshot["summary"]["your_question"], concern)
        self.assertEqual(snapshot["session_closed"], domain != "career")
        self.assertTrue(snapshot["proceed_available"])
        self.assertEqual(snapshot["guidance_coming_soon"], domain != "career")
        record = get_consultation(**self.identity)
        self.assertEqual(record is None, domain == "career")
        if domain != "career":
            self.assertIsNone(snapshot["guidance"])
            self.assertEqual(record["summary"], snapshot["summary"])
            with patch("Services.career_gateway.gateway_request") as gateway:
                blocked = self.client.post("/api/career-guidance", json=self.identity)
                self.assertEqual(blocked.status_code, 410)
                gateway.assert_not_awaited()
            self.assertEqual(self.restore(), snapshot)
        calls = self.provider.await_args_list
        self.assertEqual(calls[2].args[0].__name__, "CareerPlan" if domain == "career" else "DomainPlan")
        self.assertIn(concern, calls[2].args[2])
        self.assertIn("Answer 0", calls[-1].args[2])
        self.assertIn(DOMAINS[domain].discovery, calls[2].args[1])
        self.assertIn(DOMAINS[domain].summary, calls[-1].args[1])

    def test_career(self):
        # Previously saved sessions continue to use the original question bank.
        state, _ = load_session(self.identity["session_id"])
        state.pop("career_flow_version", None)
        save_session(state)
        self.exercise_domain("career", "Can I switch jobs?", {"question_ids": [1, 2, 3, 4, 5]}, 5)

    def test_relationship(self):
        questions = ["What happened?", "How did you feel?", "What would help?"]
        self.exercise_domain("relationship", "We argue often.", {"questions": questions}, 3)

    def test_noncareer_repeated_questions_also_consume_budget(self):
        self.provider.side_effect = [classification("relationship"),
            {"decision": "confirm", "response": "Okay."},
            {"opening_message": "", "questions": ["What happened?"]},
            *[{"intent": "small_talk", "acknowledgement": "", "reply": "Take your time."}] * 5]
        self.chat("We argue often.")
        first = self.chat("Yes")
        self.assertEqual(first["discovery_questions_asked"], 1)
        self.assertEqual(first["question_progress"]["total"], 1)
        for count in range(2, 6):
            result = self.chat("Hi")
            self.assertEqual(result["discovery_questions_asked"], count)
            self.assertFalse(result["open_button"])
        capped = self.chat("Hi again")
        self.assertTrue(capped["open_button"])
        self.assertEqual(capped["discovery_questions_asked"], 5)
        self.assertNotIn("?", capped["message"])

    def test_new_domains_with_registered_fallbacks(self):
        cases = {
            "health": "I want support with my sleep.",
            "wealth": "How can I build assets over twenty years?",
            "finance": "I cannot cover my bills this month.",
            "growth": "I want to build a reading habit.",
            "other": "I need to decide where to live.",
        }
        for domain, concern in cases.items():
            with self.subTest(domain=domain):
                created = self.client.post("/api/sessions", json={"user_id": "test"})
                self.assertEqual(created.status_code, 201)
                self.identity["session_id"] = created.json()["session_id"]
                self.provider.reset_mock()
                self.exercise_domain(domain, concern, {"questions": []}, 3)

    def test_ambiguity_and_correction_between_money_domains(self):
        self.provider.side_effect = [
            classification("unclear"),
            classification("wealth"),
            {"decision": "correct", "corrected_category": "finance", "response": "Let's discuss your bills."},
            {"decision": "confirm", "response": "Okay."},
            {"opening_message": "", "questions": [], "excluded_fallback_numbers": [1]},
        ]
        ambiguous = self.chat("I need help with money.")
        self.assertEqual(ambiguous["workflow_stage"], "identify")
        self.assertEqual(ambiguous["message"].count("?"), 1)
        self.assertEqual(self.chat("I'm thinking about investing.")["category"], "wealth")
        correction = "Actually, I need help paying rent."
        proposal = self.chat(correction)
        self.assertEqual(proposal["category"], "finance")
        self.assertFalse(proposal["category_locked"])
        self.assertEqual(proposal["workflow_stage"], "confirm_category")
        discovery = self.chat("Yes")
        self.assertTrue(discovery["category_locked"])
        self.assertEqual(discovery["message"], DOMAINS["finance"].fallback[1])
        prompt = self.provider.await_args_list[0].args[1]
        self.assertIn(DOMAINS["wealth"].scope, prompt)
        self.assertIn(DOMAINS["finance"].scope, prompt)
        self.assertIn(f"User's original concern: {correction}", self.provider.await_args.args[2])

    def test_urgent_safety_preserves_progress_in_each_chat_stage(self):
        session_id = self.identity["session_id"]
        original, _ = load_session(session_id)
        pending = "What are your goals?"
        cases = [
            ("identify", {}, classification("unclear", urgent_safety=True)),
            ("confirm_category", {"identified_category": "career"},
             {"decision": "confirm", "response": "Okay.", "urgent_safety": True}),
            ("insights", {"counter_questions": [pending], "current_question": pending},
             {"intent": "answer_current", "acknowledgement": "", "reply": "", "urgent_safety": True}),
            ("insights", {"counter_questions": []},
             {"opening_message": "", "question_ids": [], "urgent_safety": True}),
            ("follow_up", {"guidance": {}}, {"reply": "Okay.", "urgent_safety": True}),
        ]
        for stage, overrides, output in cases:
            with self.subTest(stage=stage, overrides=overrides):
                state = {
                    **original, "workflow_stage": stage, "initial_query": "I want career help.",
                    "identified_category": None if stage == "identify" else "career",
                    "category_locked": stage in {"insights", "follow_up"},
                    "summary": {}, "counter_question_ids": [1], **overrides,
                }
                save_session(state)
                self.provider.reset_mock()
                self.provider.return_value = output
                response = self.chat("I'm in immediate danger.")
                self.assertEqual(response["message"], URGENT_SAFETY_REPLY)
                self.provider.assert_awaited_once()
                saved, _ = load_session(session_id)
                for field in ("workflow_stage", "category_locked", "identified_category",
                              "counter_questions", "counter_answers", "current_question", "summary"):
                    self.assertEqual(saved[field], state[field])
                self.assertEqual(saved["chat_history"][-1]["content"], URGENT_SAFETY_REPLY)
