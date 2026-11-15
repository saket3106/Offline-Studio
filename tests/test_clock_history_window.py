import datetime
import unittest

from conversation_memory import history_window, history_window_answer, memory_intent
from intelligence_engine import festival_date_context, needs_web
from intelligence import calendar_answer, clock_answer, resolve_deterministic_task, response_plan

NOW = datetime.datetime(2026, 11, 15, 13, 5)


class ClockAnswerTests(unittest.TestCase):
    def test_date_day_and_time_questions_answer_from_the_clock(self):
        self.assertEqual(clock_answer("What is today's date and what day of the week is it?", NOW),
                         "Today is Sunday, 15 November 2026.")
        self.assertEqual(clock_answer("what time is it?", NOW), "It's 1:05 PM.")
        self.assertEqual(clock_answer("what is the current time and date", NOW),
                         "Today is Sunday, 15 November 2026. It's 1:05 PM.")

    def test_questions_about_other_dates_or_places_go_to_the_model(self):
        for question in ("How many days are left until 1 January 2027?", "what time is it in London?",
                         "What day was 15 August 1947?", "what day is tomorrow", "What is the date of Diwali this year?",
                         "Which day of the week is Christmas?", "what date is Holi"):
            self.assertEqual(clock_answer(question, NOW), "", question)

    def test_resolver_returns_the_datetime_tool(self):
        result = resolve_deterministic_task({"route_target": "TOOL", "text": "What day is it today?"})
        self.assertEqual(result["tool"], "datetime")
        self.assertTrue(result["answer"].startswith("Today is "))


class HistoryWindowTests(unittest.TestCase):
    def test_windows(self):
        start, end, label = history_window("what did we talk about yesterday", NOW)
        self.assertEqual(datetime.datetime.fromtimestamp(start), datetime.datetime(2026, 11, 14))
        self.assertEqual(datetime.datetime.fromtimestamp(end), datetime.datetime(2026, 11, 15))
        self.assertIn("Saturday, 14 November", label)
        start, _, _ = history_window("what did I ask 3 days ago", NOW)
        self.assertEqual(datetime.datetime.fromtimestamp(start), datetime.datetime(2026, 11, 12))
        start, end, _ = history_window("my chats from last week", NOW)
        self.assertEqual(datetime.datetime.fromtimestamp(start), datetime.datetime(2026, 11, 2))
        self.assertEqual(datetime.datetime.fromtimestamp(end), datetime.datetime(2026, 11, 9))
        self.assertIsNone(history_window("what did we decide about the database", NOW))

    def test_past_time_chat_questions_search_history(self):
        for question in ("What did we talk about yesterday?", "what did I ask you 3 days ago",
                         "show me my chats from last week"):
            intent = memory_intent(question)
            self.assertTrue(intent["retrieve"], question)
            self.assertTrue(intent["window"], question)
        for question in ("What is the weather today?", "What did you do today?",
                         "How many conversations happen today on WhatsApp?"):
            self.assertFalse(memory_intent(question)["retrieve"], question)

    def test_window_answer_lists_that_days_chats(self):
        sources = [
            {"role": "user", "chatId": "a", "title": "Trip plan", "excerpt": "Plan a trip to Lakeview", "created": 1,
             "id": "M1", "messageId": 1, "url": "x"},
            {"role": "assistant", "chatId": "a", "title": "Trip plan", "excerpt": "Sure", "created": 2, "id": "M2",
             "messageId": 2},
            {"role": "user", "chatId": "b", "title": "Fix code", "excerpt": "Fix code", "created": 3, "id": "M3",
             "messageId": 3},
        ]
        answer = history_window_answer("What did we talk about yesterday?", sources)
        self.assertTrue(answer.startswith("We had 2 chats yesterday"))
        self.assertIn("**Trip plan**", answer)
        self.assertIn("Plan a trip to Lakeview", answer)
        self.assertTrue(history_window_answer("What did we talk about yesterday?", []).startswith("I don’t see any chats"))
        self.assertIsNone(history_window_answer("what did we talk about yesterday about gardening", sources))


class CalendarAnswerTests(unittest.TestCase):
    def test_weekdays_and_day_counts_are_computed(self):
        self.assertEqual(calendar_answer("Which day of the week is Christmas this year?", NOW),
                         "Christmas Day 2026 (25 December) falls on a Friday (in 40 days).")
        self.assertEqual(calendar_answer("How many days are left until 26 January 2027?", NOW),
                         "There are 72 days left until 26 January 2027, which is a Tuesday.")
        self.assertEqual(calendar_answer("What day was 15 August 1947?", NOW), "15 August 1947 was a Friday.")
        self.assertEqual(calendar_answer("What day of the week was Christmas 1999?", NOW),
                         "Christmas Day 1999 (25 December) was a Saturday.")
        self.assertIn("Friday", calendar_answer("how many days till new year", NOW))

    def test_moving_festivals_ranges_and_invalid_dates_go_to_the_model(self):
        for question in ("What day of the week is Diwali?", "how many days between 1 March and 10 April",
                         "tell me what day 31 February 2027 is", "Which day is Christmas Eve?",
                         "How many weeks until Christmas?", "what day of the week is it"):
            self.assertEqual(calendar_answer(question, NOW), "", question)

    def test_window_answer_groups_repeated_titles(self):
        sources = [{"role": "user", "chatId": c, "title": "Phone compare", "excerpt": "Compare phones", "created": i,
                    "id": "M%d" % i, "messageId": i, "url": "x"} for i, c in enumerate("abc", 1)]
        answer = history_window_answer("What did we talk about yesterday?", sources)
        self.assertEqual(answer.count("**Phone compare**"), 1)
        self.assertIn("(3 chats)", answer)


class ShoppingPlanTests(unittest.TestCase):
    def test_budget_buying_advice_hedges_current_models_and_prices(self):
        for question in ("Recommend a good laptop for coding under ₹60,000", "best phone under 25,000"):
            plan = response_plan(question)
            self.assertEqual(plan["kind"], "shopping", question)
        for question in ("which number is below 10: 4 or 12", "Write a function that returns items under 1000",
                         "I have a budget of 5000, plan a trip to Lakeview"):
            self.assertNotEqual(response_plan(question)["kind"], "shopping", question)


class FestivalDateTests(unittest.TestCase):
    def test_movable_festival_dates_search_the_web_in_automatic_mode(self):
        # Owner decision 2026-11-15: lunar festival dates are looked up, not recalled.
        for question in ("What is the date of Diwali this year?", "When is Holi in 2027?",
                         "How many days until Raksha Bandhan?", "when are the bank holidays in December"):
            self.assertTrue(needs_web(question, "hybrid"), question)
            self.assertFalse(needs_web(question, "offline"), question)

    def test_dates_stated_for_the_asked_year_are_put_before_the_model(self):
        sources = [{"id": "K1", "title": "Diwali 2026 falls on November 8, a lucky date", "excerpt": ""},
                   {"id": "K2", "title": "Diwali 2024 date: October 31 or November 1?", "excerpt": "New Moon on November 9"},
                   {"id": "K3", "title": "Calendar", "excerpt": "Diwali 2026: 8th November, Sunday."}]
        line = festival_date_context("What is the date of Diwali this year?", sources, datetime.date(2026, 11, 15))
        self.assertIn("8 November 2026 (Sunday) [K1] [K3]", line)
        self.assertNotIn("November 1", line.split("Answer")[0])
        self.assertEqual(festival_date_context("When is Holi in 2027?", sources, datetime.date(2026, 11, 15)), "")

    def test_other_festival_questions_stay_local(self):
        for question in ("Why do we celebrate Diwali?", "write a Diwali greeting for my team", "What is Easter about?",
                         "Which day of the week is Christmas this year?"):
            self.assertFalse(needs_web(question, "hybrid"), question)


if __name__ == "__main__":
    unittest.main()
