import io
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "api"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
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

    def test_echo_retry_requires_real_calls(self):
        lines = [
            'Checklist {"completed": 4}\nget_object ok {"object":"Cap"}',
            "get_object ok {'object':'Cap'}",
            "modify_mesh failed {'result':'error'}",
            '<tool_call>{"name":"execute"}</tool_call>',
            '{"name":"list_objects","arguments":{}}',
            "list_objects({})",
            "Past result • get_object ok {}",
        ]
        for line in lines:
            with self.subTest(line=line):
                self.setUp()
                false = "".join(event({"content": c}) for c in line) + event({}, "stop")
                call = {"function": {"name": "list_objects", "arguments": "{}"}}
                streams = iter([false, event({"tool_calls": [call]}, "tool_calls")])
                self.turn.read(lambda _: io.BytesIO(next(streams).encode()))
                events = list(self.turn.events.queue)
                self.assertIn(("activity", "retry"), events)
                self.assertFalse(any(k == "text" for k, v in events))
                self.assertEqual(events[-1][0], "tools")
                self.assertEqual(events[-1][1][1][0]["function"], call["function"])
                self.assertEqual(self.turn.rounds, 0)

    def test_mixed_output_keeps_only_structured_call(self):
        call = {"function": {"name": "list_objects", "arguments": "{}"}}
        stream = event(
            {"content": "Inspecting.\nget_object ok {}", "tool_calls": [call]},
            "tool_calls",
        )
        self.turn.read(lambda _: io.BytesIO(stream.encode()))
        events = list(self.turn.events.queue)
        self.assertNotIn(("activity", "retry"), events)
        kind, (text, calls) = events[-1]
        self.assertEqual((kind, text), ("tools", "Inspecting.\n"))
        self.assertEqual([c["function"] for c in calls], [call["function"]])

    def test_repeat_echo_stops_and_chat_examples_stay_text(self):
        line = "Here is the update.\nlist_objects ok {}"
        stream = lambda _: io.BytesIO(event({"content": line}, "stop").encode())
        self.turn.read(stream)
        events = list(self.turn.events.queue)
        self.assertEqual(events[-1][0], "error")
        self.assertFalse(any(k == "tools" or "ok {}" in str(v) for k, v in events))
        chat = Turn({"messages": []}, {})
        chat.read(stream)
        self.assertEqual(list(chat.events.queue)[-1], ("done", (line, [])))

    def test_ordinary_tool_mentions_stream(self):
        line = "I used list_objects.\nlist_objects is read only."
        self.turn.read(lambda _: io.BytesIO(event({"content": line}, "stop").encode()))
        self.assertEqual(list(self.turn.events.queue)[-1], ("done", (line, [])))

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

    def test_budget_reminder_only_on_final_receipt(self):
        calls = [
            dict(id=str(i), function=dict(name="list_objects", arguments="{}"))
            for i in range(2)
        ]
        self.turn.begin_tools("", calls, 1)
        for i in range(2):
            _, receipt = self.turn.execute(
                self.turn.pending.pop(0), lambda *_: (True, {})
            )
            self.assertEqual(
                json.loads(receipt).get("rounds_remaining"), None if i == 0 else 0
            )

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

    def test_camera_preview_requires_separate_matching_consent(self):
        request = {
            "model": "vision",
            "tools": [{"function": {"name": "render_still"}}],
            "messages": [],
        }
        provider = {
            "type": "openai_compat",
            "base_url": "localhost",
            "vision_target": ["localhost", "vision"],
        }
        self.assertFalse(Turn(request, provider).refine)
        for target in [["other", "vision"], ["localhost", "other"]]:
            self.assertFalse(
                Turn(request, dict(provider, render_review_target=target)).refine
            )
        provider["render_review_target"] = ["localhost", "vision"]
        self.assertTrue(Turn(request, provider).refine)
        self.assertFalse(Turn(request, dict(provider, type="openrouter")).refine)
        self.assertFalse(
            Turn(request, dict(provider, agent_permission="Restricted")).refine
        )

    def test_refine_after_edits_only_and_bound_to_two_reviewed_images(self):
        request = {
            "model": "vision",
            "tools": [
                {"function": {"name": name}}
                for name in (
                    "render_still",
                    "frame_camera",
                    "bottle_details",
                    "review_mesh",
                )
            ],
            "messages": [],
        }
        turn = Turn(
            request,
            {
                "type": "openai_compat",
                "base_url": "local",
                "render_review_target": ["local", "vision"],
            },
        )

        def tool(name):
            turn.begin_tools(
                "", [{"id": "", "function": {"name": name, "arguments": "{}"}}], 48
            )
            self.assertIsNone(turn.queue_preview(48))
            turn.execute(turn.pending.pop(), lambda *_: (True, {}))
            return turn.queue_preview(48)

        self.assertIsNone(tool("review_mesh"))
        for i, name in enumerate(("frame_camera", "bottle_details")):
            call = tool(name)
            self.assertEqual(call["id"], turn.preview_id)
            self.assertIsNotNone(turn.review_key(call))
            with self.assertRaises(ValueError):
                turn.execute(call, lambda *_: self.fail("Unapproved render"))
            turn.approved = turn.review_key(call)
            uri = "data:image/png;base64,abcd"

            def render(*_):
                turn.attach_render(uri)
                return True, {"preview": True}

            ok, body = turn.execute(turn.pending.pop(), render)
            self.assertTrue(ok)
            self.assertNotIn(uri, body)
            turn.prepare_continuation()
            self.assertEqual(
                turn.request["messages"][-1]["content"][1]["image_url"]["url"], uri
            )
            self.assertEqual("final visual check" in str(turn.image_message), i == 1)
            turn.prepare_continuation()
            self.assertNotIn(uri, str(turn.request))
            if not i:
                self.assertIsNone(tool("review_mesh"))
        self.assertTrue(turn.final_review)
        self.assertFalse(turn.allowed)
        self.assertNotIn("tools", turn.request)
        self.assertIsNone(turn.queue_preview(48))
        with self.assertRaises(ValueError):
            turn.attach_render(uri)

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

    def test_interior_routing(self):
        from registry import agent_tools

        def names(prompt):
            return {t["function"]["name"] for t in agent_tools(prompt, True, False)}

        self.assertIn("create_furniture", names("Make a walnut bench"))
        self.assertIn("create_furniture", names("Make an oak table"))
        self.assertNotIn("create_furniture", names("Make a turntable"))
        self.assertIn("create_wall", names("Add an arched doorway"))
        self.assertIn("create_plant", names("Widen the plant"))
        self.assertNotIn("create_plant", names("Add a cube"))
        self.assertIn("set_material", names("Apply marble"))

    def test_registry_and_core_schema_budget(self):
        from registry import REGISTRY, GROUPS, agent_tools, PYTHON_REQUEST

        for name, spec in REGISTRY.items():
            self.assertEqual(name, spec.name)
            self.assertTrue(spec.handler and all(spec.labels) and spec.cost > 0)
            self.assertEqual(spec.schema["function"]["parameters"]["type"], "object")
        for names in GROUPS.values():
            self.assertTrue(set(names) <= REGISTRY.keys())
        tools = agent_tools("Add a cube", False, False) + [PYTHON_REQUEST]
        self.assertLessEqual(len(json.dumps(tools)) // 4, 1500)
        jobs = agent_tools("stop", False, False, active_render=True)
        self.assertIn("cancel_render", [item["function"]["name"] for item in jobs])

    def test_loading_new_tools_obeys_permissions_and_batch_boundaries(self):
        from registry import agent_tools

        for restricted in (True, False):
            turn = Turn(
                {"tools": agent_tools("hello", restricted, False), "messages": []},
                {"agent_permission": "Restricted" if restricted else "Standard"},
            )
            self.assertNotIn("manage_object", turn.allowed)
            call = {
                "id": "group",
                "function": {"name": "load_tools", "arguments": '{"group":"scene"}'},
            }
            turn.begin_tools("", [call], 48)
            ok, body = turn.execute(
                turn.pending.pop(), lambda *_: self.fail("Unexpected dispatch")
            )
            self.assertTrue(ok, body)
            self.assertNotIn("manage_object", turn.allowed)
            turn.prepare_continuation()
            self.assertIn("manage_object", turn.allowed)
            self.assertEqual("delete_objects" in turn.allowed, not restricted)
            self.assertEqual(
                turn.allowed, {t["function"]["name"] for t in turn.request["tools"]}
            )

    def test_file_and_destructive_actions_always_need_explicit_review(self):
        from registry import REGISTRY

        for name in ("join_objects", "delete_objects", "export_model", "render_still"):
            call = {"id": "action", "function": {"name": name, "arguments": "{}"}}
            turn = Turn(
                {"tools": [REGISTRY[name].schema], "messages": []},
                {"agent_permission": "Unrestricted"},
            )
            with self.assertRaises(ValueError):
                turn.execute(call, lambda *_: self.fail("Unreviewed action"))
            turn.approved = turn.review_key(call)
            call["function"]["arguments"] = '{"path":"changed.glb"}'
            with self.assertRaises(ValueError):
                turn.execute(call, lambda *_: self.fail("Changed path"))
            ok, _ = turn.execute(
                call, lambda *_: self.fail("Invalid action"), preflight_error="invalid"
            )
            self.assertFalse(ok)

    def test_invalid_tool_json_returns_schema_fields(self):
        call = {"id": "bad", "function": {"name": "list_objects", "arguments": "{"}}
        ok, body = self.turn.execute(
            call, lambda *_: self.fail("Invalid arguments dispatched")
        )
        self.assertFalse(ok)
        self.assertIn("type_filter", body)
        corrected = {
            "id": "good",
            "function": {"name": "list_objects", "arguments": "{}"},
        }
        self.turn.begin_tools("", [corrected], 48)
        ok, _ = self.turn.execute(self.turn.pending.pop(), lambda *_: (True, []))
        self.assertTrue(ok)
        self.assertEqual(self.turn.recovered_arguments, 1)

    def test_deferred_group_cannot_bypass_restricted(self):
        from registry import REGISTRY

        turn = Turn(
            {"messages": [], "tools": [REGISTRY["load_tools"].schema]},
            {"agent_permission": "Restricted"},
        )
        call = {
            "id": "x",
            "function": {"name": "load_tools", "arguments": '{"group":"output"}'},
        }
        turn.begin_tools("", [call], 48)
        turn.execute(turn.pending.pop(), lambda *_: self.fail("Unexpected dispatch"))
        turn.prepare_continuation()
        self.assertNotIn("export_model", turn.allowed)
        self.assertNotIn("render_still", turn.allowed)

    def test_qwen_folded_checklist_fields(self):
        from turn import normalize_plan

        raw = json.dumps({"steps": '["Model","Review"], "completed": 0'})
        call = {"function": {"name": "update_plan", "arguments": raw}}
        self.assertTrue(normalize_plan(call))
        self.assertEqual(
            json.loads(call["function"]["arguments"]),
            {"steps": ["Model", "Review"], "completed": 0},
        )
        call = {
            "function": {
                "name": "update_plan",
                "arguments": json.dumps({"steps": '["One"], "completed": 0}'}),
            }
        }
        self.assertTrue(normalize_plan(call))
        self.assertEqual(json.loads(call["function"]["arguments"])["completed"], 0)
        for name, args in [
            ("delete_objects", raw),
            ("update_plan", json.dumps({"steps": '["One"], "target":"Cube"'})),
        ]:
            call = {"function": {"name": name, "arguments": args}}
            self.assertFalse(normalize_plan(call))
            self.assertEqual(call["function"]["arguments"], args)

    def test_invalid_plan_does_not_block_independent_scene_queries(self):
        from registry import REGISTRY

        turn = Turn(
            {
                "messages": [],
                "tools": [
                    REGISTRY["update_plan"].schema,
                    REGISTRY["list_objects"].schema,
                ],
            },
            {},
        )
        plan = {"id": "p", "function": {"name": "update_plan", "arguments": "{}"}}
        query = {"id": "q", "function": {"name": "list_objects", "arguments": "{}"}}
        turn.begin_tools("", [plan, query], 48)
        ok, body = turn.execute(
            turn.pending.pop(0), lambda *_: (False, "Missing steps")
        )
        self.assertFalse(ok)
        self.assertIn("without a checklist", body)
        self.assertTrue(turn.execute(turn.pending.pop(), lambda *_: (True, []))[0])
        self.assertIsNone(turn.stop_reason)
        turn.prepare_continuation()
        self.assertNotIn("update_plan", turn.allowed)
        turn.begin_tools("", [query], 48)
        self.assertTrue(turn.execute(turn.pending.pop(), lambda *_: (True, []))[0])
