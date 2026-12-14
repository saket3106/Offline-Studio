"""Local API tool calling (owner 2026-12-14, super-app suite 9): the client's tools are described to the model, the
model's JSON is checked against each tool's schema (one repair pass), and the call is returned for the client to run."""
import http.client
import json
import threading
import unittest

import local_api
from local_api import LocalApi, call_schema, parse_tool_reply, tool_messages

WEATHER = {"type": "function", "function": {"name": "get_weather", "description": "Weather for a city",
                                            "parameters": {"type": "object", "properties": {
                                                "city": {"type": "string"}, "days": {"type": "integer"},
                                                "unit": {"type": "string", "enum": ["c", "f"]}},
                                                "required": ["city"], "additionalProperties": False}}}
SEARCH = {"type": "function", "function": {"name": "search", "parameters": {"type": "object", "properties": {"q": {"type": "string"}}, "required": ["q"]}}}
SPECS = [{"name": "get_weather", "description": "", "parameters": WEATHER["function"]["parameters"]},
         {"name": "search", "description": "", "parameters": SEARCH["function"]["parameters"]}]


class ScriptedModel:
    """Replies with the next scripted text; records what it was sent."""
    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []

    def answer(self, messages, on_token, cancel_event, max_tokens=2048, temperature=0.6, top_p=None, response_schema=None):
        self.calls.append({"messages": messages, "response_schema": response_schema})
        text = self.replies.pop(0) if self.replies else "done"
        on_token(text)
        return {"text": text, "prompt_tokens": 10, "completion_tokens": 3, "finish": "stop"}

    def model(self):
        return {"id": "Qwen3.5-9B", "loaded": True, "architecture": "qwen35", "context": 16384}


class ReadingToolCalls(unittest.TestCase):
    def test_the_shapes_small_models_write_are_all_understood(self):
        for text in ('{"tool_calls": [{"name": "get_weather", "arguments": {"city": "Pune"}}]}',
                     '```json\n{"name": "get_weather", "arguments": {"city": "Pune"}}\n```',
                     '<tool_call>\n{"name": "get_weather", "arguments": {"city": "Pune"}}\n</tool_call>',
                     '[{"name": "get_weather", "parameters": {"city": "Pune"}}]',
                     '{"tool_calls": [{"function": {"name": "get_weather", "arguments": "{\\"city\\": \\"Pune\\"}"}}]}'):
            self.assertEqual(parse_tool_reply(text, SPECS), ([{"name": "get_weather", "arguments": {"city": "Pune"}}], []), text)

    def test_plain_answers_stay_answers(self):
        for text in ("It is sunny in Pune.", 'Here is JSON: {"name": "x"}', '{"temperature": 31}', ""):
            self.assertIsNone(parse_tool_reply(text, SPECS), text)

    def test_arguments_are_checked_against_the_schema_and_gently_fixed(self):
        calls, problems = parse_tool_reply('{"name": "get_weather", "arguments": {"city": "Pune", "days": "3"}}', SPECS)
        self.assertEqual((calls[0]["arguments"]["days"], problems), (3, []))  # "3" -> 3 for an integer parameter
        _, problems = parse_tool_reply('{"name": "get_weather", "arguments": {"days": 2.5, "unit": "k", "wind": true}}', SPECS)
        self.assertEqual(problems, ["get_weather.city is required", "get_weather.wind is not a parameter",
                                    "get_weather.days must be integer", 'get_weather.unit must be one of ["c", "f"]'])
        _, problems = parse_tool_reply('{"name": "rm_rf", "arguments": {}}', SPECS)
        self.assertIn("unknown tool 'rm_rf'", problems[0])
        self.assertEqual(parse_tool_reply('<tool_call>{"name": "search", "arguments": {"q": </tool_call>', SPECS)[1], ["the reply is not valid JSON"])

    def test_history_with_calls_and_results_becomes_plain_turns(self):
        turns = tool_messages([
            {"role": "user", "content": "Weather in Pune?"},
            {"role": "assistant", "content": None, "tool_calls": [{"id": "call_1", "type": "function",
                                                                   "function": {"name": "get_weather", "arguments": '{"city":"Pune"}'}}]},
            {"role": "tool", "tool_call_id": "call_1", "content": "31 C"},
            {"role": "tool", "name": "search", "content": "monsoon late"}])
        self.assertEqual(turns[1], {"role": "assistant", "content": '{"tool_calls": [{"name": "get_weather", "arguments": {"city": "Pune"}}]}'})
        self.assertEqual(turns[2], {"role": "user", "content": "Result of get_weather:\n31 C\n\nResult of search:\nmonsoon late"})
        self.assertEqual(len(turns), 3)

    def test_a_forced_choice_is_constrained_to_the_named_tool(self):
        schema = call_schema(SPECS, "search")
        items = schema["properties"]["tool_calls"]["items"]["anyOf"]
        self.assertEqual([i["properties"]["name"]["const"] for i in items], ["search"])
        self.assertEqual(len(call_schema(SPECS, "required")["properties"]["tool_calls"]["items"]["anyOf"]), 2)


class OverHttp(unittest.TestCase):
    def serve(self, *replies):
        self.model = ScriptedModel(*replies)
        api = LocalApi(self.model.answer, self.model.model, port=0).start()
        self.addCleanup(api.stop)
        self.port = api.server.server_address[1]
        return api

    def post(self, path, body):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        self.addCleanup(conn.close)
        conn.request("POST", path, body=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        response = conn.getresponse()
        return response.status, response.read().decode("utf-8")

    def test_chat_completions_returns_a_checked_tool_call(self):
        self.serve('{"tool_calls": [{"name": "get_weather", "arguments": {"city": "Pune", "days": "2"}}]}')
        status, text = self.post("/v1/chat/completions", {"messages": [{"role": "user", "content": "Weather in Pune for 2 days?"}], "tools": [WEATHER, SEARCH]})
        choice = json.loads(text)["choices"][0]
        self.assertEqual((status, choice["finish_reason"], choice["message"]["content"]), (200, "tool_calls", None))
        call = choice["message"]["tool_calls"][0]
        self.assertTrue(call["id"].startswith("call_"))
        self.assertEqual((call["type"], call["function"]["name"], json.loads(call["function"]["arguments"])), ("function", "get_weather", {"city": "Pune", "days": 2}))
        sent = self.model.calls[0]["messages"]
        self.assertEqual(sent[0]["role"], "system")
        self.assertIn('"name": "get_weather"', sent[0]["content"])
        self.assertIsNone(self.model.calls[0]["response_schema"])  # auto: the model may also just answer

    def test_a_wrong_call_gets_one_repair_and_then_falls_back_to_text(self):
        self.serve('{"name": "get_weather", "arguments": {"town": "Pune"}}', '{"name": "get_weather", "arguments": {"city": "Pune"}}')
        _, text = self.post("/v1/chat/completions", {"messages": [{"role": "user", "content": "Weather?"}], "tools": [WEATHER]})
        reply = json.loads(text)
        self.assertEqual(json.loads(reply["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"]), {"city": "Pune"})
        self.assertIn("get_weather.city is required", self.model.calls[1]["messages"][-1]["content"])
        self.assertEqual(reply["usage"]["total_tokens"], 26)  # both generations are counted
        self.serve("not json", "still not json")
        _, text = self.post("/v1/chat/completions", {"messages": [{"role": "user", "content": "Weather?"}], "tools": [WEATHER], "tool_choice": "required"})
        reply = json.loads(text)
        self.assertEqual((reply["choices"][0]["message"]["content"], reply["choices"][0]["finish_reason"]), ("not json", "stop"))
        self.assertIsNotNone(self.model.calls[0]["response_schema"])  # required: constrained to the call shape

    def test_plain_answers_and_tool_choice_none(self):
        self.serve("It is sunny.")
        _, text = self.post("/v1/chat/completions", {"messages": [{"role": "user", "content": "Hi"}], "tools": [WEATHER]})
        self.assertEqual(json.loads(text)["choices"][0]["message"], {"role": "assistant", "content": "It is sunny."})
        self.serve("Plain.")
        self.post("/v1/chat/completions", {"messages": [{"role": "user", "content": "Hi"}], "tools": [WEATHER], "tool_choice": "none"})
        self.assertNotIn("get_weather", json.dumps(self.model.calls[0]["messages"]))

    def test_streaming_sends_the_call_as_one_delta(self):
        self.serve('{"name": "search", "arguments": {"q": "monsoon"}}')
        _, text = self.post("/v1/chat/completions", {"messages": [{"role": "user", "content": "x"}], "tools": [SEARCH], "stream": True})
        events = [json.loads(line[6:]) for line in text.splitlines() if line.startswith("data: {")]
        delta = events[0]["choices"][0]["delta"]["tool_calls"][0]
        self.assertEqual((delta["index"], delta["function"]["name"], json.loads(delta["function"]["arguments"])), (0, "search", {"q": "monsoon"}))
        self.assertEqual(events[-1]["choices"][0]["finish_reason"], "tool_calls")
        self.assertTrue(text.rstrip().endswith("data: [DONE]"))

    def test_ollama_chat_returns_tool_calls_with_object_arguments(self):
        self.serve('{"name": "get_weather", "arguments": {"city": "Pune"}}')
        _, text = self.post("/api/chat", {"model": "x", "stream": False, "messages": [{"role": "user", "content": "Weather?"}], "tools": [WEATHER]})
        reply = json.loads(text)
        self.assertEqual(reply["message"]["tool_calls"], [{"function": {"name": "get_weather", "arguments": {"city": "Pune"}}}])
        self.assertTrue(reply["done"])
        self.serve('{"name": "get_weather", "arguments": {"city": "Pune"}}')
        _, text = self.post("/api/chat", {"model": "x", "messages": [{"role": "user", "content": "Weather?"},
                                                                    {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "get_weather", "arguments": {"city": "Pune"}}}]},
                                                                    {"role": "tool", "content": "31 C", "tool_name": "get_weather"}], "tools": [WEATHER]})
        lines = [json.loads(l) for l in text.splitlines() if l.strip()]
        self.assertEqual((lines[0]["done"], lines[-1]["done"]), (False, True))
        self.assertIn({"role": "user", "content": "Result of get_weather:\n31 C"}, self.model.calls[0]["messages"])
        show = self.post("/api/show", {"model": "x"})[1]
        self.assertIn("tools", json.loads(show)["capabilities"])

    def test_an_answer_function_without_a_schema_still_works(self):
        def plain(messages, on_token, cancel_event, max_tokens=2048, temperature=0.6, top_p=None):
            on_token('{"name": "search", "arguments": {"q": "a"}}')
            return {"text": "", "prompt_tokens": 1, "completion_tokens": 1}
        api = LocalApi(plain, lambda: {"id": "m"}, port=0)
        self.assertFalse(api.structured)
        out, calls = api.generate_with_tools([{"role": "user", "content": "x"}], {"max_tokens": 10, "temperature": 0, "top_p": None},
                                             [SPECS[1]], "search")
        self.assertEqual(calls, [{"name": "search", "arguments": {"q": "a"}}])

    def test_the_app_passes_the_schema_and_retries_without_it_on_harmony(self):
        import app
        seen = []

        class Engines:
            last_completion_identity = {}

            def chat_completion(self, messages, **kw):
                seen.append(kw.get("response_schema"))
                if kw.get("response_schema"):
                    raise ValueError("Structured Agent output requires a non-Harmony, tool-free bundled request.")
                return "{}"
        app.local_api_answer(Engines())([{"role": "user", "content": "x"}], lambda t: None, threading.Event(), response_schema={"type": "object"})
        self.assertEqual(seen, [{"type": "object"}, None])


if __name__ == "__main__":
    unittest.main()
