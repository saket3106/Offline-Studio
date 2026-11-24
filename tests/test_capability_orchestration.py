"""Unified capability registry, discovery, shared dispatcher, permission broker and adapters (UNIT-TESTED).

Fictional data only; no model, network, audio, app launch or clipboard access. PC actions use a fake control."""
import os
import re
import threading
import time
import unittest

import agent_mcp
import integrated_runtime
from tool_registry import (APPROVALS, PERMISSIONS, RESULT_STATUSES, AgentToolAdapter, AssistantActionAdapter,
                           CapabilityDispatcher, CapabilityRegistry, CapabilitySpec, ExecutionContext, ToolRegistry,
                           argument_digest, envelope, legacy_status, model_content, spec_problems)

SOURCE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class FakeTool:
    def __init__(self, name, risk, fn):
        self.name, self.risk, self.summary, self.params, self.fn = name, risk, "Fictional action " + name, {"name": "target"}, fn


class FakeControl:
    """Stands in for PCControl: records calls, touches nothing on the PC."""

    def __init__(self):
        self.calls = []
        self.tools = {"open_app": FakeTool("open_app", "low", None), "lock_pc": FakeTool("lock_pc", "confirm", None),
                      "list_windows": FakeTool("list_windows", "low", None)}

    def run(self, name, args=None):
        self.calls.append((name, dict(args or {})))
        return {"ok": True, "message": f"did {name}"}


class SlowAdapter:
    def __init__(self, seconds):
        self.seconds = seconds

    def validate(self, spec, arguments):
        return dict(arguments), None

    def execute(self, spec, arguments, context):
        time.sleep(self.seconds)
        return "late"

    def normalize(self, spec, raw):
        return {"status": "success", "content": str(raw)}


class RaisingAdapter(SlowAdapter):
    def execute(self, spec, arguments, context):
        raise OSError("disk unplugged")


def chat_registry(memory=None, documents=None, reminder=None):
    return CapabilityRegistry.build(ToolRegistry(memory, documents, reminder), agent=False, assistant=False, specialists=False)


class RegistryContractTests(unittest.TestCase):
    def test_full_registry_comes_from_existing_catalogs_without_duplicates(self):
        registry = CapabilityRegistry.build(assistant_control=FakeControl())
        ids = [spec.id for spec in registry.specs()]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual({s.name for s in registry.specs("chat")}, {t["name"] for t in ToolRegistry().describe_tools()})
        self.assertEqual({s.name for s in registry.specs("agent")}, set(agent_mcp.capability_catalog({"visionAvailable": True})))
        self.assertEqual({s.name for s in registry.specs("assistant")}, {"open_app", "lock_pc", "list_windows", "power_mode", "email", "weather_forecast"})
        self.assertEqual(len(registry.specs("specialist")), 5)
        for spec in registry.specs():
            self.assertEqual(spec_problems(spec), [], spec.id)
            self.assertIn(spec.permission, PERMISSIONS)
            self.assertIn(spec.approval, APPROVALS)

    def test_invalid_and_duplicate_metadata_is_rejected(self):
        good = chat_registry().get("chat.calculator")
        with self.assertRaises(ValueError):
            CapabilityRegistry([good, good])
        bad = CapabilitySpec("chat.Bad-Name", "x", "chat", "c", "too short", {"type": "string"}, "b", permission="execute")
        problems = spec_problems(bad)
        self.assertTrue(any("id must" in p for p in problems))
        self.assertTrue(any("object schema" in p for p in problems))
        self.assertTrue(any("approval rule" in p for p in problems))
        with self.assertRaises(ValueError):
            CapabilityRegistry([bad])

    def test_agent_execution_tools_are_marked_high_risk_exact_approval_and_not_a_sandbox(self):
        registry = CapabilityRegistry.build(assistant=False, specialists=False)
        tests = registry.get("agent.run_python_tests")
        self.assertEqual((tests.permission, tests.risk, tests.approval), ("execute", "high", "exact_arguments"))
        self.assertIn("NOT a security sandbox", tests.limitation)
        self.assertEqual(registry.get("agent.read_local_file").permission, "read")
        for name in agent_mcp.WRITE_TOOLS & set(agent_mcp.TOOL_FIELDS):
            self.assertNotEqual(registry.get("agent." + name).approval, "none", name)

    def test_assistant_confirm_actions_need_exact_arguments(self):
        registry = CapabilityRegistry.build(agent=False, specialists=False, assistant_control=FakeControl())
        self.assertEqual(registry.get("assistant.lock_pc").approval, "exact_arguments")
        self.assertEqual(registry.get("assistant.open_app").approval, "user_request")
        self.assertEqual(registry.get("assistant.list_windows").permission, "read")
        self.assertEqual(registry.get("assistant.email").approval, "exact_arguments")

    def test_runtime_tool_schemas_come_from_the_registry_and_match_the_chat_registry(self):
        integrated_runtime._CACHED_LOCAL_TOOL_SCHEMAS = None
        schemas = integrated_runtime._local_tool_schemas(None)
        legacy = [{"type": "function", "function": {"name": t["name"], "description": t["description"], "parameters": t["parameters"]}}
                  for t in ToolRegistry().describe_tools()]
        self.assertEqual(schemas, legacy)
        self.assertEqual(integrated_runtime._local_tool_schemas([]), [])
        self.assertEqual([s["function"]["name"] for s in integrated_runtime._local_tool_schemas(["calculator"])], ["calculator"])


class DiscoveryTests(unittest.TestCase):
    def test_unavailable_and_irrelevant_capabilities_are_hidden_with_reasons(self):
        registry = chat_registry(memory=lambda **a: "{}")
        found = registry.discover("chat", {"memory_search": True}, ["calculator", "memory_search", "document_search"])
        self.assertEqual(sorted(found.names), ["calculator", "memory_search"])
        self.assertIn("workspace", found.excluded["chat.document_search"])
        self.assertEqual(found.excluded["chat.datetime"], "not relevant to this request")

    def test_specialists_and_agent_tools_never_reach_ordinary_chat(self):
        registry = CapabilityRegistry.build(assistant_control=FakeControl())
        found = registry.discover("chat", {"memory_search": True, "workspace": True, "reminder_allowed": True})
        self.assertTrue(all(spec.mode == "chat" for spec in found.exposed))
        self.assertNotIn("run_command", found.names)
        specialist = registry.discover("specialist", {"image_generation": True, "vision": True})
        self.assertEqual(specialist.exposed, [])
        self.assertIn("own workflow", specialist.excluded["specialist.image_generation"])

    def test_models_without_structured_calls_get_no_tools(self):
        found = chat_registry().discover("chat", {"memory_search": True, "workspace": True, "reminder_allowed": True}, None,
                                         structured_tools=False)
        self.assertEqual(found.exposed, [])
        self.assertTrue(all("structured" in why for why in found.excluded.values()))

    def test_summary_reports_availability_and_callability(self):
        rows = {r["id"]: r for r in CapabilityRegistry.build(assistant_control=FakeControl()).summary({"vision": False})}
        self.assertFalse(rows["specialist.vision"]["available"])
        self.assertFalse(rows["specialist.vision"]["model_callable"])
        self.assertTrue(rows["chat.calculator"]["model_callable"])


class DispatcherTests(unittest.TestCase):
    def setUp(self):
        self.memory_calls = []

        def memory(**args):
            self.memory_calls.append(args)
            return {"status": "ok", "total": 9, "returned": 1, "coverageComplete": False,
                    "sources": [{"id": 7, "date": "2026-11-01", "excerpt": "fictional garden note"}]}
        self.registry = chat_registry(memory=memory)
        self.dispatcher = CapabilityDispatcher(self.registry)
        self.state = {"memory_search": True}
        self.ctx = ExecutionContext("chat", self.registry.discover("chat", self.state, ["calculator", "memory_search"]).ids,
                                    state=self.state, turn_id="turn-1")

    def test_success_envelope_and_legacy_values(self):
        result = self.dispatcher.execute("calculator", {"expression": "12*(3+4)"}, self.ctx)
        self.assertEqual(result["status"], "success")
        self.assertIn("84", model_content(result))
        self.assertEqual(legacy_status(result), "succeeded")
        self.assertTrue(re.fullmatch(r"[0-9a-f]{32}", result["execution_id"]))
        self.assertEqual(set(result), {"execution_id", "capability_id", "status", "content", "structured_data", "artifacts",
                                       "sources", "warnings", "error", "verification", "duration_ms"})

    def test_partial_memory_result_keeps_sources_and_warning(self):
        result = self.dispatcher.execute("memory_search", {"query": "garden plan"}, self.ctx)
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["sources"][0]["id"], 7)
        self.assertNotIn("excerpt", result["sources"][0])
        self.assertTrue(result["warnings"])
        self.assertEqual(legacy_status(result), "succeeded")

    def test_every_refusal_is_an_explicit_error_for_the_model(self):
        cases = [("no_such_tool", {}, "invalid_arguments"), ("datetime", {}, "denied"),
                 ("calculator", {}, "invalid_arguments"), ("calculator", {"expression": "1", "x": 2}, "invalid_arguments")]
        for name, args, status in cases:
            result = self.dispatcher.execute(name, args, self.ctx)
            self.assertEqual(result["status"], status, name)
            self.assertTrue(model_content(result).startswith("Error"), name)
            self.assertEqual(legacy_status(result), "failed")
        self.assertEqual(self.dispatcher.execute("datetime", {}, self.ctx)["error"]["code"], "NOT_IN_CATALOG")

    def test_unavailable_at_execution_time_even_if_offered_earlier(self):
        self.state["memory_search"] = False
        result = self.dispatcher.execute("memory_search", {"query": "x"}, self.ctx)
        self.assertEqual(result["status"], "unavailable")
        self.assertEqual(self.memory_calls, [])

    def test_cancel_and_deadline_stop_before_execution(self):
        self.ctx.cancel = threading.Event()
        self.ctx.cancel.set()
        self.assertEqual(self.dispatcher.execute("memory_search", {"query": "x"}, self.ctx)["status"], "cancelled")
        self.ctx.cancel.clear()
        self.ctx.deadline = time.monotonic() - 1
        self.assertEqual(self.dispatcher.execute("memory_search", {"query": "x"}, self.ctx)["status"], "timeout")
        self.assertEqual(self.memory_calls, [])

    def test_slow_thread_safe_tool_times_out_and_backend_errors_are_failures(self):
        spec = CapabilitySpec("chat.slow_probe", "slow_probe", "chat", "test", "Fictional slow probe tool.",
                              {"type": "object", "properties": {}}, "test", permission="none", timeout_seconds=0.05, thread_safe=True)
        boom = CapabilitySpec("chat.boom_probe", "boom_probe", "chat", "test", "Fictional failing probe tool.",
                              {"type": "object", "properties": {}}, "test", permission="none", thread_safe=True)
        registry = CapabilityRegistry([spec, boom], {spec.id: SlowAdapter(0.5), boom.id: RaisingAdapter(0)})
        ctx = ExecutionContext("chat", frozenset({spec.id, boom.id}))
        started = time.monotonic()
        self.assertEqual(CapabilityDispatcher(registry).execute("slow_probe", {}, ctx)["status"], "timeout")
        self.assertLess(time.monotonic() - started, 0.4)
        failed = CapabilityDispatcher(registry).execute("boom_probe", {}, ctx)
        self.assertEqual((failed["status"], failed["error"]["code"]), ("failed", "BACKEND_FAILURE"))
        self.assertTrue(model_content(failed).startswith("Error"))

    def test_trace_records_keys_never_values(self):
        self.dispatcher.execute("memory_search", {"query": "secret fictional diary"}, self.ctx)
        event = self.ctx.trace[-1]
        self.assertEqual(event["argument_keys"], ["query"])
        self.assertNotIn("secret", repr(self.ctx.trace))
        self.assertEqual((event["turn_id"], event["capability_id"]), ("turn-1", "chat.memory_search"))

    def test_unknown_status_is_impossible(self):
        with self.assertRaises(ValueError):
            envelope("chat.calculator", "ok")
        self.assertEqual(len(RESULT_STATUSES), 10)


class PermissionTests(unittest.TestCase):
    def setUp(self):
        self.control = FakeControl()
        self.registry = CapabilityRegistry.build(agent=False, specialists=False, assistant_control=self.control)
        for spec in self.registry.specs("assistant"):
            if spec.name in self.control.tools:
                self.registry.attach(spec.id, AssistantActionAdapter(self.control))
        self.clock = [100.0]
        self.dispatcher = CapabilityDispatcher(self.registry, clock=lambda: self.clock[0])
        self.ctx = ExecutionContext("assistant", frozenset(s.id for s in self.registry.specs("assistant")))

    def test_confirm_action_needs_exact_one_use_approval(self):
        args = {}
        first = self.dispatcher.execute("lock_pc", args, self.ctx)
        self.assertEqual(first["status"], "approval_required")
        self.assertEqual(first["structured_data"]["argument_digest"], argument_digest("assistant.lock_pc", args))
        self.assertEqual(self.control.calls, [])
        self.ctx.approve("assistant.lock_pc", args, clock=lambda: self.clock[0])
        self.assertEqual(self.dispatcher.execute("lock_pc", args, self.ctx)["status"], "success")
        self.assertEqual(self.dispatcher.execute("lock_pc", args, self.ctx)["status"], "approval_required")
        self.assertEqual(len(self.control.calls), 1)

    def test_approval_for_other_arguments_or_expired_does_not_authorize(self):
        email = self.registry.get("assistant.email")
        self.registry.attach(email.id, AssistantActionAdapter(self.control))
        self.ctx.approve(email.id, {"request": "note to Asha Fictional"}, clock=lambda: self.clock[0])
        self.assertEqual(self.dispatcher.execute("email", {"request": "note to someone else"}, self.ctx)["status"], "approval_required")
        self.clock[0] += 1000
        self.assertEqual(self.dispatcher.execute("email", {"request": "note to Asha Fictional"}, self.ctx)["status"], "approval_required")
        self.assertEqual(self.control.calls, [])

    def test_user_request_actions_run_only_when_the_request_asked(self):
        self.assertEqual(self.dispatcher.execute("open_app", {"name": "notepad"}, self.ctx)["status"], "approval_required")
        self.ctx.user_requested = frozenset({"assistant.open_app"})
        self.assertEqual(self.dispatcher.execute("open_app", {"name": "notepad"}, self.ctx)["status"], "success")
        self.assertEqual(self.dispatcher.execute("list_windows", {}, self.ctx)["status"], "success")

    def test_chat_cannot_reach_execute_or_cross_mode_capabilities(self):
        registry = CapabilityRegistry.build(assistant=False, specialists=False)
        registry.attach("agent.run_command", AgentToolAdapter(lambda name, args: {"ok": True}))
        ctx = ExecutionContext("chat", frozenset({"agent.run_command"}))
        result = CapabilityDispatcher(registry).execute(None, {"command": "dir"}, ctx, capability_id="agent.run_command")
        self.assertEqual(result["status"], "denied")


class AgentAdapterTests(unittest.TestCase):
    def test_validation_matches_agent_mcp_contract(self):
        calls = []
        registry = CapabilityRegistry.build(assistant=False, specialists=False)
        registry.attach("agent.read_local_file", AgentToolAdapter(lambda name, args: calls.append((name, args)) or {"content": "ok"}))
        ctx = ExecutionContext("agent", frozenset({"agent.read_local_file"}), state={"agent_workspace": True})
        bad = CapabilityDispatcher(registry).execute("read_local_file", {"wrong": 1}, ctx)
        self.assertEqual(bad["status"], "invalid_arguments")
        with self.assertRaises(agent_mcp.ToolContractError):
            agent_mcp.validate_arguments("read_local_file", {"wrong": 1})
        fields = {k: "notes.txt" for k in agent_mcp.TOOL_FIELDS["read_local_file"]}
        good = CapabilityDispatcher(registry).execute("read_local_file", fields, ctx)
        self.assertEqual(good["status"], "success")
        self.assertEqual(len(calls), 1)

    def test_agent_tool_error_payload_is_a_failure(self):
        registry = CapabilityRegistry.build(assistant=False, specialists=False)
        registry.attach("agent.read_local_file", AgentToolAdapter(lambda name, args: {"error": "outside workspace"}))
        ctx = ExecutionContext("agent", frozenset({"agent.read_local_file"}), state={"agent_workspace": True})
        fields = {k: "x" for k in agent_mcp.TOOL_FIELDS["read_local_file"]}
        self.assertEqual(CapabilityDispatcher(registry).execute("read_local_file", fields, ctx)["status"], "failed")


class AgentResultBoundaryTests(unittest.TestCase):
    def test_agent_outcomes_map_to_shared_statuses(self):
        from tool_registry import agent_result_envelope
        self.assertEqual(agent_result_envelope("read_local_file", {"content": "x"}, 3.0)["status"], "success")
        self.assertEqual(agent_result_envelope("read_local_file", {"error": "", "completed": False})["status"], "failed")
        self.assertEqual(agent_result_envelope("write_local_file", {"error": "You declined this step, so it was not run."})["status"], "denied")
        self.assertEqual(agent_result_envelope("write_local_file", {"ok": True, "path": "a.txt"})["artifacts"], ["a.txt"])
        record = agent_result_envelope("Bad Tool!", {"result": 1})
        self.assertEqual(record["capability_id"], "agent.unregistered")
        self.assertEqual(record["content"], "")  # the boundary record never copies file contents

    def test_agent_loop_records_the_shared_envelope(self):
        with open(os.path.join(SOURCE, "agent_runtime.py"), encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn("shared=agent_result_envelope(tool,value,duration_ms)", text)
        self.assertIn("result_status=shared['status']", text)


class ChatWiringTests(unittest.TestCase):
    """Source-level checks that the chat loop uses the shared dispatcher (the live path is exercised in the app)."""

    @classmethod
    def setUpClass(cls):
        with open(os.path.join(SOURCE, "app.py"), encoding="utf-8") as handle:
            cls.app = handle.read()

    def test_chat_loop_executes_through_the_dispatcher(self):
        self.assertIn("capability_dispatcher.execute(name, arguments, capability_context)", self.app)
        self.assertNotIn("tool_registry.execute_tool_call(name, arguments)", self.app)
        self.assertIn("capability_registry.discover('chat',capability_state,relevant_tools)", self.app)
        self.assertIn("capability_context.catalog=capability_registry.discover('chat',capability_state,allowed).ids", self.app)

    def test_metrics_carry_trace_and_exclusions(self):
        self.assertIn("'orchestration_trace': list(self.analysis.get('orchestration_trace') or [])", self.app)
        self.assertIn("resultStatus=capability_result['status']", self.app)


if __name__ == "__main__":
    unittest.main()


class AssistantDispatcherTests(unittest.TestCase):
    """The Assistant run loop executes every step through the shared dispatcher (fake PC, nothing is launched)."""

    def make(self):
        try:
            from tests import test_assistant_agent as helpers
        except ImportError:
            import test_assistant_agent as helpers
        self.case = helpers.AgentRuns("test_low_risk_runs_immediately")
        agent = self.case.make()
        return agent

    def test_low_risk_step_is_dispatched_and_traced(self):
        agent = self.make()
        run = self.case.wait(agent, agent.start("volume up")["id"], ("done",))
        self.assertEqual(run["steps"][0]["status"], "done")
        self.assertEqual([(e["capability_id"], e["status"]) for e in agent.traces], [("assistant.volume", "success")])
        self.assertNotIn("up", repr([e["argument_keys"] for e in agent.traces if e["argument_keys"] != ["change"]]))

    def test_confirm_step_runs_only_after_allow_with_exact_approval(self):
        agent = self.make()
        run = self.case.wait(agent, agent.start("I feel like playing spotify")["id"], ("awaiting",))
        self.assertEqual(agent.traces, [])
        self.assertEqual(self.case.power.applied, [])
        agent.decide(run["id"], 0, True)
        self.case.wait(agent, run["id"], ("done",))
        self.assertEqual(self.case.power.applied, ["gaming"])
        self.assertEqual(agent.traces[0]["capability_id"], "assistant.power_mode")
        self.assertEqual(agent.traces[0]["status"], "success")

    def test_confirm_tool_without_allow_is_refused_by_the_broker(self):
        agent = self.make()
        step = {"tool": "power_mode", "args": {"mode": "gaming"}}
        with self.assertRaises(RuntimeError) as raised:
            agent._dispatch(step, agent._context([step], "test"))
        self.assertIn("approval", str(raised.exception))
        self.assertEqual(self.case.power.applied, [])
        self.assertEqual(agent.traces[-1]["status"], "approval_required")

    def test_quick_buttons_go_through_the_dispatcher(self):
        agent = self.make()
        self.assertTrue(agent.quick("volume", {"change": "up", "junk": "dropped"}).get("executionId"))
        self.assertEqual(agent.traces[-1]["capability_id"], "assistant.volume")
        self.assertFalse(agent.quick("lock_pc").get("ok", True))


class ToolUseAndSpeedTests(unittest.TestCase):
    def test_word_problems_and_explicit_tool_requests(self):
        from intelligence import numeric_word_problem, requested_tools
        self.assertTrue(numeric_word_problem("A pump moves 18 litres a minute. How long for 540 litres?"))
        for text in ("Which is heavier, 2 kg of iron or 2 kg of wool?", "What is the weather in Pune today at 5 pm?",
                     "Write an essay of 300 words about 2 rivers", "Explain why 0.1 + 0.2 is not 0.3"):
            self.assertFalse(numeric_word_problem(text), text)
        self.assertEqual(requested_tools("Use the calculator to work out 5*6"), {"calculator"})
        self.assertEqual(requested_tools("Using Python, write a sorting script"), set())
        self.assertEqual(requested_tools("use the python runner tool on this"), {"python_runner"})

    def test_required_tool_choice_reaches_the_runtime_payload(self):
        from tool_registry import RequiredTools
        self.assertTrue(getattr(RequiredTools(["calculator"]), "required", False))
        self.assertFalse(getattr(["calculator"], "required", False))
        with open(os.path.join(SOURCE, "integrated_runtime.py"), encoding="utf-8") as handle:
            runtime = handle.read()
        self.assertEqual(runtime.count('"required" if getattr(allowed_tools, "required", False) else "auto"'), 2)
        self.assertIn('payload["tool_choice"] = "auto"; diagnostics["tool_choice_fallback"] = True', runtime)
        with open(os.path.join(SOURCE, "app.py"), encoding="utf-8") as handle:
            app = handle.read()
        self.assertIn("allowed=RequiredTools(allowed)", app)
        self.assertIn("analysis['calculator_first']=True", app)
        self.assertIn("profile['mode'] in ('deep','standard')", app)
        self.assertIn("round_messages,progress=stream_progress", app)
        self.assertIn("tool now, before writing any answer", app)

    def test_instruction_echo_is_removed(self):
        from intelligence_engine import strip_instruction_echo
        self.assertEqual(strip_instruction_echo("Holi falls on 22 March 2027, according to the most supported source [K2]."),
                         "Holi falls on 22 March 2027 [K2].")
        self.assertEqual(strip_instruction_echo("It is on 8 November (the most-supported one) [K1]."), "It is on 8 November [K1].")
        self.assertEqual(strip_instruction_echo("Well supported sources agree."), "Well supported sources agree.")
