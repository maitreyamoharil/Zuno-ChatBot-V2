import re
import unittest
from unittest.mock import AsyncMock, patch

from app import ChatRequest, SessionCreateRequest, add_name_to_first_personal_reply, chat, create_session
from graph import chat_graph
from Nodes.career_question_bank import CAREER_QUESTION_BANK, CAREER_QUESTION_BY_ID
from Nodes.chat_reply import MAX_FOLLOW_UP_WORDS, REPLY_FALLBACK, short_sentence, valid_chat_reply
from Services.career_guidance import answer_follow_up
from state import create_initial_state


LONG_STATEMENT = " ".join(["This"] * 25) + "."
LONG_QUESTION = " ".join(["Why"] * 25) + "?"
MULTIPLE_QUESTIONS = "How are you? Where do you work?"
LEGACY_CAREER_QUESTION = (
    "Which best describes where you are right now: studying, recently graduated, "
    "working, looking for work, taking a career break, returning after a break, "
    "or considering a career switch?"
)


class ConversationReplyTests(unittest.IsolatedAsyncioTestCase):
    def make_state(self, **updates):
        return {**create_initial_state("user", "session", "today", career_flow_version=1), **updates}

    async def turn(self, state, *model_outputs):
        responses = iter(model_outputs)

        async def respond(schema, _prompt, _context):
            return schema.model_validate(next(responses))

        adapter = AsyncMock(side_effect=respond)
        with patch("Services.llm.generate_structured", adapter):
            result = await chat_graph.ainvoke(state)
        self.assertEqual(adapter.await_count, len(model_outputs))
        self.assert_short_reply(result["response"])
        return result

    def assert_short_reply(self, reply):
        sentences = re.findall(r"[^.!?。！？؟…।॥]+[.!?。！？؟…।॥]", reply)
        self.assertTrue(sentences, reply)
        self.assertEqual("".join(sentences), reply)
        self.assertLessEqual(len(reply), 132, reply)
        self.assertNotIn("\n", reply)
        self.assertLessEqual(sum(reply.count(mark) for mark in "?？؟"), 1, reply)
        for sentence in sentences:
            self.assertLessEqual(len(sentence.strip()), 65, reply)
            self.assertLessEqual(len(sentence.split()), 8, reply)
        self.assertLessEqual(len(sentences), 2, reply)

    def classification(self, category, **fields):
        return {
            "category": category,
            "acknowledgement": "",
            "small_talk_reply": "",
            "clarification_question": "",
            "confirmation_question": "",
            "boundary_message": "",
            **fields,
        }

    def confirmation_state(self, **fields):
        return self.make_state(
            workflow_stage="confirm_category", identified_category="career", **fields
        )

    def insight_state(self):
        ids = [10, 13, 23, 24, 25]
        return self.make_state(
            workflow_stage="insights",
            identified_category="career",
            category_locked=True,
            counter_question_ids=ids,
            counter_questions=[CAREER_QUESTION_BY_ID[qid]["question"] for qid in ids],
            current_question=CAREER_QUESTION_BY_ID[ids[0]]["question"],
        )

    def intent(self, intent, **fields):
        return {"intent": intent, "acknowledgement": "", "reply": "", **fields}

    async def test_initial_confirmation_drops_overlong_fields(self):
        result = await self.turn(
            self.make_state(latest_user_message="I feel stuck at work."),
            self.classification(
                "career", acknowledgement=LONG_STATEMENT,
                confirmation_question="Career could be a good focus. Is that right?",
            ),
        )
        self.assertTrue(result["response"].endswith("Shall we make career our focus for today?"))
        self.assertEqual(result["workflow_stage"], "confirm_category")
        self.assertFalse(result["category_locked"])

    async def test_initial_fallbacks_ask_one_question(self):
        for category in ("small_talk", "out_of_scope", "unclear"):
            with self.subTest(category=category):
                result = await self.turn(
                    self.make_state(),
                    self.classification(
                        category,
                        small_talk_reply=MULTIPLE_QUESTIONS,
                        boundary_message=LONG_STATEMENT,
                        acknowledgement=LONG_STATEMENT,
                        clarification_question=MULTIPLE_QUESTIONS,
                    ),
                )
                self.assertEqual(result["workflow_stage"], "identify")
                self.assertEqual(result["response"].count("?"), 1)

    async def test_confirmation_correction_small_talk_and_ambiguity(self):
        state = self.confirmation_state()
        corrected = await self.turn(
            state,
            {"decision": "correct", "corrected_category": "relationship", "response": LONG_STATEMENT},
        )
        self.assertEqual(corrected["identified_category"], "relationship")
        self.assertFalse(corrected["category_locked"])
        self.assertTrue(corrected["response"].endswith("Shall we make relationships our focus for today?"))

        for decision in ("small_talk", "out_of_scope", "unclear"):
            with self.subTest(decision=decision):
                result = await self.turn(state, {"decision": decision, "response": MULTIPLE_QUESTIONS})
                self.assertEqual(result["workflow_stage"], "confirm_category")
                self.assertFalse(result["category_locked"])
                self.assertEqual(result["response"].count("?"), 1)

    async def test_confirmed_student_plan_uses_profile_and_repairs_invalid_ids(self):
        result = await self.turn(
            self.confirmation_state(
                user_details={"education": "Final-year student", "field_of_study": "Computing"},
                latest_user_message="Yes, career.",
            ),
            {"decision": "confirm", "response": LONG_STATEMENT},
            {
                "opening_message": MULTIPLE_QUESTIONS,
                "question_ids": [1, 2, 5, 99, 99],
                "excluded_question_ids": [13],
            },
        )
        self.assertEqual(result["workflow_stage"], "insights")
        self.assertTrue(result["category_locked"])
        self.assertEqual(len(set(result["counter_question_ids"])), 5)
        self.assertTrue({1, 2, 5, 13}.isdisjoint(result["counter_question_ids"]))
        self.assertTrue(result["response"].endswith(CAREER_QUESTION_BY_ID[17]["question"]))

    async def test_career_opening_states_metadata_and_replaces_answered_questions(self):
        result = await self.turn(
            self.confirmation_state(
                user_details={"career_profile": {"metadata": {"education": "final year AIML"}}},
                initial_query="I'm concerned about my career.",
                latest_user_message="Yes, career.",
            ),
            {"decision": "confirm", "response": "Let's discuss your career."},
            {"opening_message": "Are you studying AIML?", "question_ids": [1, 2, 10, 17, 23]},
        )
        self.assertEqual(result["response"], "You're in your final year of AIML. What concerns you most?")
        self.assertEqual(len(set(result["counter_question_ids"])), 5)
        self.assertTrue({1, 2}.isdisjoint(result["counter_question_ids"]))
        self.assertEqual(result["counter_answers"], [])
        self.assert_short_reply(result["response"])

        for answered in range(1, 6):
            result = await self.turn(result, self.intent("answer_current"))
            self.assertEqual(len(result["counter_answers"]), answered)
            self.assertEqual(result["open_button"], answered == 5)

    async def test_career_plan_uses_new_questions_when_remaining_bank_is_too_small(self):
        result = await self.turn(
            self.confirmation_state(latest_user_message="Yes, career."),
            {"decision": "confirm", "response": "Let's discuss your career."},
            {
                "opening_message": "",
                "question_ids": [1, 10],
                "excluded_question_ids": [qid for qid in CAREER_QUESTION_BY_ID if qid != 10],
            },
            {"questions": [
                CAREER_QUESTION_BY_ID[1]["question"],
                "Who could mentor you?",
                "Which projects excite you?",
                "What feedback would help most?",
                "What would make experimenting easier?",
            ]},
        )
        self.assertEqual(len(set(result["counter_question_ids"])), 5)
        self.assertEqual(result["counter_question_ids"][0], 10)
        self.assertNotIn(CAREER_QUESTION_BY_ID[1]["question"], result["counter_questions"])
        result = await self.turn(result, self.intent("answer_current"))
        self.assertEqual(result["response"], "Who could mentor you?")

    async def test_employed_plan_skips_known_role_and_previous_answer(self):
        result = await self.turn(
            self.confirmation_state(
                user_details={"job_title": "Designer"},
                chat_history=[{"role": "user", "content": "I've run out of chances to grow."}],
            ),
            {"decision": "confirm", "response": "Let's focus on your career."},
            {
                "opening_message": "Having room to grow matters to you.",
                "question_ids": [5, 10, 21],
                "excluded_question_ids": [10, 21],
            },
        )
        self.assertEqual(len(set(result["counter_question_ids"])), 5)
        self.assertTrue({1, 5, 10, 21}.isdisjoint(result["counter_question_ids"]))
        self.assertIn("Having room to grow matters to you.", result["response"])

    async def test_long_career_opening_and_saved_question_from_report(self):
        result = await self.turn(
            self.confirmation_state(latest_user_message="Yes, career."),
            {"decision": "confirm", "response": "Let's focus on your career."},
            {
                "opening_message": (
                    "It is completely natural to pause and take stock of where you are headed. "
                    "To help us explore what fits you best, I'd like to understand a little "
                    "more about your current situation."
                ),
                "question_ids": [1, 13, 15, 16, 23],
            },
        )
        self.assertTrue(result["response"].endswith(CAREER_QUESTION_BY_ID[1]["question"]))

        for saved_question in (LEGACY_CAREER_QUESTION, "Where are you in your career right now?"):
            with self.subTest(saved_question=saved_question):
                result["counter_questions"][0] = saved_question
                result["current_question"] = saved_question
                resumed = await self.turn(result, self.intent("unclear"))
                self.assertEqual(resumed["response"], CAREER_QUESTION_BY_ID[1]["question"])

    async def test_reply_retains_both_valid_sentences(self):
        result = await self.turn(
            self.make_state(latest_user_message="I feel stuck at work."),
            self.classification(
                "career",
                acknowledgement="It's hard to feel stuck at work.",
                confirmation_question="Shall we make your career our focus?",
            ),
        )
        self.assertEqual(
            result["response"], "It's hard to feel stuck at work. Shall we make your career our focus?"
        )

    async def test_small_talk_and_unclear_reask_only_the_pending_question(self):
        state = self.insight_state()
        for intent in ("small_talk", "unclear", "new_personal_topic", "out_of_scope"):
            with self.subTest(intent=intent):
                result = await self.turn(state, self.intent(intent, reply=MULTIPLE_QUESTIONS))
                self.assertTrue(result["response"].endswith(state["current_question"]))
                self.assertEqual(result["counter_answers"], [])
                self.assertEqual(result["current_question"], state["current_question"])

    async def test_volunteered_answer_skips_later_question(self):
        state = self.insight_state()
        state["latest_user_message"] = "I feel bored at work, and I want to move by June."
        result = await self.turn(
            state,
            self.intent("answer_current", acknowledgement=LONG_STATEMENT, also_answered=[3, 3, 99]),
        )
        self.assertEqual(result["counter_question_ids"], [10, 23, 13, 24, 25])
        self.assertEqual(len(result["counter_answers"]), 2)
        self.assertEqual(result["counter_answers"][1]["question"], state["counter_questions"][2])
        self.assertEqual(result["response"], state["counter_questions"][1])

    async def test_last_answer_opens_summary_without_extra_sentence(self):
        state = self.insight_state()
        state["counter_answers"] = [
            {"question": question, "answer": "Example answer"}
            for question in state["counter_questions"][:-1]
        ]
        state["current_question"] = state["counter_questions"][-1]
        result = await self.turn(
            state, self.intent("answer_current", acknowledgement="That helps. Thanks for sharing.")
        )
        self.assertTrue(result["open_button"])
        self.assertEqual(result["workflow_stage"], "ready_to_summarize")
        self.assertIn("Summarize Now", result["response"])
        self.assertNotIn("?", result["response"])

    async def test_relationship_plan_and_legacy_questions_use_safe_fallbacks(self):
        result = await self.turn(
            self.make_state(
                identified_category="relationship", category_locked=True, workflow_stage="insights"
            ),
            {"opening_message": LONG_STATEMENT, "questions": [
                LONG_QUESTION, MULTIPLE_QUESTIONS, "What would you like them to understand?",
            ]},
        )
        self.assertEqual(len(result["counter_questions"]), 3)
        self.assertEqual(result["response"], "What's hardest about this relationship?")

        result["current_question"] = MULTIPLE_QUESTIONS
        result["counter_questions"][0] = MULTIPLE_QUESTIONS
        repaired = await self.turn(result, self.intent("unclear"))
        self.assertEqual(repaired["current_question"], "What's hardest about this relationship?")

    def test_every_bank_question_fits_budget(self):
        self.assertEqual(len(CAREER_QUESTION_BANK), 25)
        for item in CAREER_QUESTION_BANK:
            with self.subTest(question_id=item["id"]):
                self.assertTrue(short_sentence(
                    item["question"], question=True, max_words=MAX_FOLLOW_UP_WORDS
                ))
                self.assertTrue(item["question"].endswith("?"))

    async def test_greeting_and_late_name_fit_budget(self):
        for name in ("Aarav Sharma", "A." + ("a" * 112)):
            with self.subTest(name=name), patch("app.save_session"):
                result = await create_session(SessionCreateRequest(user_id="user", user_name=name))
                self.assert_short_reply(result["message"])
                self.assertEqual(result["message"].count("?"), 1)

        reply = "We can look at your career together. Shall we make your career our focus?"
        state = self.make_state(user_name="Aarav")
        personalized = add_name_to_first_personal_reply(state, reply)
        self.assertIn("Aarav", personalized)
        self.assert_short_reply(personalized)
        question = "Where are you in your career?"
        self.assertEqual(
            add_name_to_first_personal_reply(state, question, max_question_words=MAX_FOLLOW_UP_WORDS),
            question,
        )
        state["user_name"] = "a" * 112
        self.assertEqual(add_name_to_first_personal_reply(state, reply), reply)

    async def test_lookup_metadata_answers_profile_question_and_shapes_career_plan(self):
        with (
            patch("Services.career_gateway.USER_LOOKUP_URL", "http://example.com"),
            patch("Services.career_gateway.gateway_request", new=AsyncMock(return_value={
                "user_id": "user", "name": "Malay", "email": "private@example.com",
                "metadata": {"education": "final year AIML", "interests": ["robotics"]},
                "created_at": "2026-12-21T17:16:04Z",
            })),
            patch("app.save_session") as save,
        ):
            created = await create_session(SessionCreateRequest(user_id="user", lookup_user_details=True))
        self.assertIn("Malay", created["message"])
        self.assert_short_reply(created["message"])
        saved_state = save.call_args.args[0]
        self.assertNotIn("email", saved_state["user_details"]["career_profile"])
        self.assertEqual(saved_state["user_details"]["career_profile"]["metadata"], {
            "education": "final year AIML", "interests": ["robotics"],
        })

        message = "Yes please, what do you know about me?"
        state = {
            **saved_state, "career_flow_version": 1, "workflow_stage": "confirm_category", "identified_category": "career",
        }

        async def respond(schema, prompt, context):
            self.assertIn('"education": "final year AIML"', prompt)
            self.assertIn('"interests": ["robotics"]', prompt)
            self.assertNotIn("private@example.com", prompt + context)
            self.assertNotIn("2026-12-21T17:16:04Z", prompt + context)
            self.assertIn(message, context)
            if schema.__name__ == "CategoryConfirmation":
                return schema(decision="confirm", response="Let's discuss your career.")
            return schema(
                opening_message="Your profile says you're in final-year AIML.",
                question_ids=[1, 5, 17, 23, 15],
            )

        with (
            patch("Services.llm.generate_structured", new=AsyncMock(side_effect=respond)),
            patch("app.get_session_or_error", return_value=(state, "active")),
            patch("app.save_session") as save,
        ):
            reply = await chat(ChatRequest(user_id="user", session_id="session", message=message))
        self.assertEqual(reply["message"], (
            "Your profile says you're in final-year AIML. " + CAREER_QUESTION_BY_ID[17]["question"]
        ))
        self.assertTrue({1, 5}.isdisjoint(save.call_args.args[0]["counter_question_ids"]))
        self.assert_short_reply(reply["message"])

    async def test_profile_question_preserves_pending_career_question(self):
        state = self.insight_state()
        result = await self.turn(
            state,
            self.intent("profile_question", reply="Your profile says you're in final-year AIML."),
        )
        self.assertEqual(result["response"], "Your profile says you're in final-year AIML.")
        self.assertEqual(result["current_question"], state["current_question"])
        self.assertEqual(result["counter_answers"], [])

    def test_chat_reply_uses_a_maximum_word_count(self):
        self.assertTrue(valid_chat_reply("Start with two job listings."))
        self.assertTrue(valid_chat_reply(
            "Start with two job listings. What skills do both postings ask for?"
        ))
        self.assertFalse(valid_chat_reply("Start with two very recent listings for analyst roles."))
        self.assertFalse(valid_chat_reply("Pick a role. Find a listing. Compare skills."))

    async def test_follow_up_retries_long_output_and_uses_bounded_fallback(self):
        state = self.make_state(
            workflow_stage="follow_up", identified_category="career",
            guidance={}, latest_user_message="What should I do first?",
        )
        short_answer = "Start by comparing two relevant job listings. Note which skills appear in both listings."
        for retry, expected in (
            (short_answer, short_answer),
            ("What would you like to do first?", REPLY_FALLBACK),
            (LONG_STATEMENT, REPLY_FALLBACK),
        ):
            with self.subTest(retry=retry):
                replies = iter([LONG_STATEMENT, retry])

                async def respond(schema, _prompt, _context):
                    return schema(reply=next(replies))

                with patch("Services.llm.generate_structured", AsyncMock(side_effect=respond)) as adapter:
                    reply = await answer_follow_up(state)
                self.assertEqual(adapter.await_count, 2)
                self.assert_short_reply(reply)
                self.assertEqual(reply, expected)

    async def test_chat_api_caps_the_message_before_saving_it(self):
        state = self.make_state(workflow_stage="follow_up")
        request = ChatRequest(session_id="session", user_id="user", message="Tell me more.")
        with (
            patch("app.get_session_or_error", return_value=(state, "active")),
            patch("app.answer_follow_up", new=AsyncMock(return_value=LONG_STATEMENT)),
            patch("app.save_session") as save,
        ):
            result = await chat(request)
        self.assert_short_reply(result["message"])
        self.assertEqual(save.call_args.args[0]["chat_history"][-1]["content"], result["message"])
