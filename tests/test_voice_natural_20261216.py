"""Studio Live phase 5: thinking pauses, "One moment", only what was heard, Hindi and Marathi commands."""
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch

import pc_control as pc
import voice_turns as vt
from voice_commands_hi import command_text, to_english

OPEN = ["Set a timer for", "Remind me to", "Open the", "Play a song from", "I was thinking and", "What is the difference between", "Send a message to my", "So um", "Tell me about the...",
        "I want to", "Email Priya and say that the meeting is at five and", "Can you tell me if", "मुझे बताओ कि", "मला सांग आणि", "Play Kesariya,", "Turn it on and"]
WHOLE = ["Set a timer for 5 minutes.", "Turn it on.", "What is it for?", "What is that for", "I think so.", "Open Chrome", "Who is it from", "Log in", "I don't want to", "What time is it", "Yes.", "Stop.",
         "Where are you from?", "Play Kesariya", "That's what I was looking for", "Go on", "No.", "", "आवाज़ कम करो", "What does this do?", "If you want to", "Volume up", "Is it raining", "Tell me more."]

COMMANDS = {
    "volume up": "आवाज़ बढ़ाओ|आवाज़ थोड़ी बढ़ा दो|आवाज वाढव|आवाज वाढवा|awaz badha do", "volume down": "volume कम करो|आवाज़ कम करो|आवाज कमी कर|awaaz kam karo|awaj kami kar", "mute": "आवाज़ बंद करो|आवाज बंद कर",
    "set volume to 40": "वॉल्यूम 40 करो|वॉल्यूम चालीस कर दो|व्हॉल्यूम ४० कर", "open spotify": "स्पॉटिफाई खोलो|स्पॉटिफाय उघड", "open chrome": "क्रोम खोल दो|क्रोम उघडा|chrome ughad|chrome khol do",
    "close notepad": "नोटपैड बंद करो|नोटपॅड बंद कर|notepad band karo", "open youtube": "यूट्यूब खोलो|यूट्यूब उघड", "open my downloads folder": "डाउनलोड फोल्डर खोलो|डाउनलोड फोल्डर उघड",
    "stop the music": "गाना बंद करो|गाणे बंद कर", "pause the music": "गाना रोको|गाणं थांबव", "next song": "अगला गाना|अगला गाना बजाओ|पुढचं गाणं|पुढचे गाणे लाव|agla gaana bajao", "previous song": "पिछला गाना|मागचं गाणं",
    "play kesariya": "केसरिया गाना बजाओ|केसरिया गाणं लाव", "play arijit singh songs": "अरिजीत सिंह के गाने चलाओ", "play kesariya on youtube": "यूट्यूब पर केसरिया गाना चलाओ",
    "what time is it": "समय क्या हुआ है|कितने बजे हैं|किती वाजले|kitne baje hain|kiti vajle", "what's the date": "आज तारीख क्या है|आज तारीख काय आहे", "how much battery is left": "बैटरी कितनी है|बॅटरी किती आहे",
    "take a screenshot": "स्क्रीनशॉट लो|स्क्रीनशॉट घे", "brightness down": "ब्राइटनेस कम करो|ब्राइटनेस कमी कर", "set brightness to 60": "ब्राइटनेस 60 करो|ब्राइटनेस साठ कर दो",
    "set a timer for 5 minutes": "पाँच मिनट का टाइमर लगाओ|पाच मिनिटांचा टायमर लाव|5 minute ka timer lagao", "set a timer for 2 minutes": "दो मिनट का टाइमर लगा दो", "set a timer for 30 minutes": "आधा घंटे का टाइमर लगाओ",
    "open wifi settings": "वाईफाई सेटिंग खोलो|वायफाय सेटिंग उघड", "lock the pc": "कंप्यूटर लॉक करो", "what's the weather": "मौसम कैसा है|हवामान कसे आहे"}
NOT_COMMANDS = """मुझे पायथन के बारे में बताओ|भारत की राजधानी क्या है|गाना कैसे बनाते हैं|क्रोम क्या है|मुझे नींद नहीं आ रही|आवाज़ मत बढ़ाओ|एक कहानी सुनाओ|मला एक गोष्ट सांग|तुझं नाव काय आहे
पुण्याची लोकसंख्या किती आहे|यह फोल्डर क्यों नहीं खुल रहा|दो और दो कितने होते हैं|एक चुटकुला सुनाओ|kya tum mujhe python sikha sakte ho|mera naam kya hai|mujhe ek joke sunao|कविता सुनाओ|मेरी मदद करो
क्रोम बंद मत करो|व्हाट्सएप पर माँ को मैसेज भेजो|इसे हिंदी में अनुवाद करो|एक ईमेल लिखो|कोई अच्छा गाना बजाओ|What is a band|Do the dishes to relax|The band played a song|open chrome|play some music|set a timer for 5 minutes""".replace("\n", "|").split("|")


class BrokenSentences(unittest.TestCase):
    """A pause makes Whisper put a full stop in the middle (measured 2026-12-17: "Search YouTube for. Guitar Lessons.")."""
    def test_one_sentence_again(self):
        for heard, command in (("Search YouTube for. Guitar Lessons.", {"query": "Guitar Lessons", "source": "youtube"}), ("Close, Notepad.", {"name": "Notepad"}),
                               ("Open. The calculator.", {"name": "calculator"}), ("Play... Bohemian Rhapsody.", {"query": "Bohemian Rhapsody", "source": "youtube"}),
                               ("Set the volume to... thirty percent.", {"level": 30})):
            with self.subTest(heard): self.assertEqual(pc.quick_command(vt.mend(heard))[0]["args"], command)

    def test_whole_sentences_stay_apart(self):
        for heard in ("What is it for. Tell me.", "I like it. Open Spotify.", "Turn it on. And open the door.", "Play. What is the weather?", "Stop. Open Chrome.", "He works for Dr. Smith.", "Wait... what?", ""):
            with self.subTest(heard): self.assertEqual(vt.mend(heard), heard)

    def test_the_switch(self):
        self.assertEqual(vt.mend("Close, Notepad.", {"voice_thinking_pause": "off"}), "Close, Notepad.")

    def test_spelled_out_levels(self):
        for said, level in (("Volume fifty", 50), ("Set the volume to thirty-five percent.", 35), ("Set brightness to one hundred percent", 100)):
            with self.subTest(said): self.assertEqual(pc.quick_command(said)[0]["args"], {"level": level})
        self.assertIsNone(pc.quick_command("How loud is a volume of thirty"))


class HindiMarathi(unittest.TestCase):
    def test_commands(self):
        for english, spoken in COMMANDS.items():
            for said in spoken.split("|"):
                with self.subTest(said): self.assertEqual(to_english(said), english)
            if "weather" not in english: self.assertTrue(pc.quick_command(english), english)

    def test_talk_is_not_a_command(self):
        for said in NOT_COMMANDS:
            with self.subTest(said): self.assertIsNone(to_english(said))
        self.assertEqual(command_text("open chrome"), "open chrome")


class ThinkingPause(unittest.TestCase):
    def test_only_open_sentences_wait(self):
        for said in OPEN:
            with self.subTest(said): self.assertTrue(vt.unfinished(said))
        for said in WHOLE:
            with self.subTest(said): self.assertFalse(vt.unfinished(said))

    def test_the_page_is_asked_to_wait(self):
        events = []
        backend = NS(voice_recording=True, voice_turn_id="t", voice_profiles={"t": {}}, emit_frontend=events.append)
        self.assertTrue(vt.hold_open(None, backend, {"turn": "t"}, "Set a timer for", {}))
        self.assertEqual(events, [{"type": "voiceHold", "turnId": "t", "ms": vt.HOLD_MS}])
        self.assertFalse(vt.hold_open(None, backend, {"turn": "t"}, "Set a timer for", {"voice_thinking_pause": "off"}))
        self.assertFalse(vt.hold_open(None, backend, {"turn": "old"}, "Set a timer for", {}))
        self.assertFalse(vt.hold_open(None, backend, {"turn": "t"}, "Open Chrome", {}))
        self.assertEqual(len(events), 1)


class OnlyWhatWasHeard(unittest.TestCase):
    ANSWER = "The **Moon** orbits the Earth in about 27 days.\n\nIt always shows the same side, because its rotation is locked. The far side was first seen in 1959."

    def test_cut(self):
        cut = vt.cut_to_heard
        self.assertEqual(cut(self.ANSWER, "The Moon orbits the Earth"), "The **Moon** orbits the Earth…")
        self.assertEqual(cut(self.ANSWER, "The Moon orbits the Earth in about 27 days. It always shows the same side"), self.ANSWER.split(", because")[0] + "…")
        self.assertEqual(cut(self.ANSWER, ""), "…")
        self.assertEqual(cut(self.ANSWER, "The Moon orbits the Earth in about 27 days. It always shows the same side, because its rotation is locked. The far side was first seen in 1959."), self.ANSWER)
        self.assertEqual(cut("चाँद पृथ्वी के चारों ओर घूमता है।", "चाँद पृथ्वी के"), "चाँद पृथ्वी के…")

    def backend(self, position, text=None, state="speaking", cfg=None):
        live = NS(active=True, response_id="m")
        backend = NS(live_voice_session=live, current="c")
        vt.note_interruption(backend, NS(state=state, message_id="m", text=text or "One moment. The Moon orbits the Earth in about 27 days.", position=position), cfg or {})
        return backend

    def test_the_model_sees_the_heard_part_and_the_chat_keeps_all(self):
        backend = self.backend(len("One moment. The Moon orbits the Ea"))
        rows = [("user", "Tell me about the moon", "", None), ("assistant", self.ANSWER, "", None), ("user", "What?", "", None)]
        seen = vt.heard_rows(backend, rows, True)
        self.assertEqual(seen[1][1], "The **Moon** orbits the…")
        self.assertEqual(rows[1][1], self.ANSWER)
        later = vt.heard_rows(backend, rows + [("assistant", "Sure.", "", None), ("user", "Go on", "", None)], True)
        self.assertEqual((later[1][1], later[3][1]), (seen[1][1], "Sure."), "the same history every turn, so the prompt cache holds")
        self.assertEqual(vt.heard_rows(backend, rows, False)[1][1], self.ANSWER, "a typed question: the answer was on the screen")

    def test_nothing_is_cut_without_an_interruption_or_with_the_switch_off(self):
        for backend in (self.backend(20, state="ready"), self.backend(20, cfg={"voice_heard_only": "off"})):
            self.assertIsNone(getattr(backend, "_voice_cut", None))
        rows = [("assistant", "Hi", "", None)]
        self.assertIs(vt.heard_rows(NS(current="c"), rows, True), rows)


class OneMoment(unittest.TestCase):
    def setup(self, **speech):
        said = []
        speech = NS(**{"streaming": True, "message_id": "m", "text": "", "chunks": [], "push_stream_chunk": said.append, **speech})
        live = NS(active=True, response_id="m", matches=lambda sid: sid == "s")
        return NS(live_voice_session=live, frontend_bridge=NS(speech=speech), voice_turn_id="t", busy=True, voice_profiles={"t": {}}), said

    def test_said_only_when_the_answer_is_late(self):
        backend, said = self.setup()
        self.assertTrue(vt._one_moment(backend, "t", "s", "Why is the sky blue?"))
        self.assertEqual(said, ["One moment.\n"])
        backend, said = self.setup()
        vt._one_moment(backend, "t", "s", "आसमान नीला क्यों है?"); self.assertEqual(said, ["एक पल।\n"])
        for change in ({"text": "The sky"}, {"chunks": ["The sky"]}):
            backend, said = self.setup(**change)
            self.assertFalse(vt._one_moment(backend, "t", "s", "Why?")); self.assertEqual(said, [])
        backend, said = self.setup(); backend.busy = False
        self.assertFalse(vt._one_moment(backend, "t", "s", "Why?"))
        backend, said = self.setup()
        self.assertFalse(vt._one_moment(backend, "older", "s", "Why?")); self.assertEqual(said, [])

    def test_switch(self):
        with patch.object(vt.QTimer, "singleShot") as timer:
            vt.promise_answer(None, "t", "s", "Why?", {"voice_one_moment": "off"}); timer.assert_not_called()
            vt.promise_answer(None, "t", "s", "Why?", {}); timer.assert_called_once()


if __name__ == "__main__":
    unittest.main()
