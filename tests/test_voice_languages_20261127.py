"""English, Hindi, Marathi and Hinglish: heard in the language spoken, answered in it (owner request 2026-11-27).

Measured with Kokoro-spoken clips through large-v3: English and Hindi were detected correctly, Hinglish came back
as Devanagari Hindi, one Marathi clip came back as "persian" (p=0.24) in Arabic script. The setting "auto" used
to mean English only.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pc_control as pc
import voice_runtime as vr
from assistant_agent import localized_announcement
from live_voice import (choose_language, reply_language_instruction, romanize_devanagari, spoken_language,
                        voice_response_policy, wake_match, whisper_language_code)


class LanguageChoiceTests(unittest.TestCase):
    def test_marathi_heard_as_persian_is_decoded_as_an_indian_language(self):
        self.assertEqual(choose_language({"language_probabilities": {"fa": .238, "ur": .202, "en": .167, "hi": .077}}), "hi")

    def test_english_stays_english_and_marathi_wins_over_hindi_when_likelier(self):
        self.assertEqual(choose_language({"language_probabilities": {"en": .9, "cy": .05}}), "en")
        self.assertEqual(choose_language({"language_probabilities": {"mr": .5, "hi": .3, "en": .1}}), "mr")
        self.assertIsNone(choose_language({"text": "no probabilities"}))

    def test_a_short_unclear_sentence_stays_in_the_language_of_the_conversation(self):
        unclear = {"language_probabilities": {"en": .4, "hi": .5}}
        self.assertEqual(choose_language(unclear), "hi")
        self.assertEqual(choose_language(unclear, "en"), "en")
        self.assertEqual(choose_language({"language_probabilities": {"en": .5, "hi": .4}}, "hi"), "hi")
        self.assertEqual(choose_language({"language_probabilities": {"en": .1, "hi": .8}}, "en"), "hi")
        self.assertEqual(choose_language({"language_probabilities": {"en": .9, "hi": .05}}, "mr"), "en")

    def test_whisper_names_become_codes(self):
        self.assertEqual(whisper_language_code("hindi"), "hi"); self.assertEqual(whisper_language_code("english"), "en")
        self.assertEqual(whisper_language_code("persian"), "fa")


class ReplyLanguageTests(unittest.TestCase):
    def test_reply_follows_the_spoken_language(self):
        self.assertEqual(spoken_language("Play the next song."), "en")
        self.assertEqual(spoken_language("मुझे अरिजीत सिंह का कोई अच्छा गाना सुनाओ।"), "hi")
        self.assertEqual(spoken_language("मला आज पुण्याचं हवामान सांग."), "mr")
        self.assertEqual(spoken_language("Yaar koi accha sa gaana bajao na"), "hi")
        self.assertIn("Hindi", reply_language_instruction("आज मौसम कैसा है?"))
        self.assertIn("Marathi", reply_language_instruction("तुम्ही एक गाणं लावाल का?"))
        self.assertIn("Devanagari", voice_response_policy("आज मौसम कैसा है?", 512)["instruction"])
        self.assertIn("Reply in English.", voice_response_policy("How is the weather?", 512)["instruction"])

    def test_song_announcement_in_the_request_language(self):
        self.assertEqual(localized_announcement("Playing Kesariya on YouTube.", "केसरिया गाना बजाओ"), "YouTube पर Kesariya चला रहा हूँ।")
        self.assertEqual(localized_announcement("Playing Kesariya on YouTube.", "play kesariya"), "Playing Kesariya on YouTube.")


class DevanagariCommandTests(unittest.TestCase):
    def test_hindi_commands_reach_the_command_rules(self):
        cases = {"केसरिया गाना बजाओ": ("play_music", {"query": "kesariya", "source": "youtube"}),
                 "आवाज़ कम करो": ("volume", {"change": "down"}),
                 "अगला गाना": ("media", {"action": "next"}),
                 "गाना रोको": ("media", {"action": "play_pause"})}
        for text, (tool, args) in cases.items():
            steps = pc.quick_command(romanize_devanagari(text))
            self.assertEqual(steps, [{"tool": tool, "args": args}], text)

    def test_wake_phrase_in_devanagari(self):
        self.assertEqual(wake_match("हे स्टूडियो, अगला गाना"), (True, "अगला गाना"))
        self.assertEqual(wake_match("हे स्टूडियो।"), (True, ""))
        self.assertEqual(wake_match("आज मौसम कैसा है"), (False, ""))


class HinglishSpeechTests(unittest.TestCase):
    def test_romanized_hindi_is_spoken_with_hindi_sounds(self):
        self.assertEqual(vr.hinglish_for_speech("Playing Tum Hi Ho by Arijit Singh on YouTube."),
                         "Playing तुम ही हो by अरिजीत सिंह on YouTube.")
        said = vr.hinglish_for_speech("Main theek hoon, aap kaise ho?")
        self.assertEqual(vr.speech_language(said, "af_heart"), ("hi", "hf_alpha"))

    def test_plain_english_is_never_changed(self):
        for text in ("Hi! How can I help?", "Go to the main menu and do it.", "Playing Wiggle by Jason Derulo on YouTube."):
            self.assertEqual(vr.hinglish_for_speech(text), text)


if __name__ == "__main__":
    unittest.main()
