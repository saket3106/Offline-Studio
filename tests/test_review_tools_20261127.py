import json
import tempfile
import unittest
from pathlib import Path

from code_engine import SafeCodeRunner
from logic_engine import solve_structured_planning
from math_engine import extract_and_evaluate_math
from router import get_relevant_tools
from tool_registry import CapabilityRegistry, ExecutionContext, FileSearchTool, PermissionBroker, ToolRegistry
from validators import HallucinationWordingValidator, LogicValidator


def run(code):
    return SafeCodeRunner(enabled=True, timeout_seconds=2.0).run(code)


class FileSearchFailClosedTests(unittest.TestCase):
    def test_no_root_is_unavailable_and_does_not_scan_cwd(self):
        out = FileSearchTool().execute(pattern="*")
        self.assertIn("unavailable", out)
        self.assertNotIn("Found", out)
        self.assertIsNone(FileSearchTool().allowed_root)

    def test_default_registry_has_no_root_and_traversal_still_flagged(self):
        reg = ToolRegistry()
        self.assertIn("unavailable", reg.execute_tool_call("file_search", {"pattern": "*"}))
        self.assertIn("Security error", reg.execute_tool_call("file_search", {"pattern": "*", "subfolder": "../../Windows"}))

    def test_explicit_root_works(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "note.txt").write_text("x")
            out = ToolRegistry(file_search_root=d).execute_tool_call("file_search", {"pattern": "*.txt"})
            self.assertIn("note.txt", out)

    def test_router_does_not_route_without_root(self):
        analysis = {"route_target": "TOOL", "category": "tool_required", "prompt": "search my files"}
        self.assertNotIn("file_search", get_relevant_tools(analysis, "search my files") or [])
        self.assertIn("file_search", get_relevant_tools(analysis, "search my files", file_search_root=True))
        agent = {"wants_agent": True, "route_target": "DIRECT", "category": "normal"}
        self.assertNotIn("file_search", get_relevant_tools(agent, "x") or [])

    def test_capability_unavailable_without_state(self):
        reg = CapabilityRegistry.build(ToolRegistry(), agent=False, assistant=False, specialists=False)
        self.assertNotIn("chat.file_search", reg.discover("chat", {}, ["file_search"]).ids)
        self.assertIn("chat.file_search", reg.discover("chat", {"file_search_root": True}, ["file_search"]).ids)


class CalculatorAndBrokerTests(unittest.TestCase):
    def test_min_max_round_commas(self):
        reg = ToolRegistry()
        self.assertEqual(reg.execute_tool_call("calculator", {"expression": "min(10, 20)"}), "Result: 10")
        self.assertEqual(reg.execute_tool_call("calculator", {"expression": "max(3, 9) + 1"}), "Result: 10")
        self.assertEqual(reg.execute_tool_call("calculator", {"expression": "round(3.1415, 2)"}), "Result: 3.14")
        self.assertIn("2005", reg.execute_tool_call("calculator", {"expression": "1,000 + 1,005"}))

    def test_broker_user_request(self):
        reg = CapabilityRegistry.build(ToolRegistry(), agent=False, assistant=False, specialists=False)
        spec = reg.get("chat.reminder_create")
        broker = PermissionBroker()
        self.assertEqual(broker.decide(spec, {}, ExecutionContext("chat", frozenset(), state={}))[0], "approval_required")
        ctx = ExecutionContext("chat", frozenset(), state={"reminder_allowed": False})
        self.assertEqual(broker.decide(spec, {}, ctx)[0], "approval_required")
        ctx = ExecutionContext("chat", frozenset(), state={"reminder_allowed": True})
        self.assertEqual(broker.decide(spec, {}, ctx)[0], "allow")
        ctx = ExecutionContext("chat", frozenset(), user_requested=frozenset({spec.id}))
        self.assertEqual(broker.decide(spec, {}, ctx)[0], "allow")


class SandboxCapTests(unittest.TestCase):
    def test_huge_ranges_rejected_before_allocation(self):
        for code in ("print(list(range(10**10)))", "print(sum(range(10**12)))", "x = range(0, 10**9, 1)",
                     "print(len(range(5000)))", "print(sorted(range(10**7)))", "print(list(enumerate(range(10**9))))",
                     "print(list(zip(range(10**9), range(3))))", "print(range(10**100))"):
            with self.subTest(code=code):
                res = run(code)
                self.assertFalse(res.success)
                self.assertIn("limit", res.error_message.lower())

    def test_small_ranges_still_work(self):
        self.assertEqual(run("print(sum(range(10)))").stdout.strip(), "45")
        self.assertEqual(run("print(list(range(1, 10, 3)))").stdout.strip(), "[1, 4, 7]")

    def test_slices(self):
        res = run("x = [1, 2, 3, 4, 5]\nprint(x[1:3])\nprint(x[:2])\nprint(x[::2])\nprint('hello'[1:])")
        self.assertTrue(res.success, res.error_message)
        self.assertEqual(res.stdout.split("\n")[:4], ["[2, 3]", "[1, 2]", "[1, 3, 5]", "ello"])


class MathLogicValidatorTests(unittest.TestCase):
    def kind(self, text):
        return (extract_and_evaluate_math(text) or {}).get("type")

    def test_percentage_sequence_still_works(self):
        self.assertEqual(self.kind("Start with 100 + 10% - 10%"), "percentage_sequence")
        self.assertEqual(self.kind("A price of 200 -20% +5% rises"), "percentage_sequence")

    def test_percentage_sequence_does_not_hijack(self):
        self.assertNotEqual(self.kind("What is 2 * 100 - 20 + 5?"), "percentage_sequence")
        self.assertNotEqual(self.kind("100 - 20 + 5"), "percentage_sequence")
        self.assertNotEqual(self.kind("The meeting is on 12-05-2026"), "percentage_sequence")

    def test_planning_normalises_units(self):
        res = solve_structured_planning("Task A takes 30 minutes. Task B takes 2 hours and starts after A.")
        self.assertEqual(res["unit"], "minutes")
        self.assertEqual(res["total_finish"], 150)
        res = solve_structured_planning("Task A takes 2 hours. Task B takes 3 hours and starts after A.")
        self.assertEqual((res["unit"], res["total_finish"]), ("hours", 5))

    def test_logic_validator_or_is_word_boundary(self):
        v = LogicValidator()
        ctx = {"logic_info": {"status": "underdetermined"}}
        self.assertFalse(v.validate("The answer is correct for the world, a certain thing.", ctx).valid)
        self.assertTrue(v.validate("It could be A or B.", ctx).valid)
        self.assertTrue(v.validate("There are multiple solutions.", ctx).valid)

    def test_hallucination_wording_dotted_ids(self):
        v = HallucinationWordingValidator()
        text = "1.A Fine answer.\n1.B No verifiable evidence exists for this.\n2. Fine."
        ctx = {"factual_grounding_state": "MIXED", "unsupported_task_ids": ["1.B"]}
        self.assertFalse(v.validate(text, ctx).valid)
        ctx = {"factual_grounding_state": "MIXED", "unsupported_task_ids": ["1.A"]}
        self.assertTrue(v.validate(text, ctx).valid)
        ctx = {"factual_grounding_state": "MIXED", "unsupported_task_ids": [2]}
        self.assertTrue(v.validate(text, ctx).valid)


class ToolCallParsingTests(unittest.TestCase):
    def test_nested_braces_in_fallbacks(self):
        reg = ToolRegistry()
        args = {"code": "d = {'a': {'b': 1}}\nprint(d)"}
        harmony = "<|call|>python_runner" + json.dumps(args) + "<|return|>"
        self.assertEqual(reg.parse_tool_calls(harmony)[0]["arguments"]["code"], args["code"])
        fenced = "```json\n" + json.dumps({"name": "python_runner", "arguments": args}) + "\n```"
        self.assertEqual(reg.parse_tool_calls(fenced)[0]["arguments"]["code"], args["code"])
        tagged = "<tool_call>python_runner" + json.dumps(args) + "</tool_call>"
        self.assertEqual(reg.parse_tool_calls(tagged)[0]["arguments"]["code"], args["code"])


if __name__ == "__main__":
    unittest.main()
