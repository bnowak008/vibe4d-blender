import io
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "api"))
from turn import Turn, parse_round, compact_result, chat_context


def event(delta, finish=None):
    return (
        "data: "
        + json.dumps({"choices": [{"delta": delta, "finish_reason": finish}]})
        + "\r\n\r\n"
    )


def run(text, emit=lambda *_: None):
    return parse_round(io.BytesIO(text.encode()), emit)


class TurnTests(unittest.TestCase):
    def setUp(self):
        self.turn = Turn(
            {
                "messages": [],
                "tools": [{"function": {"name": "list_objects"}}],
                "temperature": 0.3,
                "max_tokens": 64,
            },
            {"base_url": "localhost"},
        )

    def test_final_chunk(self):
        self.assertEqual(run(event({"content": "hello"}, "stop")), ("hello", []))

    def test_progress_before_finish(self):
        seen = []

        def stream():
            yield event({"content": "ø"}).encode()
            yield b"\n"
            self.assertEqual(seen, ["ø"])
            yield event({}, "stop").encode()
            yield b"\n"

        self.assertEqual(parse_round(stream(), lambda k, v: seen.append(v))[0], "ø")

    def test_nonstreaming(self):
        self.assertEqual(
            run('{"choices":[{"message":{"content":"yes"},"finish_reason":"stop"}]}')[
                0
            ],
            "yes",
        )

    def test_errors(self):
        for stream in [
            "data: [DONE]\n\n",
            event({"content": "partial"}),
            event({}, "length"),
            event({}, "stop"),
            "data: {bad}\n\n",
            'data: {"error":{"message":"failed"}}\n\n',
        ]:
            with self.subTest(stream=stream), self.assertRaises(ValueError):
                run(stream)

    def test_multiple_calls(self):
        a = {"index": 0, "function": {"name": "list_objects", "arguments": "{"}}
        b = {"index": 1, "function": {"name": "list_objects", "arguments": {}}}
        end = {"index": 0, "function": {"arguments": "}"}}
        text, calls = run(
            event({"content": "Checking", "tool_calls": [a, b]})
            + event({"tool_calls": [end]}, "tool_calls")
        )
        self.turn.begin_tools(text, calls, 2)
        self.assertEqual(len(set(c["id"] for c in calls)), 2)
        for call in calls:
            success, _ = self.turn.execute(call, lambda *_: (True, {"result": 1}))
            self.assertTrue(success)
        self.assertEqual(
            self.turn.request["messages"][-1]["tool_call_id"], calls[1]["id"]
        )
        self.assertEqual(self.turn.request["temperature"], 0.3)
        self.assertEqual(self.turn.request["max_tokens"], 64)

    def test_reject_invalid_calls(self):
        seen = []
        for name, args in [
            ("execute", "{}"),
            ("list_objects", "["),
            ("list_objects", "[]"),
        ]:
            success, _ = self.turn.execute(
                {"id": "x", "function": {"name": name, "arguments": args}},
                lambda *a: seen.append(a),
            )
            self.assertFalse(success)
        self.assertFalse(seen)

    def test_cancel_ignores_worker(self):
        self.turn.cancel()
        self.turn.emit("text", "late")
        self.assertTrue(self.turn.events.empty())

    def test_compact(self):
        self.assertNotIn(
            "base64", compact_result({"data_uri": "data:image/png;base64,1234"})
        )
        self.assertTrue(json.loads(compact_result("x" * 10000))["truncated"])

    def test_repeated_failure_is_not_executed_again(self):
        seen = []

        def fail(name, args):
            seen.append(name)
            return False, "failed"

        for args in ['{"a":1, "b":2}', '{"b":2,"a":1}']:
            call = {"id": "", "function": {"name": "list_objects", "arguments": args}}
            self.turn.begin_tools("", [call], 2)
            success, body = self.turn.execute(call, fail)
            self.assertFalse(success)
        self.assertTrue(self.turn.stop_reason)
        self.assertTrue(json.loads(body)["skipped"])
        self.assertEqual(seen, ["list_objects"])

    def test_large_error_preserves_result(self):
        error = {"tool": "execute", "success": False, "data": "x" * 9000 + "TypeError"}
        body = json.loads(compact_result(error))
        self.assertTrue(body["truncated"])
        self.assertFalse(body["success"])
        self.assertIn("TypeError", body["data"])

    def test_oversized_batch_cannot_run(self):
        with self.assertRaises(ValueError):
            self.turn.begin_tools("", [{}] * (self.turn.call_limit + 1), 12)
        self.assertFalse(self.turn.pending)

    def test_python_needs_exact_one_time_approval(self):
        turn = Turn({"messages": [], "tools": [{"function": {"name": "execute"}}]}, {})
        call = {
            "id": "1",
            "function": {"name": "execute", "arguments": '{"code":"print(1)"}'},
        }
        turn.approved = turn.review_key(call)
        call["function"]["arguments"] = '{"code":"print(2)"}'
        with self.assertRaises(ValueError):
            turn.execute(call, lambda *_: self.fail("Changed code should not run"))
        turn.approved = turn.review_key(call)
        turn.execute(call, lambda *_: (True, None))
        with self.assertRaises(ValueError):
            turn.execute(call, lambda *_: self.fail("Approval cannot be reused"))

    def test_restricted_filters_stale_request(self):
        turn = Turn(
            {"messages": [], "tools": [{"function": {"name": "execute"}}]},
            {"agent_permission": "Restricted"},
        )
        self.assertNotIn("execute", turn.allowed)

    def test_render_cancel_requires_approval(self):
        turn = Turn(
            {"messages": [], "tools": [{"function": {"name": "cancel_render"}}]},
            {"agent_permission": "Unrestricted"},
        )
        call = {"id": "job", "function": {"name": "cancel_render", "arguments": "{}"}}
        with self.assertRaises(ValueError):
            turn.execute(call, lambda *_: self.fail("Unreviewed cancellation"))

    def test_activity_never_forwards_reasoning_or_partial_code(self):
        seen = []
        _, calls = run(
            event({"reasoning": "private"})
            + event({"reasoning_content": "private"})
            + event(
                {"tool_calls": [{"function": {"name": "execute", "arguments": "{"}}]}
            )
            + event({"tool_calls": [{"function": {"arguments": "}"}}]}, "tool_calls"),
            lambda *item: seen.append(item),
        )
        self.assertEqual(
            seen, [("activity", "reasoning")] * 2 + [("activity", "tool")] * 2
        )
        self.assertEqual(calls[0]["function"]["arguments"], "{}")

    def test_high_rate_activity_is_coalesced(self):
        for _ in range(100):
            self.turn.emit("activity", "reasoning")
        self.turn.emit("activity", "tool")
        self.assertEqual(self.turn.events.qsize(), 2)

    def test_mixed_fallback_request_never_dispatches_code(self):
        turn = Turn(
            {"messages": [], "tools": [{"function": {"name": "request_python"}}]},
            {"agent_permission": "Unrestricted"},
        )
        calls = [
            {
                "id": "a",
                "function": {
                    "name": "request_python",
                    "arguments": '{"reason":"Missing operation"}',
                },
            },
            {
                "id": "b",
                "function": {"name": "execute", "arguments": '{"code":"print(123)"}'},
            },
        ]
        turn.begin_tools("", calls, 12)
        while turn.pending:
            ok, _ = turn.execute(
                turn.pending.pop(0), lambda *_: self.fail("Dispatched mixed batch")
            )
            self.assertFalse(ok)
        turn.prepare_continuation()
        self.assertNotIn("execute", turn.allowed)

    def test_continue_includes_interrupted_work_and_initial_goal(self):
        history = [{"role": "user", "content": "Create a bottle"}]
        for i in range(48):
            history.extend(
                [
                    {
                        "role": "assistant",
                        "tool_calls": [{"function": {"arguments": "raw code"}}],
                    },
                    {
                        "role": "tool",
                        "content": json.dumps(
                            {
                                "tool": "create_lathe",
                                "success": True,
                                "data": {"object": f"Ring{i}"},
                            }
                        ),
                    },
                ]
            )
        packed = chat_context(history, 900)
        self.assertIn("Ring47", str(packed))
        self.assertNotIn("raw code", str(packed))
        history.append({"role": "user", "content": "Add gold lettering"})
        history.extend([{"role": "user", "content": "continue"}] * 20)
        packed = chat_context(history, 900)
        self.assertEqual(packed[0]["content"], "Create a bottle")
        self.assertIn("Add gold lettering", str(packed))
        self.assertLessEqual(sum(len(m["content"]) + 12 for m in packed), 900)

    def test_large_tool_groups_preserve_pairing(self):
        for i in range(10):
            calls = [
                {"id": str(i), "function": {"name": "list_objects", "arguments": "{}"}}
            ]
            self.turn.begin_tools("", calls, 48)
            self.turn.execute(self.turn.pending.pop(), lambda *_: (True, "A" * 3500))
            self.turn.prepare_continuation()
        messages = self.turn.request["messages"]
        self.assertIn("list_objects ok", messages[0]["content"])
        self.assertEqual(len(messages), 6)
        for call, result in zip(messages[::2], messages[1::2]):
            self.assertEqual(call["tool_calls"][0]["id"], result["tool_call_id"])

    def test_viewport_sent_once_only_with_matching_consent(self):
        request = {
            "model": "vision",
            "messages": [],
            "tools": [{"function": {"name": "viewport"}}],
        }
        provider = {
            "agent_permission": "Restricted",
            "base_url": "localhost",
            "type": "openai_compat",
        }
        self.assertNotIn("viewport", Turn(request, provider).allowed)
        provider["vision_target"] = ["localhost", "other"]
        self.assertNotIn("viewport", Turn(request, provider).allowed)
        provider["vision_target"] = ["localhost", "vision"]
        turn = Turn(request, provider)
        call = {"id": "v", "function": {"name": "viewport", "arguments": "{}"}}
        turn.begin_tools("", [call], 48)
        uri = "data:image/png;base64,abcd"
        ok, body = turn.execute(
            turn.pending.pop(), lambda *_: (True, {"result": {"data_uri": uri}})
        )
        self.assertTrue(ok)
        self.assertNotIn(uri, body)
        turn.prepare_continuation()
        self.assertEqual(
            turn.request["messages"][-1]["content"][1]["image_url"]["url"], uri
        )
        turn.prepare_continuation()
        self.assertNotIn(uri, str(turn.request))

    def test_only_latest_checklist_survives_large_transcripts(self):
        messages = [{"role": "user", "content": "Model a clock"}]
        for done in (0, 1):
            messages.append(
                {
                    "role": "tool",
                    "content": json.dumps(
                        {
                            "tool": "update_plan",
                            "success": True,
                            "data": {"steps": ["Case", "Dial"], "completed": done},
                        }
                    ),
                }
            )
        messages.extend(
            [
                {"role": "assistant", "content": "+" * 9000},
                {"role": "user", "content": "continue"},
            ]
        )
        history = str(chat_context(messages, 900))
        self.assertIn('"completed": 1', history)
        self.assertNotIn('"completed": 0', history)
