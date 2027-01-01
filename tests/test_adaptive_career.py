"""Regression tests for confirmed, bounded, engine-backed Career conversations."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

import app
from Nodes.chat_reply import valid_chat_reply
from Orchestration.core import URGENT_SAFETY_REPLY
from Services.career_gateway import CareerGatewayError
from Services.storage import load_session, save_session
from state import conversation_profile


SUMMARY = {"your_question": "Will I get placed?", "what_we_understand": ["You want to prepare for placement."]}
GUIDANCE = {
    "overall_guidance": "Focus on your existing project experience.",
    "career_outlook": "The engine reports mixed prospects for now.",
    "what_you_need": "Check requirements in actual job listings.",
    "action_steps": "Practice explaining your project and preparing for interviews.",
}


def classification(category, **fields):
    return {"category": category, "acknowledgement": "", "small_talk_reply": "",
            "clarification_question": "", "confirmation_question": "", "boundary_message": "", **fields}


def overview(user_id="test"):
    # Example adapter response, not a claim about the production engine's placement schema.
    return {"chart_of": {"user_id": user_id}, "reference": "2026-12-19T00:00:00Z", "results": [
        {"sub_engine": "direction", "headline": "Explore analytical roles", "confidence": {"level": "medium"},
         "warnings": [], "answer": {"top_professions": [{"standard_profession": "Data analyst", "industry": "Technology", "probability": 0.64}], "top_categories": []}},
        {"sub_engine": "placement", "headline": "Mixed placement outlook", "confidence": {"level": "medium"},
         "warnings": ["Placement is not guaranteed."], "answer": {"outlook": "mixed"}},
    ]}


class AdaptiveCareerTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        self.enterContext(patch("Services.storage.DATABASE_FILE", Path(folder) / "test.db"))
        self.provider = self.enterContext(patch("Services.llm.generate_structured"))
        self.gateway = self.enterContext(patch("Services.career_gateway.gateway_request"))
        self.enterContext(patch("Services.career_gateway.CAREER_GATEWAY_URL", "http://example.com:8100"))
        self.client = self.enterContext(TestClient(app.app))
        created = self.client.post("/api/sessions", json={"user_id": "test", "user_name": "Malay Jain",
            "user_details": {"career_profile": {"metadata": {"additionalProp1": {
                "eduction": "AIML", "carrer_status": "3rd year of college", "age": "23",
                "projects": ["AI harvesting system"], "DOB": "01/01/2004", "email": "private@example.com",
            }}}}})
        self.assertEqual(created.status_code, 201, created.text)
        self.identity = {"user_id": "test", "session_id": created.json()["session_id"]}
        self.url = "/api/sessions/" + self.identity["session_id"]

    def chat(self, message, *outputs):
        self.provider.side_effect = list(outputs)
        response = self.client.post("/api/chat", json={**self.identity, "message": message})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def restore(self):
        response = self.client.get(self.url, params={"user_id": self.identity["user_id"]})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def start_career(self, first_reply="What worries you about placement?"):
        proposal = self.chat("I'm concerned about my career.", classification("career"))
        self.assertEqual(proposal["workflow_stage"], "confirm_category")
        self.assertFalse(proposal["category_locked"])
        self.assertIn("Malay", proposal["message"])
        self.assertIn("lock in career", proposal["message"])
        self.assertEqual(proposal["discovery_questions_asked"], 0)
        self.assertFalse(proposal["summary_available"])
        turn = self.chat("Yes", {"decision": "confirm", "response": "Okay."}, {"reply": first_reply})
        self.assertEqual(turn["workflow_stage"], "career_discovery")
        self.assertTrue(turn["category_locked"])
        self.assertEqual(turn["discovery_questions_asked"], 1)
        return turn

    def ready(self):
        self.start_career()
        return self.chat("I need guidance now.", {"reply": "Let's summarize now.", "ready_to_summarize": True})

    def summarize(self):
        self.provider.side_effect = [SUMMARY]
        response = self.client.post("/api/summarize", json=self.identity)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(response.json()["proceed_available"])
        return response.json()

    def proceed(self):
        self.provider.side_effect = [GUIDANCE]
        self.gateway.side_effect = None
        self.gateway.return_value = overview(self.identity["user_id"])
        response = self.client.post("/api/career-guidance", json=self.identity)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_confirmation_and_five_question_limit_then_mandatory_engine(self):
        self.chat("Hi", classification("small_talk", small_talk_reply="Hello!"))
        self.start_career()
        self.assertEqual(self.client.post("/api/summarize", json=self.identity).status_code, 409)
        self.assertEqual(self.client.post("/api/career-guidance", json=self.identity).status_code, 409)
        for count, (answer, question) in enumerate([
            ("I feel less skilled.", "Which skills worry you most?"),
            ("Coding interviews.", "How are you preparing?"),
            ("Practicing problems.", "What roles interest you?"),
            ("AI engineering.", "When does placement season begin?"),
        ], 2):
            reply = self.chat(answer, {"reply": question})
            self.assertEqual(reply["discovery_questions_asked"], count)
            self.assertFalse(reply["summary_available"])
            self.assertTrue(valid_chat_reply(reply["message"]))
        # The model attempts a sixth question, but only the summary prompt is shown.
        result = self.chat("Next month.", {"reply": "What companies interest you?"})
        self.assertEqual(result["discovery_questions_asked"], 5)
        self.assertEqual(result["workflow_stage"], "ready_to_summarize")
        self.assertTrue(result["summary_available"])
        self.assertIn("Summarize Now", result["message"])
        self.assertNotIn("?", result["message"])
        self.gateway.assert_not_awaited()
        summarized = self.summarize()
        self.assertEqual(summarized["workflow_stage"], "summarized")
        self.gateway.assert_not_awaited()
        guidance = self.proceed()
        self.gateway.assert_awaited_once()
        self.assertEqual(self.gateway.await_args.args, ("POST", "/career/subengines/overview"))
        self.assertEqual(self.gateway.await_args.kwargs["json"]["user_id"], "test")
        self.assertEqual(guidance["workflow_stage"], "guidance_ready")
        self.assertEqual(guidance["guidance"]["sections"], GUIDANCE)
        self.assertEqual(guidance["guidance"]["engine"]["answer"]["top_professions"][0]["probability"], 0.64)
        self.assertEqual(guidance["guidance"]["engine_overview"]["results"][1]["headline"], "Mixed placement outlook")
        self.assertNotIn("challenge", guidance)
        self.assertFalse(guidance["session_closed"])
        self.assertEqual(self.client.post("/api/career-guidance", json=self.identity).json(), guidance)
        self.gateway.assert_awaited_once()

    def test_category_not_locked_on_ambiguous_confirmation(self):
        self.chat("I'm worried about work.", classification("career"))
        result = self.chat("Maybe", {"decision": "unclear", "response": "What would you prefer?"})
        self.assertEqual(result["workflow_stage"], "confirm_category")
        self.assertFalse(result["category_locked"])
        self.assertEqual(result["discovery_questions_asked"], 0)
        self.assertEqual(self.provider.await_args.args[0].__name__, "CategoryConfirmation")

    def test_short_random_and_discovery_replies(self):
        small = self.chat("Hello", classification("small_talk", small_talk_reply="This is a very long acknowledgement that should never be shown in the chat bubble."))
        self.assertTrue(valid_chat_reply(small["message"]))
        self.assertEqual(small["workflow_stage"], "identify")
        self.start_career()
        discovery = self.chat("I'm worried.", {"reply": "This is a very long response that should not appear in the conversation because it fails the short sentence validation. What are your career goals?"})
        self.assertTrue(valid_chat_reply(discovery["message"]))
        self.assertEqual(discovery["message"], "What are your career goals?")

    def test_transcript_generic_clarification_is_repaired_after_confirmation(self):
        greeting = self.chat("hi", classification("small_talk", response_language="english", small_talk_reply="I am here to talk things through."))
        self.assertEqual(greeting["message"], "Hey! What's on your mind?")
        self.chat("Yaar samajh nahi aa raha life mein kya chal raha hai.", classification("unclear", response_language="hinglish", acknowledgement="Kabhi kabhi sab confusing ho jata hai.", clarification_question="Kya aap thoda aur bata sakte hain?"))
        self.chat("Kaafi time se actually. Sab dost settle ho rahe hain aur mera kuch nahi ho raha.", classification("career", response_language="hinglish"))
        first = self.chat("yes", {"decision": "confirm", "response": "Okay.", "response_language": "english"},
                          {"reply": "Kya aap thoda aur samjha sakte hain?", "response_language": "hinglish"},
                          {"reply": "What worries you most about your career?", "response_language": "english"})
        self.assertEqual(first["message"], "What worries you most about your career?")
        self.assertEqual(first["response_language"], "english")
        self.assertEqual(first["discovery_questions_asked"], 1)
        self.assertIn("previous discovery reply", self.provider.await_args.args[1])
        self.assertTrue(self.provider.await_args.args[1].startswith("LANGUAGE RULES"))

        turn = self.chat("meri engineering complete hone wali he lekin job ka scene lag rahi he",
                         {"reply": "Engineering khatam hone ke baad job ko lekar uncertainty kaafi mushkil lag sakti hai. Aapne job applications shuru ki hain?", "response_language": "hinglish"})
        self.assertEqual(turn["message"], "Aapne job applications shuru ki hain?")
        self.assertEqual(turn["response_language"], "hinglish")
        self.assertEqual(turn["discovery_questions_asked"], 2)
        self.assertEqual(self.restore()["chat_history"][-1]["content"], turn["message"])

    def test_repeated_generic_model_reply_uses_specific_recovery(self):
        self.start_career()
        bad = {"reply": "Kya aap thoda aur samjha sakte hain?", "response_language": "hinglish"}
        turn = self.chat("Meri engineering khatam hone wali hai, job chahiye.", bad, bad)
        self.assertEqual(turn["message"], "Aapne job applications shuru ki hain?")
        self.assertTrue(valid_chat_reply(turn["message"]))
        self.assertEqual(turn["discovery_questions_asked"], 2)

    def test_language_rules_first_and_switch_language_per_turn(self):
        hindi = self.chat("मुझे करियर की चिंता है", classification("career", response_language="hinglish"))
        self.assertEqual(hindi["response_language"], "hinglish")
        self.assertIn("career ki chinta", hindi["message"])
        self.assertIn("Kya career par focus karein?", hindi["message"])
        first = self.chat("Haan", {"decision": "confirm", "response": "Theek hai.", "response_language": "hinglish"},
                          {"reply": "Placement mein kis baat ki chinta hai?", "response_language": "hinglish"})
        self.assertEqual(first["response_language"], "hinglish")
        self.assertIn("Placement mein", first["message"])
        english = self.chat("I am worried about interviews.", {"reply": "Which interview skills concern you?", "response_language": "english"})
        self.assertEqual(english["response_language"], "english")
        self.assertEqual(english["message"], "Which interview skills concern you?")
        ready = self.chat("Bas ab summary batao", {"reply": "Chaliye summary banate hain.", "ready_to_summarize": True, "response_language": "hinglish"})
        self.assertEqual(ready["response_language"], "hinglish")
        self.assertIn("Summarize Now select kijiye", ready["message"])
        self.provider.side_effect = [{"your_question": "Aapko placement ki chinta hai.", "what_we_understand": ["Aapko interviews ki chinta hai."]}]
        summary = self.client.post("/api/summarize", json=self.identity)
        self.assertEqual(summary.status_code, 200, summary.text)
        self.assertIn("**Aapka Sawaal**", summary.json()["message"])
        self.assertEqual(self.restore()["response_language"], "hinglish")
        for call in self.provider.await_args_list:
            self.assertTrue(call.args[1].startswith("LANGUAGE RULES"))
        self.assertIn("Previous resolved reply language: hinglish", self.provider.await_args.args[1])

    def test_hinglish_hardcoded_small_talk_and_safety(self):
        small = self.chat("Kaise ho?", classification("small_talk", small_talk_reply="Main theek hoon!", response_language="hinglish"))
        self.assertIn("Aaj aap kis baare", small["message"])
        self.chat("I am worried about my career.", classification("career", response_language="english"))
        self.chat("Yes", {"decision": "confirm", "response": "Okay.", "response_language": "english"},
                  {"reply": "What worries you about placement?", "response_language": "english"})
        safety = self.chat("Mujhe abhi khatra hai.", {"reply": "Madad lijiye.", "urgent_safety": True, "response_language": "hinglish"})
        self.assertIn("abhi local emergency services", safety["message"])
        self.assertEqual(safety["response_language"], "hinglish")
        self.assertFalse(safety["summary_available"])

    def test_ready_only_after_confirmation_and_when_context_sufficient(self):
        proposal = self.chat("I have shared all the details. Please summarize my career concerns.", classification("career"))
        self.assertFalse(proposal["summary_available"])
        ready = self.chat("Yes", {"decision": "confirm", "response": "Okay."}, {"reply": "Let's summarize.", "ready_to_summarize": True})
        self.assertTrue(ready["category_locked"])
        self.assertTrue(ready["summary_available"])
        self.assertEqual(ready["discovery_questions_asked"], 0)

    def test_follow_up_returns_to_same_results_no_engine_rerun(self):
        self.ready()
        self.summarize()
        guidance = self.proceed()["guidance"]
        resumed = self.client.post(self.url + "/resume", json={"user_id": "test"})
        self.assertEqual(resumed.status_code, 200, resumed.text)
        self.assertEqual(resumed.json()["workflow_stage"], "follow_up")
        reply = self.chat("Will I definitely get placed?", {"reply": "Placement is not guaranteed. Your preparation matters too."})
        self.assertEqual(reply["workflow_stage"], "follow_up")
        self.assertFalse(reply["summary_available"])
        self.assertIn("Mixed placement outlook", self.provider.await_args.args[2])
        restored = self.restore()
        self.assertEqual(restored["guidance"], guidance)
        self.assertEqual(self.client.post(self.url + "/resume", json={"user_id": "test"}).json(), restored)
        self.assertEqual(self.client.post("/api/career-guidance", json=self.identity).json(), restored)
        self.gateway.assert_awaited_once()
        # The future step and challenge are outside this workflow.
        self.assertEqual(self.client.post(self.url + "/close", json={"user_id": "test"}).status_code, 409)
        self.assertEqual(self.client.post(self.url + "/challenge", json={"user_id": "test"}).status_code, 404)
        self.assertEqual(self.restore(), restored)

    def test_mandatory_engine_failure_preserves_summary_and_retry(self):
        self.ready()
        self.summarize()
        before = self.restore()
        self.assertEqual(self.client.post("/api/career-guidance", json={**self.identity, "use_career_engine": False}).status_code, 422)
        self.gateway.assert_not_awaited()
        self.gateway.side_effect = CareerGatewayError(502, "Engine unavailable")
        failed = self.client.post("/api/career-guidance", json=self.identity)
        self.assertEqual(failed.status_code, 502)
        self.assertEqual(self.restore(), before)
        result = self.proceed()
        self.assertEqual(result["workflow_stage"], "guidance_ready")
        self.assertEqual(self.gateway.await_count, 2)

    def test_existing_looping_session_restores_ready_for_summary(self):
        self.start_career()
        state, _ = load_session(self.identity["session_id"])
        state.pop("discovery_questions_asked")
        state["chat_history"].extend([{"role": "assistant", "content": "Another question?"}] * 7)
        save_session(state)
        result = self.restore()
        self.assertEqual(result["discovery_questions_asked"], 5)
        self.assertEqual(result["workflow_stage"], "ready_to_summarize")
        self.assertTrue(result["summary_available"])

    def test_obsolete_optional_guidance_restores_to_single_proceed(self):
        self.ready()
        self.summarize()
        state, _ = load_session(self.identity["session_id"])
        state.update(workflow_stage="challenge_ready", guidance={"sections": GUIDANCE, "engine_used": False}, challenge={"title": "Old draft"})
        save_session(state)
        restored = self.restore()
        self.assertEqual(restored["workflow_stage"], "summarized")
        self.assertTrue(restored["proceed_available"])
        self.assertIsNone(restored["guidance"])
        self.assertNotIn("challenge", restored)
        self.proceed()
        self.gateway.assert_awaited_once()

    def test_user_can_correct_category(self):
        self.start_career()
        corrected = self.chat("Actually my concern is family.", {"reply": "What is happening at home?", "reconsider_focus": True})
        self.assertEqual(corrected["workflow_stage"], "identify")
        self.assertFalse(corrected["category_locked"])
        self.assertEqual(corrected["discovery_questions_asked"], 0)
        proposal = self.chat("I want better family communication.", classification("relationship"))
        self.assertEqual(proposal["workflow_stage"], "confirm_category")
        self.assertFalse(proposal["category_locked"])

    def test_safety_interrupt_does_not_progress_discovery(self):
        self.start_career()
        previous = self.restore()
        result = self.chat("I'm in immediate danger.", {"reply": "Please get help now.", "urgent_safety": True})
        self.assertEqual(result["message"], URGENT_SAFETY_REPLY)
        self.assertEqual(result["workflow_stage"], previous["workflow_stage"])
        self.assertEqual(result["discovery_questions_asked"], 1)
        self.assertFalse(result["summary_available"])

    def test_nested_api_metadata_reaches_every_phase(self):
        self.gateway.return_value = {"user_id": "profile-test", "name": "Malay Jain", "email": "private@example.com", "metadata": {"additionalProp1": {
            "eduction": "AIML", "age": "23", "DOB": "01/01/2004", "carrer_status": "3rd year of college", "projects": ["AI harvesting system"], "placement_month": "June"
        }}}
        with patch("Services.career_gateway.USER_LOOKUP_URL", "http://example.com"):
            created = self.client.post("/api/sessions", json={"user_id": "profile-test", "lookup_user_details": True})
        self.assertEqual(created.status_code, 201, created.text)
        self.identity = {"user_id": "profile-test", "session_id": created.json()["session_id"]}
        self.url = "/api/sessions/" + self.identity["session_id"]
        self.ready()
        self.summarize()
        self.proceed()
        self.client.post(self.url + "/resume", json={"user_id": "profile-test"})
        self.chat("What can I improve?", {"reply": "Practice describing your project."})
        for call in self.provider.await_args_list:
            prompt, context = call.args[1:]
            self.assertIn('"education": "AIML"', prompt)
            self.assertIn('"career_stage": "3rd year of college"', prompt)
            self.assertIn('"age": 23', prompt)
            self.assertIn("AI harvesting system", prompt)
            self.assertIn("placement_month", prompt)
            self.assertNotIn("01/01/2004", prompt + context)
            self.assertNotIn("private@example.com", prompt + context)
        self.assertEqual(self.gateway.await_count, 2)

    def test_explicit_profile_facts_override_nested_lookup_aliases(self):
        profile = conversation_profile({"career_profile": {"education": "Computer Science", "metadata": {"additionalProp1": {"eduction": "AIML", "carrer_status": "student"}}}, "metadata": {"career_status": "graduate"}})
        self.assertEqual(profile["education"], "Computer Science")
        self.assertEqual(profile["career_stage"], "graduate")
