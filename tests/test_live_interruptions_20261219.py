"""Talking over Studio Live in English, Hindi and Marathi (owner directive 2026-12-19, section 8)."""
import unittest

import live_voice as lv
import pc_control as pc
from voice_commands_hi import command_text, to_english


class Stopping(unittest.TestCase):
    def session(self, state):
        now = [100.0]; live = lv.LiveVoiceSession(lambda *_: None, clock=lambda: now[0]); live.start("c"); live.publish(state)
        live.interrupt(); return live, now

    def test_a_short_stop_after_cutting_the_answer_off_is_about_the_voice(self):
        for words in ("Stop.", "Wait a second.", "Never mind.", "बस करो।", "थांबा."):
            self.assertTrue(self.session("speaking")[0].only_stopped(words), words)
            self.assertTrue(self.session("thinking")[0].only_stopped(words), words)

    def test_a_new_request_or_a_later_stop_is_not(self):
        live, now = self.session("speaking")
        self.assertFalse(live.only_stopped("Stop, what about Japan?")); self.assertFalse(live.only_stopped("Stop."), "only the first words count")
        live, now = self.session("speaking"); now[0] += 30; self.assertFalse(live.only_stopped("Stop."))
        self.assertFalse(self.session("listening")[0].only_stopped("Stop."), "nothing was cut off: it may mean the music")

    def test_be_quiet_and_ending_the_call_in_three_languages(self):
        for words in ("Be quiet.", "चुप रहो।", "बोलना बंद करो।", "गप्प बसा."): self.assertEqual(lv.session_command(words), "interrupt", words)
        for words in ("बातचीत बंद करो।", "संभाषण बंद करा.", "वॉइस चैट बंद करो", "फिर मिलते हैं", "baat cheet band karo"): self.assertEqual(lv.session_command(words), "exit", words)
        for words in ("आवाज़ बंद करो", "गाना बंद करो", "क्रोम बंद करो", "बातचीत कैसे शुरू करें?", "Be quiet about the surprise"): self.assertIsNone(lv.session_command(words), words)


class Hints(unittest.TestCase):
    def test_hindi_and_marathi_get_a_hint_in_their_own_language(self):
        plain = lv.LIVE_HINT + "YouTube, Spotify."
        self.assertEqual(lv.vocabulary_in("en", plain, "Asha"), plain)
        self.assertEqual(lv.vocabulary_in("hi", plain, "Asha"), lv.NATIVE_HINTS["hi"][0] + "Asha.")
        self.assertEqual(lv.vocabulary_in("mr", lv.DICTATION_HINT + "x."), lv.NATIVE_HINTS["mr"][1])
        self.assertEqual(lv.vocabulary_in("hi", ""), "", "a recording has no hint")
        for pair in lv.NATIVE_HINTS.values():
            for hint in pair: self.assertTrue(lv.echoes_hint(hint), "its own hint is not something that was said")

    def test_an_unclear_short_word_stays_in_the_language_of_the_call(self):
        odd = {"language_probabilities": {"ru": .47, "es": .06, "en": .02, "hi": .004}}
        self.assertEqual(lv.choose_language(odd, "hi"), "hi"); self.assertEqual(lv.choose_language(odd, ""), "en")
        self.assertEqual(lv.choose_language({"language_probabilities": {"en": .96, "hi": .01}}, "hi"), "en")


class Durations(unittest.TestCase):
    def minutes(self, text):
        steps = pc.quick_command(command_text(text)); return steps and steps[0]["tool"] == "timer" and steps[0]["args"]["minutes"]

    def test_halves_and_quarters(self):
        for text, wanted in {"set a timer for two and a half minutes": 2.5, "set a timer for an hour and a half": 90, "set a timer for one hour and ten minutes": 70, "set a timer for twenty-five minutes": 25,
                             "timer for half an hour": 30, "ढाई मिनट का टाइमर लगाओ": 2.5, "धाई मिनिट का टाइमर लगाओ": 2.5, "डेढ़ घंटे का टाइमर लगाओ": 90, "साढ़े तीन मिनट का टाइमर लगाओ": 3.5,
                             "पौने दो घंटे का टाइमर लगाओ": 105, "अडीच मिनिटांचा टायमर लाव": 2.5, "साडेतीन मिनिटांचा टायमर लाव": 3.5, "dhai minute ka timer lagao": 2.5}.items():
            self.assertEqual(self.minutes(text), wanted, text)

    def test_a_timer_that_is_not_understood_or_a_story_is_never_a_song(self):
        for text in ("सारहे तीन मिनट का टाइमर लगाओ", "3.30-Minute का Timer लगाओ", "timer lagao", "मुझे एक कहानी सुनाओ", "कोई चुटकुला सुनाओ"): self.assertIsNone(pc.quick_command(command_text(text)), text)
        self.assertEqual(pc.quick_command(command_text("केसरिया बजाओ"))[0]["tool"], "play_music"); self.assertEqual(pc.quick_command("play one and a half stars")[0]["tool"], "play_music")

    def test_words_that_only_look_alike_stay_as_they_are(self):
        self.assertIsNone(to_english("साधारण बात बताओ")); self.assertIsNone(to_english("यह धन किसका है"))


if __name__ == "__main__": unittest.main()
