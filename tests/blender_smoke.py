"""Run via tests/blender_smoke.sh. Use only disposable Blender user data."""

import io
import json
import os
import sys
import time
from unittest.mock import patch

import bpy
import kiln
from kiln.api.enhanced_openrouter_client import enhanced_openrouter_client as client
from kiln.llm.request_builder import LLMRequestBuilder
from kiln.operators import model_selector
from kiln.ui.advanced.manager import ui_manager
from kiln.ui.advanced.ui_factory import ViewState
from kiln.utils.storage import config_storage
from kiln.utils.history_manager import history_manager

live = os.getenv("KILN_LOOPBACK") == "1"
assert bpy.app.background and not bpy.data.filepath
assert os.environ.get("KILN_ISOLATED_TEST") == "1"
kiln.register()
factory = ui_manager.factory
factory.on_view_change_callback = None
factory.switch_to_appropriate_view_on_startup()
assert factory.current_view == ViewState.SETTINGS
settings = factory.views[ViewState.SETTINGS]
main = factory.views[ViewState.MAIN]
layout = factory.create_layout(540, 840)
assert layout["components"]["base_url_input"].get_text() == "http://localhost:8080/v1"
timers = []


def register(fn, **kw):
    timers.append(fn)


def pump(until=lambda: not timers):
    deadline = time.monotonic() + 60
    while not until():
        assert timers and time.monotonic() < deadline, "timer stalled"
        fn = timers.pop(0)
        if fn() is not None:
            timers.append(fn)
        time.sleep(0.01)


def reply(value):
    return io.BytesIO(
        ("data: " + json.dumps({"choices": [value]}) + "\n\ndata: [DONE]\n\n").encode()
    )


with patch.object(bpy.app.timers, "register", register):
    if not live:
        client.fetch_models = lambda **kw: (
            True,
            [{"id": "Local:TEST", "name": "Test"}],
            "",
        )
    assert not settings.components["api_key_input"].visible
    settings.components["cloud"]._trigger_click()
    assert settings.components["api_key_input"].visible
    assert not config_storage.load_provider_config()["is_saved"]
    settings.components["local"]._trigger_click()
    assert settings.components["Standard"].active
    settings.components["Unrestricted"]._trigger_click()
    assert settings._provider_draft()["agent_permission"] == "Unrestricted"
    settings._apply_preset(settings.PRESETS["Ollama"])
    assert settings.components["Standard"].active
    assert "11434" in settings._provider_draft()["base_url"]
    settings._apply_preset(settings.PRESETS["llama.cpp"])
    if not live:
        settings._handle_test_provider_click()
        settings._apply_preset(settings.PRESETS["LM Studio"])
        pump()
        assert settings.provider_status == "draft"
        settings.components["provider_key_input"].set_text("dummy")
        settings._apply_preset(settings.PRESETS["llama.cpp"])
        assert not settings._provider_draft()["api_key"]
    settings._handle_test_provider_click()
    pump()
    assert settings.provider_status == "ok", settings.provider_error
    settings._handle_save_provider_click()
    pump()
    assert model_selector.selected_model() == bpy.context.scene.kiln_model
    assert model_selector.selected_model()
    print("Discovered", model_selector.selected_model())
    settings._handle_go_back()
    assert factory.current_view == ViewState.MAIN
    ui_manager.components = factory.create_layout(
        540, 840, on_send=ui_manager._handle_send
    )["components"]
    assert "Build" not in ui_manager.components
    assert {"Ask", "Plan", "Agent"} <= ui_manager.components.keys()
    for width in (260, 365, 540):
        main.update_layout(width, 720)
        c = main.components
        assert c["Agent"].bounds.x + c["Agent"].bounds.width < c["send_button"].bounds.x
        assert (
            c["message_scrollview"].bounds.y
            > c["text_input"].bounds.y + c["text_input"].bounds.height
        )
    c["starter_0"]._trigger_click()
    assert main.get_send_text() and not ui_manager._is_generating
    main.clear_send_text()
    assert not c["permission"].visible and c["thinking"].active
    c["thinking"]._trigger_click()
    assert (
        not c["thinking"].active
        and config_storage.load_provider_config()["fast_response"]
    )
    c["thinking"]._trigger_click()
    assert c["thinking"].active
    assert not config_storage.load_provider_config()["fast_response"]
    assert bpy.ops.kiln.generation_settings(fast_response=True) == {"FINISHED"}
    fast = LLMRequestBuilder.build_openrouter_request(
        bpy.context, "Add a sphere", model=model_selector.selected_model(), mode="Agent"
    )
    assert fast["chat_template_kwargs"] == {"enable_thinking": False}
    assert "viewport" not in {t["function"]["name"] for t in fast["tools"]}
    assert bpy.ops.kiln.generation_settings(fast_response=True, visual_review=True) == {
        "FINISHED"
    }
    visual = LLMRequestBuilder.build_openrouter_request(
        bpy.context,
        "Inspect viewport",
        model=model_selector.selected_model(),
        mode="Agent",
    )
    assert "viewport" in {
        t["function"]["name"] for t in visual["tools"]
    }, config_storage.load_provider_config()
    assert bpy.ops.kiln.generation_settings(
        fast_response=True, visual_review=False
    ) == {"FINISHED"}
    assert "Fast" in model_selector.model_label()
    assert bpy.ops.kiln.generation_settings(
        fast_response=False, max_tokens=512, history_token_budget=1000
    ) == {"FINISHED"}
    assert config_storage.load_provider_config()["max_tokens"] == 512
    for mode in ["Ask", "Plan", "Agent"]:
        ui_manager.components[mode]._trigger_click()
        assert main.mode == mode
        request = LLMRequestBuilder.build_openrouter_request(
            bpy.context,
            "Cancel render",
            model=model_selector.selected_model(),
            mode=mode,
        )
        assert "Cube" in request["messages"][0]["content"]
        assert "chat_template_kwargs" not in request
        names = {t["function"]["name"] for t in request.get("tools", [])}
        if mode == "Agent":
            assert {"request_python", "create_primitive", "cancel_render"} <= names
            assert "execute" not in names
        else:
            assert not names
    c["quality"]._trigger_click()
    assert c["quality_High"].visible
    c["quality_High"]._trigger_click()
    assert config_storage.load_provider_config()["quality"] == "High"
    c["quality"]._trigger_click()
    c["quality_Standard"]._trigger_click()
    assert config_storage.load_provider_config()["quality"] == "Standard"
    main._select_mode("Ask")

    if not live:
        client._open_response = lambda turn: reply(
            {"delta": {"content": "4"}, "finish_reason": "stop"}
        )
    ui_manager.components["text_input"].set_text("Reply with just the number 4.")
    ui_manager.components["text_input"]._handle_submit()
    pump(lambda: not ui_manager._is_generating)
    messages = history_manager.get_chat_messages(bpy.context)
    assert messages[-1]["content"].strip() == "4", [m["role"] for m in messages]
    print("Text and history passed")
    # A live model can only use the read-only list_objects handler in this test.
    tool = next(t for t in request["tools"] if t["function"]["name"] == "list_objects")
    request.update(
        tools=[tool],
        messages=[
            {
                "role": "user",
                "content": "Call list_objects once to count objects. After receiving the result, answer with the count.",
            }
        ],
    )
    request["max_tokens"] = 512
    if not live:

        def mock_open(turn):
            if turn.rounds:
                assert turn.request["max_tokens"] == 512
                assert turn.request["messages"][-1]["tool_call_id"]
                return reply({"delta": {"content": "3"}, "finish_reason": "stop"})
            return reply(
                {
                    "delta": {
                        "tool_calls": [
                            {"function": {"name": "list_objects", "arguments": "{}"}}
                        ]
                    },
                    "finish_reason": "tool_calls",
                }
            )

        client._open_response = mock_open

    events = []
    phases = []
    errors = []
    completed = []
    assert client.send_prompt_request(
        request,
        lambda r: events.append((r.current_tool_status, r.current_tool_success)),
        lambda r: completed.append(r.output_content),
        errors.append,
        on_activity=phases.append,
    )
    pump(lambda: client.is_ready_for_new_request())
    assert not errors, errors
    assert len(completed) == 1 and ("completed", True) in events, events
    assert (
        phases[:2] == ["connecting", "connected"]
        and "tool" in phases
        and "text" in phases
    ), phases
    print("Tool continuation and activity reporting passed")
    if not live:
        main._select_mode("Agent")
        ui_manager.handle_message_send("List objects")
        pump(lambda: not ui_manager._is_generating)
        messages = history_manager.get_chat_messages(bpy.context)
        assert [m["role"] for m in messages[-4:]] == [
            "user",
            "assistant",
            "tool",
            "assistant",
        ]
        assert messages[-2]["tool_call_id"] == messages[-3]["tool_calls"][0]["id"]
        assert json.loads(messages[-2]["content"])["success"]
        print("Tool UI and history passed")
        events.clear()
        assert client.send_prompt_request(
            request, lambda r: events.append(r.current_tool_status)
        )
        pump(lambda: "started" in events)
        client.close()
        pump()
        assert "completed" not in events
        from kiln.engine.tools import tools_manager

        with patch.object(model_selector, "model_supports_tools", return_value=False):
            try:
                LLMRequestBuilder.build_openrouter_request(
                    bpy.context, "Add a cube", mode="Agent"
                )
            except ValueError as exc:
                assert "no tool support" in str(exc)
            else:
                raise AssertionError("Chat-only models cannot execute tools")

        def permission(level):
            c = ui_manager.components
            assert c["permission"].visible
            c["permission"]._trigger_click()
            assert c[level].visible
            c[level]._trigger_click()
            assert not c[level].visible and c["permission"].text == level
            assert config_storage.load_provider_config()["agent_permission"] == level

        def python_reply(turn):
            if turn.rounds:
                return reply(
                    {"delta": {"content": "Finished."}, "finish_reason": "stop"}
                )
            fn = {"name": "execute", "arguments": json.dumps({"code": "print(123)"})}
            return reply(
                {
                    "delta": {"tool_calls": [{"function": fn}, {"function": fn}]},
                    "finish_reason": "tool_calls",
                }
            )

        client._open_response = python_reply
        with patch.object(
            tools_manager, "handle_tool_call", return_value=(True, "123")
        ) as handler:
            permission("Restricted")
            restricted = LLMRequestBuilder.build_openrouter_request(
                bpy.context,
                "Run Python and cancel a render",
                model=model_selector.selected_model(),
                mode="Agent",
            )
            restricted_names = {t["function"]["name"] for t in restricted["tools"]}
            assert {
                "load_tools",
                "create_primitive",
                "list_objects",
                "get_object",
            } <= restricted_names
            assert (
                not {
                    "cancel_render",
                    "execute",
                    "render_still",
                    "export_model",
                    "delete_objects",
                }
                & restricted_names
            )
            ui_manager.handle_message_send("Run Python")
            pump(lambda: not ui_manager._is_generating)
            assert not handler.called and not main.review
            permission("Standard")
            ui_manager.handle_message_send("Run Python")
            pump(lambda: main.review or not ui_manager._is_generating)
            assert main.review and main.review[1] == "print(123)" and not handler.called
            assert ui_manager.components["decline"].visible
            stale = main.review[2]
            ui_manager.components["approve"]._trigger_click()
            pump(lambda: main.review or not ui_manager._is_generating)
            assert main.review and handler.call_count == 1
            stale(True)
            ui_manager.components["decline"]._trigger_click()
            pump()
            assert (
                not main.review
                and handler.call_count == 1
                and not ui_manager._is_generating
            )
            main.clear_send_text()
            ui_manager.handle_message_send("Run Python")
            pump(lambda: main.review or not ui_manager._is_generating)
            stale = main.review[2]
            factory._handle_stop_generation()
            stale(True)
            pump()
            assert not main.review and handler.call_count == 1
            permission("Unrestricted")
            ui_manager.handle_message_send("Run Python")
            pump(lambda: not ui_manager._is_generating)
            assert handler.call_count == 3 and not main.review
            permission("Standard")

        def fallback_reply(turn):
            if turn.rounds == 0:
                assert "execute" not in turn.allowed
                name, args = "request_python", {
                    "reason": "No tool for a curve modifier"
                }
            elif turn.rounds == 1:
                assert (
                    "execute" in turn.allowed and "request_python" not in turn.allowed
                )
                name, args = "execute", {"code": "print(123)"}
            else:
                assert "execute" not in turn.allowed
                return reply(
                    {"delta": {"content": "Finished."}, "finish_reason": "stop"}
                )
            return reply(
                {
                    "delta": {
                        "tool_calls": [
                            {"function": {"name": name, "arguments": json.dumps(args)}}
                        ]
                    },
                    "finish_reason": "tool_calls",
                }
            )

        client._open_response = fallback_reply
        with patch.object(
            tools_manager, "handle_tool_call", return_value=(True, "123")
        ) as handler:
            ui_manager.handle_message_send("Apply a curve modifier")
            pump(lambda: main.review or not ui_manager._is_generating)
            assert main.review and "No tool for a curve modifier" in main.review[1]
            assert not handler.called and not ui_manager.components["thinking"].visible
            ui_manager.components["approve"]._trigger_click()
            pump(lambda: not ui_manager._is_generating)
            assert handler.call_count == 1 and handler.call_args.args[0] == "execute"
        blocked = LLMRequestBuilder.build_openrouter_request(
            bpy.context, "Add a cube without Python", mode="Agent"
        )
        assert not {"request_python", "execute"} & {
            t["function"]["name"] for t in blocked["tools"]
        }
        print("Composer controls and built-in first routing passed")
        print("Agent permissions, one-time approval, decline and cancellation passed")
        from kiln.ui.advanced.components.chat_detail import ChatDetail
        from kiln.ui.advanced.types import EventType, UIEvent
        from kiln.engine.executor import code_executor

        code = """import bpy
import math
mat = bpy.data.materials.new("ScopeTest")
mat.use_nodes = True
bsdf = next(n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
def set_input(name):
    bsdf.inputs[name].default_value = math.sqrt(0.25)
set_input("Roughness")
print([bsdf.inputs[name].default_value for name in ["Roughness"]])"""
        ok, result = tools_manager.handle_tool_call(
            "execute", {"code": code}, bpy.context
        )
        assert ok and "0.5" in result["result"], result
        assert "bsdf" not in code_executor.restricted_globals
        code = """import bpy
bpy.context.active_object.name = "ShouldSurvive"
bpy.data.materials.new("FailedScript")
bpy.context.active_object.invalid_property"""
        ok, result = tools_manager.handle_tool_call(
            "execute", {"code": code}, bpy.context
        )
        assert (
            not ok
            and "Line 4" in result["result"]
            and "AttributeError" in result["result"]
        ), result
        assert bpy.context.active_object.name == "Cube"
        assert (
            "ScopeTest" in bpy.data.materials
            and "FailedScript" not in bpy.data.materials
        )
        bpy.data.materials.remove(bpy.data.materials["ScopeTest"])
        print(
            "Shared Python namespace, exact exception, rollback and unrelated material passed"
        )

        rounds = []

        def long_task(turn):
            rounds.append(turn.rounds)
            if turn.rounds == 49:
                return reply(
                    {"delta": {"content": "Complete."}, "finish_reason": "stop"}
                )
            fn = {"name": "list_objects", "arguments": "{}"}
            return reply(
                {
                    "delta": {
                        "reasoning_content": "Synthetic progress",
                        "tool_calls": [{"function": fn}],
                    },
                    "finish_reason": "tool_calls",
                }
            )

        client._open_response = long_task
        with patch.object(
            tools_manager, "handle_tool_call", return_value=(True, "ok")
        ) as handler:
            ui_manager.handle_message_send("Inspect the scene repeatedly")
            pump(lambda: main.continuation or not ui_manager._is_generating)
            assert (
                main.continuation
                and main.continuation[0] == 48
                and handler.call_count == 48
            )
            assert main.components["continue"].visible
            resume = main.continuation[1]
            main.components["continue"]._trigger_click()
            resume()
            pump(lambda: not ui_manager._is_generating)
            assert rounds == list(range(50)) and handler.call_count == 49, rounds
            assert not main.components["continue"].visible
        followup = LLMRequestBuilder.build_openrouter_request(
            bpy.context, "continue", mode="Agent"
        )
        prior = str(followup["messages"][1:-1])
        assert (
            "Inspect the scene repeatedly" in prior and "list_objects ok" in prior
        ), prior
        view = main.get_message_scrollview()
        cards = [c for c in view.children if isinstance(c, ChatDetail) and not c.error]
        assert len(cards) == 49 and cards[0].text == "Synthetic progress", len(cards)
        assert not cards[0].live and not cards[0].expanded
        cards[0].handle_event(UIEvent(EventType.MOUSE_PRESS, 0, 0))
        assert cards[0].expanded and cards[0].lines
        assert "Synthetic progress" not in str(
            history_manager.get_chat_messages(bpy.context)
        )
        print(
            "Local reasoning, expansion, 48-round pause and exact continuation passed"
        )
        bpy.ops.ed.undo_push(message="Before Kiln edits")
        for action, vector in [
            ("color", [1, 0, 0]),
            ("scale", [1, 2, 1]),
            ("location", [3, 1, 0]),
        ]:
            ok, result = tools_manager.handle_tool_call(
                "edit_selected",
                {"target": "Cube", "action": action, "value": vector},
                bpy.context,
            )
            assert ok and result["verified"], result
            if action == "location":
                assert result["bounding_box_world_z_range"] == [-1, 1]
        assert not tools_manager.handle_tool_call(
            "edit_selected",
            {"target": "Camera", "action": "scale", "value": [1, 1, 1]},
            bpy.context,
        )[0]
        assert bpy.ops.ed.undo() == {"FINISHED"}
        assert bpy.data.objects["Cube"].location[:] == (0, 0, 0)
        assert bpy.data.objects["Cube"].scale[:] == (1, 2, 1)
        assert bpy.ops.ed.redo() == {"FINISHED"}
        assert bpy.data.objects["Cube"].location[:] == (3, 1, 0)
        print("Undo and redo passed")

        def edit(action, value):
            return {
                "function": {
                    "name": "edit_selected",
                    "arguments": json.dumps(
                        {"target": "Cube", "action": action, "value": value}
                    ),
                }
            }

        def recovery(turn):
            messages = turn.request["messages"]
            if turn.rounds == 0:
                calls = [edit("color", [255, 0, 0]), edit("location", [9, 9, 9])]
                text = "Applying color."
            elif turn.rounds == 1:
                assert "recovery" in json.loads(messages[-2]["content"])
                assert json.loads(messages[-1]["content"])["skipped"]
                calls = [edit("color", [0, 1, 0])]
                text = "Correcting RGB."
            else:
                assert json.loads(messages[-1]["content"])["data"]["verified"]
                return reply(
                    {"delta": {"content": "Green applied."}, "finish_reason": "stop"}
                )
            return reply(
                {
                    "delta": {"tool_calls": calls, "content": text},
                    "finish_reason": "tool_calls",
                }
            )

        client._open_response = recovery
        ui_manager.handle_message_send("Color the selected Cube green")
        pump(lambda: not ui_manager._is_generating)
        cube = bpy.data.objects["Cube"]
        assert cube.location[:] == (3, 1, 0)
        assert cube.active_material.diffuse_color[:3] == (0, 1, 0)
        saved = history_manager.get_chat_messages(bpy.context)[-8:]
        assert [m["content"] for m in saved if m["role"] == "assistant"] == [
            "Applying color.",
            "",
            "Correcting RGB.",
            "Green applied.",
        ], saved
        details = [
            main._convert_tool_message_to_block_format(m["content"])
            for m in saved
            if m["role"] == "tool"
        ]
        assert "RGB values" in details[0] and "skipped" in details[1], details
        assert "Cube · color (0, 1, 0)" in details[2], details
        print("Failed batch, correction and verified history passed")
        field = ui_manager.components["text_input"]
        field.set_text("unfinished draft")
        previous_chat = bpy.context.scene.kiln_current_chat_id
        ui_manager._handle_add()
        assert not main.get_message_scrollview().children
        assert not field.get_text()
        history_manager.add_message(
            bpy.context, "user", "How do I create a glass material?"
        )
        isolated = LLMRequestBuilder.build_openrouter_request(
            bpy.context, "continue", mode="Agent"
        )
        assert "Inspect the scene repeatedly" not in str(isolated["messages"])
        factory.switch_to_view(ViewState.HISTORY)
        history = factory.create_layout(365, 720)["components"]
        history["search"].set_text("GLASS")
        rows = history["history_scrollview"].children
        assert len(rows) == 1 and "glass" in rows[0].text
        history["search"].set_text("list objects")
        rows = history["history_scrollview"].children
        assert len(rows) == 1 and rows[0].chat_id == previous_chat
        rows[0]._trigger_click()
        assert factory.current_view == ViewState.MAIN
        ui_manager.components = factory.create_layout(
            365, 720, on_send=ui_manager._handle_send
        )["components"]
        assert main.get_send_text() == "unfinished draft", main.get_send_text()
        restored = LLMRequestBuilder.build_openrouter_request(
            bpy.context, "continue", mode="Agent"
        )
        assert "Color the selected Cube green" in str(restored["messages"])
        assert "How do I create a glass material?" not in str(restored["messages"])
        print("New chat, history search and draft restoration passed")
        from mathutils import Vector
        from bpy_extras.object_utils import world_to_camera_view

        def build(tool_name, **kwargs):
            ok, result = tools_manager.handle_tool_call(tool_name, kwargs, bpy.context)
            assert ok, result
            if tool_name == "add_camera":
                assert result["selection_bounds_in_frame"]
                assert result["render_camera"] == "Camera"
            return bpy.context.scene.objects[result["object"]]

        initial = set(bpy.data.objects.keys())
        for invalid in (
            {"shape": "torus"},
            {"shape": "cube", "dimensions": [1, 0, 2]},
            {"shape": "cube", "color": [1, 0, True]},
            {"shape": "sphere", "code": "bad"},
        ):
            assert not tools_manager.handle_tool_call(
                "create_primitive", invalid, bpy.context
            )[0]
        assert set(bpy.data.objects.keys()) == initial
        import bmesh
        from mathutils.bvhtree import BVHTree

        bottle_request = LLMRequestBuilder.build_openrouter_request(
            bpy.context, "Make an empty glass bottle", mode="Agent"
        )
        assert "create_vessel" in {
            t["function"]["name"] for t in bottle_request["tools"]
        }
        for style in ("bottle", "jar", "vase"):
            vessel = build("create_vessel", style=style, height=0.23, diameter=0.066)
            assert (vessel.dimensions - Vector((0.066, 0.066, 0.23))).length < 1e-5
            bm = bmesh.new()
            try:
                bm.from_mesh(vessel.data)
                assert all(e.is_manifold and e.is_contiguous for e in bm.edges)
                assert bm.calc_volume(signed=True) > 0
                hit, _, _, _ = BVHTree.FromBMesh(bm).ray_cast(
                    Vector((0.001, 0, 1)), Vector((0, 0, -1))
                )
                assert hit is not None and 0 < hit.z < 0.02
            finally:
                bm.free()
            node = next(
                n
                for n in vessel.active_material.node_tree.nodes
                if n.type == "BSDF_PRINCIPLED"
            )
            assert node.inputs["Transmission Weight"].default_value == 1.0
            assert bpy.ops.ed.undo() == {"FINISHED"}
            assert set(bpy.data.objects.keys()) == initial
        print(
            "Vessel geometry, open mouth, manifold normals, glass shader and undo passed"
        )
        for shape in ("cube", "sphere", "plane", "cylinder", "cone"):
            mesh = build(
                "create_primitive",
                name="Cube",
                shape=shape,
                dimensions=[2, 4, 6],
                location=[1, -3, 2],
                color=[1, 0.5, 0],
                roughness=0.25,
                metallic=1,
            )
            assert mesh.name != "Cube" and mesh.select_get()
            assert (
                mesh.dimensions - Vector((2, 4, 0 if shape == "plane" else 6))
            ).length < 0.001, mesh.dimensions[:]
            shader = next(
                n
                for n in mesh.active_material.node_tree.nodes
                if n.type == "BSDF_PRINCIPLED"
            )
            assert shader.inputs["Roughness"].default_value == 0.25
            assert shader.inputs["Metallic"].default_value == 1
            assert bpy.ops.ed.undo() == {"FINISHED"}
            assert set(bpy.data.objects.keys()) == initial

        mesh = build(
            "create_primitive",
            shape="cube",
            dimensions=[1, 2, 3],
            bevel=0.1,
            location=[3, 4, 5],
        )
        assert abs(mesh.modifiers[0].width - 0.1) < 1e-6
        light = build("add_area_light", location=[5, -4, 7], power=900, size=3)
        assert light.data.energy == 900 and light.data.size == 3
        assert (light.matrix_world.to_quaternion() @ Vector((0, 0, -1))).dot(
            (mesh.location - light.location).normalized()
        ) > 0.999
        assert not tools_manager.handle_tool_call(
            "add_camera", {"make_active": True}, bpy.context
        )[0]
        assert bpy.context.scene.camera.name == "Camera"
        ok, offscreen = tools_manager.handle_tool_call(
            "add_camera",
            {"location": [0, 0, 0], "aim_at": [-1, -1, -1]},
            bpy.context,
        )
        assert (
            ok
            and not offscreen["active"]
            and not offscreen["selection_bounds_in_frame"]
        )
        assert bpy.ops.ed.undo() == {"FINISHED"}
        mesh = bpy.context.active_object
        camera = build("add_camera", lens_mm=70)
        assert bpy.context.selected_objects == [mesh]
        assert bpy.context.scene.camera.name == "Camera" and camera.data.lens == 70
        for point in mesh.bound_box:
            x, y, z = world_to_camera_view(
                bpy.context.scene, camera, mesh.matrix_world @ Vector(point)
            )
            assert 0 < x < 1 and 0 < y < 1 and z > 0, (x, y, z)
        assert bpy.ops.ed.undo() == {"FINISHED"}
        assert len(bpy.data.objects) == len(initial) + 2
        assert bpy.ops.ed.redo() == {"FINISHED"}
        assert len(bpy.data.objects) == len(initial) + 3
        for _ in range(3):
            assert bpy.ops.ed.undo() == {"FINISHED"}
        assert set(bpy.data.objects.keys()) == initial
        print(
            "Build geometry, materials, selection, light aiming, framing and undo passed"
        )
        bottle = build("create_vessel", name="DemoBottle", location=[1, 2, 3])
        label = build("add_label", target=bottle.name, text="High Life\nBREWERY")
        assert label.parent == bottle and bpy.context.active_object == bottle
        assert {poly.material_index for poly in label.data.polygons} == {0, 1}
        assert len(label.data.polygons) > 128 and not label.data.validate()
        bottle.location.x += 2
        bpy.context.view_layer.update()
        assert label.matrix_world.translation == bottle.location
        cap = build(
            "create_lathe",
            profile=[[0.014, 0], [0.013, 0.004], [0.012, 0.006]],
            flutes=21,
        )
        assert len(cap.data.vertices) == 504
        build("set_material", target=cap.name, preset="gold", coat=0.4)
        assert cap.active_material.metallic == 1
        count = len(bpy.data.objects)
        for lens in (70, 50):
            ok, info = tools_manager.handle_tool_call(
                "frame_camera", dict(target=bottle.name, lens_mm=lens), bpy.context
            )
            assert ok and info["active"] and info["selection_bounds_in_frame"], info
            assert info["object"] == "Camera" and len(bpy.data.objects) == count
        for tool, args in [
            ("set_material", dict(target=cap.name, preset="gold", metallic=2)),
            ("create_lathe", dict(profile=[[1, 1], [1, 0]])),
            ("frame_camera", dict(target=bottle.name, direction=[0, 0, 0])),
            ("add_label", dict(target=bottle.name, text="X" * 121)),
        ]:
            assert not tools_manager.handle_tool_call(tool, args, bpy.context)[0]
        assert len(bpy.data.objects) == count
        assert bpy.ops.ed.undo() == {"FINISHED"}
        assert bpy.context.scene.camera.data.lens == 70
        print("Native lathe, finish, wrapped lettering and reusable camera passed")

        def native(tool_name, **kwargs):
            ok, info = tools_manager.handle_tool_call(tool_name, kwargs, bpy.context)
            assert ok, (tool_name, info)
            return info

        assert not tools_manager.handle_tool_call("viewport", {}, bpy.context)[0]
        plan = native("update_plan", steps=["Body", "Label", "Review"], completed=1)
        card = main.tool_detail(dict(tool="update_plan", success=True, data=plan))
        assert "1/3" in card and "Label" in card
        sample = {
            "role": "tool",
            "content": json.dumps(dict(tool="update_plan", success=True, data=plan)),
        }
        assert (
            main.latest_project_plan([sample, {"role": "tool", "content": "bad json"}])
            == plan
        )
        main.update_layout(365, 720)
        full_height = main.get_message_scrollview().bounds.height
        main.set_project_plan(plan)
        assert main.get_message_scrollview().bounds.height < full_height
        main.update_layout(365, 420)
        assert not main._plan_height(420)
        main.update_layout(365, 720)
        main.set_project_plan(None)
        assert main.get_message_scrollview().bounds.height == full_height
        assert not tools_manager.handle_tool_call(
            "update_plan", {"steps": ["test"], "completed": 2}, bpy.context
        )[0]
        sculpt = build(
            "create_loft",
            sections=[[0.05, 0.035, 0], [0.045, 0.04, 0.1], [0.03, 0.02, 0.2]],
            ribs=12,
            twist=100,
        )
        check = native("review_mesh", target=sculpt.name)
        assert check["non_manifold_edges"] == check["degenerate_faces"] == 0
        subject_name = sculpt.name
        old_camera = bpy.context.scene.camera.name
        rig = native("turntable", target=subject_name, frames=48)
        scene = bpy.context.scene
        assert scene.frame_end == 48 and scene.camera.name == rig["camera"]
        for frame in (1, 13, 25, 37, 49):
            scene.frame_set(frame)
            assert (
                abs(scene.camera.parent.rotation_euler.z - (frame - 1) * 6.2831853 / 48)
                < 1e-4
            )
            assert native("review_mesh", target=subject_name)["bounds_in_frame"]
        assert bpy.ops.ed.undo() == {"FINISHED"}
        scene = bpy.context.scene
        assert scene.camera.name == old_camera and rig["rig"] not in scene.objects
        for frame, x in ((1, 0), (21, 2)):
            native(
                "keyframe_transform",
                target=subject_name,
                frame=frame,
                channel="location",
                value=[x, 0, 0],
                interpolation="LINEAR",
            )
        scene.frame_set(11)
        assert abs(scene.objects[subject_name].location.x - 1) < 1e-5
        for _ in range(3):
            assert bpy.ops.ed.undo() == {"FINISHED"}
        print("Closed loft, orbit framing, linear keys and undo passed")
        sample_bottle = build("create_vessel", name="Measured", location=[1, 2, 3])
        beads = native("bottle_details", target="Measured", droplets=90, seed=15)
        assert beads["droplets"] == 90
        check = native("review_mesh", target=beads["condensation"])
        assert check["non_manifold_edges"] == check["degenerate_faces"] == 0
        revised = native("bottle_details", target="Measured", droplets=30)
        assert (
            revised["condensation"] == beads["condensation"]
            and revised["droplets"] == 30
        )
        for _ in range(2):
            assert bpy.ops.ed.undo() == {"FINISHED"}
        sample_bottle = bpy.data.objects["Measured"]
        details = native(
            "bottle_details", target="Measured", fill_fraction=0.5, cap="right", seed=7
        )
        assert len(sample_bottle.children) == 2
        assert "50%" in main.tool_detail(
            dict(tool="bottle_details", success=True, data=details)
        )
        assert 0.08 < details["level_z"] < 0.09
        assert 0.00044 < details["capacity"] < 0.00045
        liquid = bpy.data.objects[details["liquid"]]
        cap = bpy.data.objects[details["cap"]]
        for part in (liquid, cap):
            assert part.parent == sample_bottle
            bm = bmesh.new()
            try:
                bm.from_mesh(part.data)
                assert all(e.is_manifold and e.is_contiguous for e in bm.edges)
                assert bm.calc_volume(signed=True) > 0
                if part == liquid:
                    assert abs(bm.calc_volume() / details["capacity"] - 0.5) < 0.00001
            finally:
                bm.free()
        wall = BVHTree.FromObject(sample_bottle, bpy.context.evaluated_depsgraph_get())
        rim = BVHTree.FromObject(cap, bpy.context.evaluated_depsgraph_get())
        assert not wall.overlap(rim)
        assert min(wall.find_nearest(v.co)[3] for v in cap.data.vertices) < 0.00001
        assert abs(min(v.co.z for v in cap.data.vertices)) < 0.000001
        revised = native(
            "bottle_details", target="Measured", fill_fraction=0.75, cap="left"
        )
        assert revised["level_z"] > details["level_z"]
        assert len(sample_bottle.children) == 2 and revised["cap"] == cap.name
        assert max(v.co.x for v in cap.data.vertices) < 0
        assert bpy.ops.ed.undo() == {"FINISHED"}
        assert min(v.co.x for v in bpy.data.objects[details["cap"]].data.vertices) > 0
        studio = native("product_studio", target="Measured")
        assert len(studio["lights"]) == 4
        assert all(
            bpy.data.objects[n].data.shape == "RECTANGLE" for n in studio["lights"]
        )
        assert abs(bpy.data.objects[studio["backdrop"]].location.z - 3) < 1e-6
        watts = [bpy.data.objects[n].data.energy for n in studio["lights"]]
        for stops in (-1, -2):
            tuned = native("product_studio", target="Measured", stops=stops)
            assert tuned["lights"] == studio["lights"]
            assert all(
                abs(bpy.data.objects[n].data.energy - power * 2**stops) < 1e-5
                for n, power in zip(tuned["lights"], watts)
            )
        for _ in range(2):
            assert bpy.ops.ed.undo() == {"FINISHED"}
        assert [bpy.data.objects[n].data.energy for n in studio["lights"]] == watts
        assert bpy.ops.ed.undo() == {"FINISHED"}
        assert studio["backdrop"] not in bpy.data.objects
        assert bpy.ops.ed.undo() == {"FINISHED"}
        assert not bpy.data.objects["Measured"].children
        assert bpy.ops.ed.undo() == {"FINISHED"}
        print("Bottle fill volume, cap contact, revisions, studio and undo passed")
        pointed = build("create_lathe", profile=[[0, 0], [1, 0], [1, 1], [0, 1.2]])
        topology = native("review_mesh", target=pointed.name)
        assert topology["non_manifold_edges"] == topology["degenerate_faces"] == 0
        hero = build("create_vessel", name="Demo")
        art = build(
            "add_label",
            target=hero.name,
            text="Juniper",
            subtitle="GOLD",
            emblem="star",
            border="double",
            tracking=1.1,
        )
        assert {p.material_index for p in art.data.polygons} == {0, 1, 2}
        assert not art.data.validate()
        revised = native("add_label", target=hero.name, text="Juniper", center_z=0.08)
        assert (
            revised["updated"]
            and revised["object"] == art.name
            and revised["subtitle"] == "GOLD"
        )
        assert len(hero.children) == 1 and len(art.data.materials) == 3
        back = native("add_label", target=hero.name, text="Directions", slot="back")
        assert not back["updated"] and len(hero.children) == 2
        assert not tools_manager.handle_tool_call(
            "modify_mesh",
            dict(target=art.name, action="boolean", cutter=back["object"]),
            bpy.context,
        )[0]
        for style in ("grain", "brushed", "scratches", "smudges", "fingerprints"):
            native("set_material", target=hero.name, preset="glass", surface=style)
            node = next(
                n
                for n in hero.active_material.node_tree.nodes
                if n.type == "BSDF_PRINCIPLED"
            )
            assert node.inputs["Roughness"].is_linked
            assert node.inputs["Transmission Weight"].default_value == 1
        path = build(
            "create_curve",
            points=[[0, 0, 0], [1, 1, 0], [2, 0, 0]],
            radius=0.05,
            color=[1, 0, 0],
        )
        assert path.type == "CURVE" and len(path.data.splines[0].bezier_points) == 3
        body = build("create_primitive", shape="cube")
        result = native("modify_mesh", target=body.name, action="extrude", distance=1)
        assert (
            result["dimensions"][2] == 3 and result["non_manifold_edges"] == 0
        ), result
        result = native(
            "modify_mesh", target=body.name, action="array", offset=[3, 0, 0], count=3
        )
        assert result["dimensions"][0] == 8, result
        native("modify_mesh", target=body.name, action="bevel", width=0.05)
        result = native("modify_mesh", target=body.name, action="subdivide", levels=1)
        assert len(body.modifiers) == 3 and result["faces"] > 30
        box = build("create_primitive", shape="cube")
        cutter = build("create_primitive", shape="cylinder", dimensions=[1, 1, 3])
        result = native(
            "modify_mesh", target=box.name, action="boolean", cutter=cutter.name
        )
        assert cutter.hide_render and result["faces"] > 6, result
        result = native("review_mesh", target=box.name)
        assert result["non_manifold_edges"] == 0 and "bounds_in_frame" in result, result
        assert bpy.ops.ed.undo() == {"FINISHED"}
        assert not bpy.context.active_object.hide_render
        print(
            "Advanced modeling, artwork, procedural shaders, checklist and mesh review passed"
        )
        import runpy

        runpy.run_path(
            os.path.join(os.environ["KILN_TEST_ROOT"], "tests", "interior_smoke.py")
        )["exercise"](native)
        runpy.run_path(
            os.path.join(os.environ["KILN_TEST_ROOT"], "tests", "scene_smoke.py")
        )["exercise"](native)
        runpy.run_path(
            os.path.join(os.environ["KILN_TEST_ROOT"], "tests", "layout_smoke.py")
        )["exercise"](native)
        from kiln.engine.registry import REGISTRY

        assert all(
            spec.handler == "turn" or callable(tools_manager.tools.get(name))
            for name, spec in REGISTRY.items()
        )
        from kiln.engine.render_manager import render_manager

        with patch.object(
            render_manager, "get_active_renders", return_value=["active"]
        ):
            stop = LLMRequestBuilder.build_openrouter_request(
                bpy.context, "stop", mode="Agent"
            )
            assert "cancel_render" in {t["function"]["name"] for t in stop["tools"]}

        # Exercise exact-path review, declines and a file appearing after review.
        from pathlib import Path

        path = Path(os.environ["TMPDIR"]) / "approved.glb"

        def output_reply(turn):
            if turn.rounds:
                return reply(
                    {"delta": {"content": "Finished."}, "finish_reason": "stop"}
                )
            fn = {
                "name": "export_model",
                "arguments": json.dumps({"path": str(path), "objects": ["Showcase"]}),
            }
            return reply(
                {
                    "delta": {"tool_calls": [{"function": fn}]},
                    "finish_reason": "tool_calls",
                }
            )

        client._open_response = output_reply
        for decision in ("decline", "conflict", "approve"):
            ui_manager.handle_message_send("Export Showcase as GLB")
            pump(lambda: main.review or not ui_manager._is_generating)
            assert (
                main.review
                and main.review[0] == "Export model?"
                and str(path) in main.review[1]
            ), main.review
            assert not path.exists()
            if decision == "conflict":
                path.write_bytes(b"sentinel")
            ui_manager.components[
                "decline" if decision == "decline" else "approve"
            ]._trigger_click()
            pump(lambda: not ui_manager._is_generating)
            if decision == "decline":
                assert not path.exists()
            elif decision == "conflict":
                assert path.read_bytes() == b"sentinel"
                path = path.with_name("new.glb")
            else:
                assert path.read_bytes()[:4] == b"glTF"
        print("Export approval, decline, path conflict and registry checks passed")
        local = config_storage.load_provider_config()
        local["api_key"] = "local-test"
        config_storage.save_provider_config(local)
        config_storage.save_openrouter_api_key("cloud-test")
        cloud = config_storage.provider_profile("openrouter")
        assert cloud["api_key"] == "cloud-test"
        config_storage.save_provider_config(cloud)
        assert (
            config_storage.provider_profile("openai_compat")["api_key"] == "local-test"
        )
        print("Selection edits, cancellation and profile isolation passed")

kiln.unregister()
kiln.register()
kiln.unregister()
print("BLENDER SMOKE PASS")
