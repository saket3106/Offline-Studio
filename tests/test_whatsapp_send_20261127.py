"""A confirmed WhatsApp message is sent, not just typed in (owner choice 2026-11-27: confirm, then send).

Enter is pressed only into WhatsApp Desktop when it is the window in front; every other case falls back to the
old "press Send" hand-off. All key presses and windows here are fakes.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import assistant_actions as aa
from assistant_host import AssistantHost


class Clock:
    def __init__(self): self.now = 0.0
    def __call__(self): return self.now
    def sleep(self, sec): self.now += sec


class PressSendTests(unittest.TestCase):
    def run_send(self, fronts):
        clock, pressed, seen = Clock(), [], list(fronts)
        def front():
            return seen.pop(0) if len(seen) > 1 else seen[0]
        ok = aa.press_whatsapp_send(front, lambda: pressed.append("enter"), clock.sleep, clock)
        return ok, pressed

    def test_presses_once_when_whatsapp_is_in_front(self):
        self.assertEqual(self.run_send(["code", "whatsapp.root", "whatsapp.root"]), (True, ["enter"]))

    def test_never_presses_into_another_window(self):
        self.assertEqual(self.run_send(["chrome"]), (False, []))
        # WhatsApp came up, then the user switched away before the draft loaded.
        self.assertEqual(self.run_send(["whatsapp", "notepad"]), (False, []))


class HostSendTests(unittest.TestCase):
    def make(self, cfg=None, sender=lambda: True, where="WhatsApp"):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.opened, self.sends = [], []
        def send():
            self.sends.append(1); return sender()
        return AssistantHost(Path(tmp.name), lambda: dict({"assistant_enabled": True}, **(cfg or {})), lambda e: None,
                             app_index=object(), power=object(),
                             messenger=lambda phone, text: self.opened.append((phone, text)) or where, whatsapp_send=send)

    def test_known_number_is_sent_after_yes(self):
        host = self.make()
        card = host.plan("whatsapp Mom that I will be late")
        self.assertEqual(self.sends, [])
        result = host.execute(card["id"], {"phone": "+91 98765 43210"})
        self.assertEqual(self.sends, [1]); self.assertTrue(result["card"]["sent"])
        self.assertEqual(result["card"]["spoken"], "Sent to Mom on WhatsApp.")
        again = host.plan("message mom on whatsapp saying home soon")
        self.assertIn("Say yes to send it", again["spoken"])

    def test_unknown_contact_web_fallback_or_switched_off_never_presses(self):
        host = self.make()
        card = host.plan("whatsapp Riya that hi")
        self.assertIn("Say yes to open it in WhatsApp", card["spoken"])
        result = host.execute(card["id"], {})
        self.assertEqual(self.sends, []); self.assertIn("Pick the chat", result["card"]["spoken"])
        for host in (self.make(where="WhatsApp Web in Chrome"), self.make(cfg={"assistant_whatsapp_autosend": False})):
            card = host.plan("whatsapp Mom that hi")
            host.execute(card["id"], {"phone": "+91 98765 43210"})
            self.assertEqual(self.sends, [])

    def test_window_not_in_front_falls_back_to_press_send(self):
        host = self.make(sender=lambda: False)
        card = host.plan("whatsapp Mom that hi")
        result = host.execute(card["id"], {"phone": "+91 98765 43210"})
        self.assertFalse(result["card"].get("sent")); self.assertIn("Press send", result["card"]["spoken"])

    def test_fake_opener_alone_never_gets_the_real_key_press(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        host = AssistantHost(Path(tmp.name), dict, lambda e: None, app_index=object(), power=object(), messenger=lambda p, t: "WhatsApp")
        self.assertIsNone(host.whatsapp_send)


class SpokenRequestTests(unittest.TestCase):
    def test_hindi_marathi_and_open_whatsapp_requests(self):
        cases = {"Open WhatsApp and send hi to Riya": ("Riya", "hi"),
                 "open whatsapp, message Riya saying see you at 6": ("Riya", "see you at 6"),
                 "मम्मी को व्हाट्सएप पर मैसेज भेजो कि मैं लेट हो जाऊंगा": ("मम्मी", "मैं लेट हो जाऊंगा"),
                 "राहुल को WhatsApp करो कि मीटिंग पाँच बजे है": ("राहुल", "मीटिंग पाँच बजे है"),
                 "व्हाट्सएप पर मेरी मम्मी को मैसेज भेजो कि खाना खा लिया": ("मम्मी", "खाना खा लिया"),
                 "आईला व्हॉट्सअ‍ॅपवर मेसेज पाठव की मी उशिरा येईन": ("आई", "मी उशिरा येईन")}
        for text, (to, body) in cases.items():
            found = aa.detect(text)
            self.assertEqual((found["kind"], found["to"], found["text"]), ("whatsapp", to, body), text)
        self.assertEqual(aa.detect("Open WhatsApp")["kind"], "launch")
        self.assertIsNone(aa.detect("मुझे शॉर्ट्स दिखाओ"))  # "shorts" also contains ट्स

    def test_yes_and_no_in_hindi_and_marathi(self):
        from assistant_host import spoken_answer, step_answer
        for said, answer in {"हाँ, भेज दो": "confirm", "हो": "confirm", "ठीक है": "confirm", "हाँ जी": "confirm",
                             "नहीं": "cancel", "नको": "cancel", "मत भेजो": "cancel", "रुको": None}.items():
            self.assertEqual((spoken_answer(said), step_answer(said)), (answer, answer), said)

    def test_card_speaks_the_request_language(self):
        host = HostSendTests.make(self)
        card = host.plan("मम्मी को व्हाट्सएप पर मैसेज भेजो कि मैं लेट हो जाऊंगा")
        self.assertIn("हाँ या ना", card["spoken"])
        done = host.execute(card["id"], {"phone": "+91 98765 43210"})
        self.assertEqual(done["card"]["spoken"], "मम्मी को WhatsApp पर भेज दिया।")


if __name__ == "__main__":
    unittest.main()
