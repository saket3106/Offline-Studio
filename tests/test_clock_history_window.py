import datetime
import unittest

from conversation_memory import history_window, history_window_answer, memory_intent
from intelligence import clock_answer, resolve_deterministic_task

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


if __name__ == "__main__":
    unittest.main()
