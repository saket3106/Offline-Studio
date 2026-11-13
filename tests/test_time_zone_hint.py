import datetime
import unittest

from conversation_memory import time_zone_hint

NOW = datetime.datetime(2026, 11, 13, 0, 30)


class TimeZoneHintTests(unittest.TestCase):
    def test_tokyo_monday_to_paris_winter_keeps_monday(self):
        hint = time_zone_hint("If it's 9:00 AM Monday in Tokyo, what time and day is it in Paris in winter?", NOW)
        self.assertIn('9:00 AM Monday in Tokyo (UTC+9)', hint)
        self.assertIn('1:00 AM Monday in Paris (UTC+1)', hint)
        self.assertIn('-8 hours', hint)

    def test_crossing_midnight_names_the_day(self):
        hint = time_zone_hint('Meeting at 3 pm in New York, what time in Pune?', NOW)
        self.assertIn('1:30 AM in Pune (UTC+5:30) (the next day)', hint)

    def test_summer_uses_daylight_saving(self):
        hint = time_zone_hint("when it's 10:30 pm in Delhi what time is it in San Francisco in summer", NOW)
        self.assertIn('10:00 AM in San Francisco (UTC-7)', hint)

    def test_southern_hemisphere_summer_time(self):
        self.assertIn('7:00 AM in London (UTC+0)', time_zone_hint('at 18:00 in Sydney what time in London', NOW))

    def test_capital_codes(self):
        self.assertIn('7:30 PM in Pacific Time (UTC-8) (the previous day)', time_zone_hint('call at 9am IST, what time is that in PST', NOW))

    def test_current_time_in_a_place(self):
        self.assertIn('London: 12:30 AM Friday 13 November 2026', time_zone_hint('what time is it in London now', NOW))

    def test_not_a_conversion(self):
        for text in ('What time is it?', 'Write a story about time in Paris', 'I visited Paris and Tokyo last year',
                     'the best time to visit est and pst', ''):
            self.assertEqual(time_zone_hint(text, NOW), '', text)


if __name__ == '__main__':
    unittest.main()
