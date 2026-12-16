"""Real mouse, searching a page and opening a result: without Windows, a model or a real click."""
import time
import unittest
from ctypes import wintypes
from unittest.mock import patch

import desktop_awareness as da
import desktop_control as dc
import live_web as lw
from pc_control import KNOWN_SITES
from tests.test_desktop_control_20261216 import FakeAutomation, FakeWindow, agent_for, finish


def steps(text, here=""):
    return [(s["tool"], *s["args"].values()) for s in lw.web_task(text, KNOWN_SITES, here) or []]


class Sentences(unittest.TestCase):
    def test_open_search_and_choose(self):
        youtube = [("open_app", "youtube"), ("search_in_app", "guitar lessons", "youtube")]
        for text, expected in (
                ("Open YouTube and search for guitar lessons", youtube),
                ("Open YouTube, search for guitar lessons and open the first video", youtube + [("open_result", "1", "")]),
                ("Open YouTube. Search for guitar lessons. Open the second video.", youtube + [("open_result", "2", "")]),
                ("Search YouTube for guitar lessons", youtube), ("Search for guitar lessons on YouTube and play the third one", youtube + [("open_result", "3", "")]),
                ("Search for salt and pepper recipes on YouTube", [("open_app", "youtube"), ("search_in_app", "salt and pepper recipes", "youtube")]),
                ("Open Amazon and search for headphones and sort by price", [("open_app", "amazon"), ("search_in_app", "headphones", "amazon"), ("use_app", "sort by price")]),
                ("Open Amazon, search for lamps, sort by price and open the first one", [("open_app", "amazon"), ("search_in_app", "lamps", "amazon"), ("use_app", "sort by price"), ("open_result", "1", "")]),
                ("Open Spotify and search for jazz", [("open_app", "spotify"), ("search_in_app", "jazz", "spotify")])):
            with self.subTest(text): self.assertEqual(steps(text), expected)

    def test_on_the_page_in_front(self):
        self.assertEqual(steps("Search for guitar lessons", "youtube"), [("search_in_app", "guitar lessons", "")])
        self.assertEqual(steps("open youtube and search for jazz", "youtube"), [("search_in_app", "jazz", "youtube")])
        self.assertEqual(steps("open the second video", "youtube"), [("open_result", "2", "")])
        self.assertEqual(steps("play the one by Andy Guitar", "youtube"), [("open_result", "1", "Andy Guitar")])

    def test_other_sentences_keep_their_way(self):
        for text, here in (("Open YouTube and play Believer", ""), ("Search for guitar lessons", ""), ("Search the web for phone news", "page"), ("Find my resume", "page"),
                           ("Search for love in my documents", "page"), ("What is a good video?", "youtube"), ("play it", "youtube"), ("Open the report and find the total", ""),
                           ("Start a timer and look up pasta recipes", ""), ("Open notepad and find the word apple", ""), ("Open my documents and search for x", "")):
            with self.subTest(text): self.assertEqual(steps(text, here), [])


def control(index, type, name, rect, can=("invoke",)):
    return da.Control(index, name, type, rect, can=frozenset(can))


class ThePage(unittest.TestCase):
    def test_the_search_box(self):
        bar, page = control(1, "text box", "Address and search bar", (170, 61, 900, 85)), control(2, "document", "Page", (0, 97, 1200, 900))
        mail, box, kind = control(3, "text box", "Enter your email", (200, 400, 500, 430)), control(4, "dropdown", "Search Amazon.in", (400, 108, 800, 146), ("value",)), control(5, "dropdown", "Search in", (300, 107, 390, 142), ("value",))
        self.assertIsNone(lw.search_field([bar, page, mail], True))   # never the only other box of the page
        self.assertIs(lw.search_field([bar, page, kind, box, mail], True), box)
        self.assertIs(lw.search_field([bar, page], True, address=True), bar)
        button = control(6, "button", "Search or jump to", (900, 110, 1000, 140))
        self.assertIs(lw.search_button([control(7, "button", "Tab search", (0, 10, 40, 40)), bar, page, button], True), button)

    def test_results_without_menus_and_adverts(self):
        link = lambda i, name, x, y, address: (control(i, "link", name, (x, y, x + 300, y + 20)), address)
        page = "https://find.example/search?q=mountain+bikes"
        links = [link(1, "Images", 10, 100, page + "&type=images"), link(2, "Cheap mountain bikes here", 130, 200, "https://find.example/y.js?ad_domain=a.example"),
                 link(3, "https://one.example", 160, 290, "https://one.example/a"), link(4, "Ten best mountain bikes tested", 130, 300, "https://one.example/a"),
                 link(5, "Mountain bikes compared", 130, 400, "https://two.example/b"), link(6, "Download our browser today for free", 900, 300, "https://find.example/app")]
        self.assertEqual([c.index for c in lw.results(links, page)], [4, 5])
        self.assertEqual(lw.results([link(1, "Go to Google Home", 10, 10, "https://find.example/home"), link(2, "Our stores near you", 10, 40, "https://find.example/x")], page), [])
        videos = [link(1, "Guitar lesson one", 630, 300, "https://www.youtube.com/watch?v=1"), link(2, "Andy Guitar", 660, 340, "https://www.youtube.com/@andy"), link(3, "Guitar lesson two", 630, 100, "https://www.youtube.com/watch?v=2")]
        found = lw.results(videos, "https://www.youtube.com/results?search_query=guitar")
        self.assertEqual([c.index for c in found], [3, 1])
        self.assertEqual(lw.named_result(found, "Andy Guitar", [c for c, _ in videos]).index, 1)
        self.assertIsNone(lw.named_result(found, "violin concerto"))


class MouseWindow(FakeWindow):
    """Counts where the mouse went; a click does what the control under it does."""
    def __init__(self, *controls, **more):
        super().__init__(*controls, **more)
        self.cfg["live_mouse"], self.glides, self.clicks, self.block = "on", [], [], None

    def glide(self, x, y, stop=lambda: False):
        self.glides.append((x, y))
        if self.block: raise self.block.pop() if isinstance(self.block, list) else self.block

    def click(self, x, y, handle):
        hit = next(c for c in self.items if c.rect[0] <= x <= c.rect[2] and c.rect[1] <= y <= c.rect[3])
        self.clicks.append(hit.name)
        uia = FakeAutomation(self)
        uia.toggle(hit) if "toggle" in hit.can else uia.focus(hit) if hit.type in da.TEXT_FIELDS else self.on.get(hit.name, lambda: None)()

    def allow(self, answer=True):
        FakeAutomation.under = lambda uia, c, x, y: answer
        FakeAutomation.is_selected = lambda uia, c: False


class Mouse(unittest.TestCase):
    def setUp(self):
        self.w = MouseWindow(("button", "Save"), ("button", "Delete"), ("checkbox", "Bold"), ("text box", "Name")); self.w.allow()
        self.w.on["Save"] = lambda: self.w.add("text", "Saved")
        self.addCleanup(lambda: [delattr(FakeAutomation, n) for n in ("under", "is_selected") if hasattr(FakeAutomation, n)])

    def test_points_and_clicks(self):
        result = self.w.control.click({"name": "save"})
        self.assertEqual((self.w.clicks, self.w.pressed, result["confirmed"]), (["Save"], [], True))
        self.w.control.click({"name": "bold"})
        self.assertEqual(self.w.values["Bold"], 1)
        self.w.control.type_text({"text": "Riya Shah", "field": "name"})
        self.assertEqual((self.w.clicks[-1], self.w.values["Name"]), ("Name", "Riya Shah"))

    def test_covered_or_off_means_pressed_directly(self):
        self.w.allow(False)
        self.w.control.click({"name": "save"})
        self.assertEqual((self.w.clicks, self.w.pressed), ([], ["Save"]))
        self.w.cfg["live_mouse"] = "off"; self.w.glides.clear()
        self.w.control.click({"name": "save"})
        self.assertEqual((self.w.glides, self.w.pressed), ([], ["Save", "Save"]))

    def test_risky_buttons_still_ask(self):
        agent = agent_for(self.w); run = agent.start("Click delete")
        finish(agent, run)
        self.assertEqual((run["status"], self.w.clicks), ("awaiting", []))
        agent.cancel(run["id"])

    def test_the_user_moves_the_mouse(self):
        self.w.block = dc.MouseTaken()
        agent = agent_for(self.w); run = agent.start("Click save")
        for _ in range(300):
            if any("moved the mouse" in str(s.get("message")) for s in run["steps"]): break
            time.sleep(.01)
        self.assertIn("moved the mouse", run["steps"][0]["message"])
        self.assertEqual((self.w.clicks, self.w.pressed), ([], []))
        self.w.block = None
        agent.resume(run["id"]); finish(agent, run)
        self.assertEqual((run["status"], self.w.clicks), ("done", ["Save"]), run)

    def test_glide_stops_for_the_user_and_for_cancel(self):
        class U:
            at = (0, 0); moves = 0; foreign = False
            def GetCursorPos(self, ref): ref._obj.x, ref._obj.y = (900, 900) if self.foreign and self.moves else self.at
            def SetCursorPos(self, x, y): self.at = (x, y); self.moves += 1
        real = dc.RealInput.__new__(dc.RealInput); real.u = U()
        real.point = lambda x=0, y=0: wintypes.POINT(x, y)
        real.glide(400, 300); self.assertEqual(real.u.at, (400, 300))
        with self.assertRaises(RuntimeError): real.glide(10, 10, stop=lambda: True)
        real.u.foreign, real.u.moves = True, 0
        with self.assertRaises(dc.MouseTaken): real.glide(800, 10)


class SearchAndOpen(unittest.TestCase):
    def setUp(self):
        self.w = MouseWindow(("document", "Videos"), ("text box", "Search"), process="chrome", title="YouTube - Google Chrome"); self.w.allow()
        self.addCleanup(lambda: [delattr(FakeAutomation, n) for n in ("under", "is_selected") if hasattr(FakeAutomation, n)])
        plain = self.w.keys

        def keys(names):
            plain(names)
            if names == ["enter"]:
                self.w.info["title"] = "guitar lessons - YouTube - Google Chrome"
                for i, name in enumerate(("Guitar lesson one", "Guitar lesson two")):
                    self.w.add("link", name); self.w.items[-1].can = frozenset({"invoke", "value"})
                    self.w.values[name] = f"https://www.youtube.com/watch?v={i}"
        self.w.keys = keys

    def test_whole_sentence(self):
        agent = agent_for(self.w); run = finish(agent, agent.start("Search for guitar lessons and open the second video"), 20)
        self.assertEqual((run["status"], self.w.values["Search"], self.w.keys_sent, self.w.clicks), ("done", "guitar lessons", ["enter"], ["Search", "Guitar lesson two"]))
        self.assertEqual(run["reply"], "Searched for guitar lessons. Opened Guitar lesson two.")

    def test_a_page_that_is_still_changing(self):
        self.w.keys(["enter"]); self.w.keys_sent.clear(); self.w.allow(False)
        gone = self.w.items.pop()
        looks = []
        def look(handle=None, real=self.w.see.look):  # the first look still sees a result that is gone a moment later
            looks.append(1); shot = real(handle)
            if len(looks) == 1: shot.controls.append(gone)
            return shot
        self.w.see.look = look
        self.w.on["Guitar lesson two"] = lambda: None
        gone_again = lambda: self.w.items.append(gone)
        self.w.control.sleep = lambda s: gone_again() if len(looks) == 2 else None
        self.assertEqual(self.w.control.open_result({"number": "2"})["message"], "Opened Guitar lesson two.")
        self.assertEqual(self.w.pressed, ["Guitar lesson two"])

    def test_voice_takes_the_same_way(self):
        """Voice asks desktop_steps first and may already have opened the site: the first step is the same as for "open YouTube" alone."""
        from pc_control import quick_command
        agent = agent_for(self.w); self.w.info["title"] = "Inbox - Google Chrome"
        whole = agent.desktop_steps("Open YouTube and search for guitar lessons and open the second video")
        self.assertEqual(whole[:1], quick_command("open youtube"))
        self.assertEqual([s["tool"] for s in whole[1:]], ["search_in_app", "open_result"])
        self.w.cfg["live_control"] = "off"
        self.assertIsNone(agent.desktop_steps("Search for guitar lessons"))

    def test_several_clicks_are_not_one_button(self):
        agent = agent_for(self.w)
        self.assertEqual(agent.desktop_steps("Click subscriptions and then go back home"), [{"tool": "use_app", "args": {"goal": "Click subscriptions and then go back home"}}])
        self.assertEqual(agent.desktop_steps("Click terms and conditions")[0]["tool"], "click_control")

    def test_the_model_goes_round_in_circles(self):
        w = FakeWindow(("link", "Home"), ("link", "Subscriptions"))
        for name in ("Home", "Subscriptions"): w.on[name] = lambda n=name: w.info.update(title=n)
        agent = agent_for(w); agent.engine_getter = lambda: object()
        turns = iter(["2", "1"] * 10)
        agent.app_chooser = lambda goal, shot, choices, log: {"action": "click", "number": next(turns)}
        run = finish(agent, agent.start("click subscriptions and then go back home"))
        self.assertEqual((run["status"], w.pressed), ("done", ["Subscriptions", "Home"]))

    def test_enter_in_an_ai_chat_asks_first(self):
        import desktop_control as dc
        for process, title, asks in (("claude", "Claude", True), ("chrome", "ChatGPT - Google Chrome", True), ("chrome", "Plan my trip - Claude - Google Chrome", True),
                                     ("chrome", "Claude Monet - Wikipedia - Google Chrome", False), ("chrome", "YouTube - Google Chrome", False)):
            self.assertEqual(dc.keys_need_yes("enter", {"process": process, "title": title}), asks, title)

    def test_no_search_box(self):
        self.w.items = self.w.items[:1]
        with patch.object(dc.time, "monotonic", side_effect=iter(range(0, 4000, 1)).__next__):
            with self.assertRaisesRegex(RuntimeError, "search box"): self.w.control.search_in_app({"query": "x y"})
        self.assertEqual(self.w.typed, [])


if __name__ == "__main__":
    unittest.main()
