"""Follow-up subjects, product searches, web carry-over and detail requests (owner chat 2026-11-17).

Held-out names only: none of these prompts is the conversation that showed the faults."""
import hashlib, sqlite3, tempfile, threading, unittest
from pathlib import Path

import research_network; research_network._LOCAL_SEARCH.update(ok=False, checked=float('inf'))  # never the PC's real local search engine
from intelligence import detail_requested, response_plan
from intelligence_engine import (DEFAULTS, IntelligenceEngine, NetworkGrant, citation_context, compact_query, deep_queries, fan_out,
                                 followup_subject, named_product, product_fact_context, research_depth, research_request,
                                 needs_web, topic_query, with_subject)
from memory_manager import calculate_dynamic_context_budget

WEB = {"intelligence": {"counts": {"queries": 3}, "subject": "Pixel 9a"}}
THREAD = [("user", "use the web and tell me about the pixel 9a", {}), ("assistant", "The Pixel 9a is a phone.", WEB)]
LOCAL_THREAD = [("user", "tell me about the pixel 9a", {}), ("assistant", "The Pixel 9a is a phone.", {})]


class ProductNameTests(unittest.TestCase):
    def test_names_in_any_letter_case(self):
        for text, name in [("galaxy s25 ultra camera", "Galaxy S25 Ultra"), ("Redmi Note 14 Pro+ price", "Redmi Note 14 Pro+"),
                           ("nothing phone (3) review", "Nothing Phone (3)"), ("macbook air m4 battery", "MacBook Air M4"),
                           ("rtx 4060 ti benchmark", "RTX 4060 Ti"), ("is the pixel 9a good", "Pixel 9a"),
                           ("oneplus 13r launch date", "OnePlus 13r"), ("tell me about the vivo x200 pro", "Vivo X200 Pro")]:
            self.assertEqual(named_product(text), name, text)

    def test_numbers_that_are_not_models(self):
        for text in ["galaxy 3 billion users", "vivo 5g phone", "samsung 2025 lineup", "pixel 20 percent brighter", "what is the latest oppo phone",
                     "explain photosynthesis", "who won the 2024 election"]:
            self.assertEqual(named_product(text), "", text)


class FollowUpSubjectTests(unittest.TestCase):
    EARLIER = ["hello", "tell me about the galaxy s25 ultra"]

    def test_bare_follow_ups_take_the_earlier_subject(self):
        for text in ["then use web to gather all the info about it", "tell me all its specs in detailed way", "more details",
                     "give detailed long info not so short", "what about the camera?", "how much does that phone cost"]:
            self.assertEqual(followup_subject(text, self.EARLIER), "Galaxy S25 Ultra", text)

    def test_messages_with_their_own_subject_do_not(self):
        for text in ["who won the ipl 2025 final", "tell me about the pixel 9a", "compare iPhone 16 and Pixel 9", "explain how vaccines work",
                     "what is the latest oppo phone and its specs"]:
            self.assertEqual(followup_subject(text, self.EARLIER), "", text)

    def test_non_product_subjects_carry_too(self):
        self.assertIn("Chandrayaan-3", followup_subject("tell me more about it", ["explain the Chandrayaan-3 mission"]))
        self.assertEqual(followup_subject("more details", []), "")

    def test_the_search_names_the_subject_not_the_wording(self):
        for text, expected in [("then use web to gather all the info about it", "Galaxy S25 Ultra"),
                               ("tell me all its specs in detailed way", "Galaxy S25 Ultra specifications"),
                               ("what about the camera?", "Galaxy S25 Ultra camera"),
                               ("how much does that phone cost in india", "Galaxy S25 Ultra cost India")]:
            self.assertEqual(compact_query(with_subject(text, "Galaxy S25 Ultra")), expected, text)

    def test_request_wording_is_not_searched(self):
        self.assertEqual(compact_query("give detailed long brief info about the pixel 9a device use web for refrences"), "Pixel 9a")
        self.assertEqual(topic_query("use the internet to find information about solar panel subsidies"), "solar panel subsidies")
        self.assertNotIn("use", topic_query("then use web to gather all the info about black holes").split())
        self.assertEqual(compact_query("iPhone 16 Pro price in India"), "iPhone 16 Pro price India")


class ResearchRequestTests(unittest.TestCase):
    def test_detail_follow_ups_continue_the_web_research(self):
        for text in ["give detailed long info not so short", "tell me all its specs in detailed way", "more about the camera", "pixel 9a full specs"]:
            plan = research_request(text, THREAD)
            self.assertTrue(plan["force_web"], text)
            self.assertIn("pixel 9a", plan["query"].casefold(), text)

    def test_no_carry_over_without_earlier_web_research(self):
        for text in ["give detailed long info not so short", "tell me all its specs"]:
            plan = research_request(text, LOCAL_THREAD)
            self.assertFalse(plan["force_web"], text)
            self.assertEqual(plan["subject"], "Pixel 9a", text)

    def test_format_changes_new_subjects_and_refusals_stay_local(self):
        for text in ["give all this info in table", "make it shorter", "translate that to hindi", "ok thanks", "what is photosynthesis in detail",
                     "explain it in detail without the web", "tell me about the galaxy s25 in detail"]:
            self.assertFalse(research_request(text, THREAD)["force_web"], text)
        self.assertEqual(research_request("give all this info in table", THREAD)["query"], "give all this info in table")
        self.assertEqual(research_request("ok thanks", THREAD)["query"], "ok thanks")
        self.assertFalse(research_request("more details", THREAD, mode="offline")["force_web"])


class ProductSearchTests(unittest.TestCase):
    CFG = {**DEFAULTS, "research_provider": "web", "research_max_queries": 3}

    def test_a_product_gets_its_spec_pages_and_news(self):
        query = "search the web for the galaxy s25 ultra camera"
        rows = fan_out(query, compact_query(query), self.CFG)
        self.assertEqual([row[0] for row in rows], ["Galaxy S25 Ultra camera", "Galaxy S25 Ultra specifications", "Galaxy S25 Ultra"])
        self.assertFalse(any("overview comparison" in row[0] or row[0].startswith("list of") for row in rows))

    def test_an_upcoming_product_gets_launch_news_and_leaks(self):
        query = "use the web: when will the oneplus 15 launch and what are the expected specs"
        rows = fan_out(query, compact_query(query), {**self.CFG, "research_max_queries": 6})
        self.assertIn(("OnePlus 15 launch date", ["bingnews"]), rows)
        self.assertIn("OnePlus 15 expected specifications leaks", [row[0] for row in rows])
        deep = [row[0] for row in deep_queries(query, compact_query(query), rows)]
        self.assertIn("OnePlus 15 leaks rumours", deep)
        self.assertFalse(any("explained in detail" in row or row.endswith(" guide") for row in deep))

    def test_detail_requests_research_deeply(self):
        for text in ["give long info about the pixel 9a not so short", "tell me more about the pixel 9a", "full specs of the pixel 9a"]:
            self.assertEqual(research_depth(text), "deep", text)
        self.assertEqual(research_depth("pixel 9a price"), "standard")

    def test_deep_product_searches(self):
        query = "search the web for everything about the Pixel 9a"
        rows = [row[0] for row in deep_queries(query, compact_query(query), fan_out(query, compact_query(query), self.CFG))]
        for wanted in ["Pixel 9a review", "Pixel 9a full specifications", "Pixel 9a specifications"]:
            self.assertIn(wanted, rows)


def _source(ident, title, excerpt, facts=()):
    return {"id": ident, "url": "https://example.org/" + ident, "title": title, "excerpt": excerpt, "fetchStatus": "FETCHED", "facts": list(facts)}


class AnswerGuidanceTests(unittest.TestCase):
    SOURCES = [_source("Kaaaaaaaaaaaaaaa1", "Pixel 9a - Full phone specifications", "The Pixel 9a has a 6.3-inch display and a 5100 mAh battery.")]

    def test_detailed_product_request_asks_for_a_long_sectioned_answer(self):
        context, used = citation_context(self.SOURCES, query="search the web for everything about the Pixel 9a", depth="deep", budget=6400)
        self.assertEqual(used, ["Kaaaaaaaaaaaaaaa1"])
        for phrase in ["search overview", "400-600 words", "### Key takeaways", "about the Pixel 9a only", "never a sibling"]:
            self.assertIn(phrase, context, phrase)

    def test_standard_request_keeps_the_short_guidance(self):
        context, _ = citation_context(self.SOURCES, query="search the web for the Pixel 9a price", depth="standard", budget=5200)
        self.assertNotIn("400-600 words", context)
        self.assertNotIn("unreleased", context)

    def test_follow_up_subject_and_unreleased_notes(self):
        context, _ = citation_context(self.SOURCES, query="tell me all OnePlus 15 specs expected at launch", depth="deep", subject="OnePlus 15")
        self.assertIn("refers to OnePlus 15", context)
        self.assertIn("reported or expected", context)

    def test_comparisons_keep_their_own_shape(self):
        context, _ = citation_context(self.SOURCES, query="search the web and compare the Pixel 9a and the iPhone 16e in detail", depth="deep")
        self.assertNotIn("400-600 words", context)
        self.assertNotIn("only: use figures", context)

    def test_product_figures_are_given_as_verified_lines(self):
        fact = lambda attribute, value: {"item": "Pixel 9a", "attribute": attribute, "value": value, "variant": "", "evidence": attribute + " " + value,
                                         "weak": False, "onroad": False, "_label": ""}
        sources = [_source("Kaaaaaaaaaaaaaaa1", "Pixel 9a - Full phone specifications", "x", [fact("Battery", "5100 mAh"), fact("Display", "6.3 inches")])]
        packet = {"sources": sources, "contextSourceIds": []}
        text = product_fact_context(packet, "search the web for the pixel 9a full specs", "Pixel 9a")
        self.assertIn("Verified figures for the Pixel 9a", text)
        self.assertIn("5100 mAh [Kaaaaaaaaaaaaaaa1]", text)
        self.assertIn("6.3 inches", text)
        self.assertEqual(packet["contextSourceIds"], ["Kaaaaaaaaaaaaaaa1"])
        self.assertTrue(sources[0]["factEvidence"])
        self.assertEqual(product_fact_context({"sources": sources, "contextSourceIds": []}, "pixel 9a expected specs leaks", "Pixel 9a"), "")
        self.assertEqual(product_fact_context({"sources": [_source("K2", "t", "x")], "contextSourceIds": []}, "pixel 9a specs", "Pixel 9a"), "")


class PlanTests(unittest.TestCase):
    def kind(self, text, history=0, **analysis):
        return response_plan(text, {"category": "factual", **analysis}, history)

    def test_detail_requests_are_not_planned_as_simple_questions(self):
        for text in ["give long and proper info about black holes not so short", "tell me everything about the french revolution",
                     "give me a detailed answer on how vaccines work", "tell me more about the roman empire"]:
            plan = self.kind(text)
            self.assertIn(plan["kind"], {"detailed", "explanation"}, text)
            self.assertEqual(plan["detail"], "detailed", text)
            self.assertNotIn("one to three sentences", plan["guidance"], text)
        self.assertTrue(detail_requested("give detailed long info not so short"))
        self.assertFalse(detail_requested("What's the capital of Australia?"))

    def test_spec_requests_get_a_spec_list(self):
        for text in ["pixel 9a specs", "what are the specifications of the galaxy s25 ultra", "tell me all its specs in detailed way"]:
            self.assertEqual(self.kind(text, research_evidence=True)["kind"], "specs", text)

    def test_detail_follow_up_keeps_its_kind_and_asks_for_length(self):
        plan = self.kind("explain it in more detail", history=1)
        self.assertEqual(plan["kind"], "follow_up")
        self.assertEqual(plan["detail"], "detailed")
        self.assertIn("long, complete answer", plan["guidance"])
        self.assertEqual(self.kind("Explain the second one in more detail.", history=1)["kind"], "follow_up")

    def test_product_questions_without_web_evidence_are_honest(self):
        for text in ["is the oneplus 15 launched", "what is the latest oppo phone", "when is the galaxy s26 coming"]:
            plan = self.kind(text)
            self.assertEqual(plan["kind"], "product_outlook", text)
            self.assertIn("offer to search the web", plan["guidance"])
            self.assertIn("never say the product does not exist", plan["guidance"])
        self.assertIn("may be outdated", self.kind("pixel 9a specs")["guidance"])
        self.assertNotEqual(self.kind("is the oneplus 15 launched", research_evidence=True)["kind"], "product_outlook")
        self.assertNotIn("may be outdated", self.kind("pixel 9a specs", research_evidence=True)["guidance"])

    def test_ordinary_questions_are_unchanged(self):
        self.assertEqual(self.kind("What's the capital of Australia?")["kind"], "factual")
        self.assertEqual(self.kind("Explain how a hash map handles collisions.")["kind"], "explanation")
        self.assertEqual(self.kind("thanks")["kind"], "casual")

    def test_detailed_budget_sits_between_normal_and_writing(self):
        tokens = lambda category: calculate_dynamic_context_budget(category=category, prompt_text="q", system_text="s")[0]
        self.assertEqual((tokens("factual"), tokens("detailed"), tokens("writing")), (800, 1000, 1200))


class Client:
    calls = []

    def __init__(self, grant, *a, **k):
        self.grant = grant; self.requests = 0

    def check(self):
        self.grant.require()

    def fetch(self, url, **kwargs):
        self.grant.require(); self.requests += 1; Client.calls.append(url)
        body = (b"<html><title>Zircon X9 handbook</title><article><h1>Zircon X9</h1><p>The Zircon X9 survey drone flies for forty minutes "
                b"on one charge and carries a two kilogram payload. Its range is twelve kilometres in calm weather.</p></article></html>")
        return {"url": url, "headers": {"content-type": "text/html"}, "body": body, "sha256": hashlib.sha256(body).hexdigest()}


class PrepareTests(unittest.TestCase):
    def setUp(self):
        from workspace_services import LocalWorkspace, migrate_database
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup); root = Path(self.tmp.name)
        self.con = sqlite3.connect(root / "offline_gpt.sqlite3", check_same_thread=False); self.addCleanup(self.con.close)
        migrate_database(self.con, root); self.ws = LocalWorkspace(self.con, threading.RLock(), root); Client.calls = []

    def engine(self, mode="hybrid"):
        return IntelligenceEngine(self.ws, {"intelligence_mode": mode}, client_factory=Client)

    def first(self):
        query = "Read https://example.org/zircon about the Zircon X9"
        return self.engine().prepare(query, chat="c1", grant=NetworkGrant.issue("t", query))

    def test_packet_records_the_request_and_subject(self):
        query = "Read https://example.org/zircon and tell me all Zircon X9 specs"
        packet = self.engine().prepare(query, chat="c1", grant=NetworkGrant.issue("t", query), request="tell me all its specs", subject="Zircon X9")
        self.assertEqual(packet["requestDigest"], hashlib.sha256(b"tell me all its specs").hexdigest())
        self.assertEqual(packet["subject"], "Zircon X9")
        self.assertIn("refers to Zircon X9", packet["context"])
        self.assertEqual(self.first()["requestDigest"], hashlib.sha256(b"Read https://example.org/zircon about the Zircon X9").hexdigest())

    def test_earlier_evidence_is_reused_only_for_the_same_subject(self):
        self.first()
        same = self.engine().prepare("explain Zircon X9 battery care", chat="c1", request="explain its battery care", subject="Zircon X9")
        self.assertTrue(same.get("cachedConversationEvidence"))
        other = self.engine().prepare("explain Basalt M2 battery care", chat="c1", request="explain its battery care", subject="Basalt M2")
        self.assertFalse(other.get("cachedConversationEvidence"))
        self.assertEqual(len(Client.calls), 1)  # neither follow-up used the network
        # Owner 2026-12-02: a product question ("what is Zircon X9 range") searches afresh in Automatic, as online
        # assistants do, instead of reusing the earlier pages.
        self.assertTrue(needs_web("what is Zircon X9 range", "hybrid"))

    def test_carry_over_needs_a_grant_and_never_runs_offline(self):
        with self.assertRaises(PermissionError):
            self.engine().prepare("more details about Zircon X9", chat="c1", force_web=True)
        with self.assertRaises(PermissionError):  # the grant is for the exact text searched
            self.engine().prepare("more details about Zircon X9", chat="c1", force_web=True, grant=NetworkGrant.issue("t", "something else"))
        offline = self.engine("offline").prepare("more details about Zircon X9", chat="c1", force_web=True)
        self.assertEqual(offline["counts"]["fetched"], 0)
        self.assertEqual(Client.calls, [])


if __name__ == "__main__":
    unittest.main()
