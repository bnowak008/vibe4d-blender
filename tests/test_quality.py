import json
import sys
import unittest
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "api"), str(root / "engine")]
from turn import Turn
from quality import project_memory, PROFILES
from registry import REGISTRY


class QualityTests(unittest.TestCase):
    def turn(self, quality):
        return Turn(
            {
                "messages": [],
                "model": "vision",
                "tools": [
                    REGISTRY[n].schema
                    for n in ("frame_camera", "render_still", "set_material")
                ],
            },
            dict(
                type="openai_compat",
                base_url="local",
                quality=quality,
                render_review_target=["local", "vision"],
            ),
        )

    def test_high_and_ultra_group_views_then_drop_images(self):
        for name in ("High", "Ultra"):
            t = self.turn(name)
            t.preview_due = True
            angles = PROFILES[name][1]
            for index, angle in enumerate(angles):
                call = t.queue_preview(48)
                self.assertIsNotNone(call)
                self.assertEqual(t.preview_angle(), angle)

                def render(*_):
                    t.attach_render("data:image/png;base64,xyz", True, angle)
                    return True, {}

                t.approved = t.review_key(call)
                ok, body = t.execute(t.pending.pop(), render)
                self.assertTrue(ok, body)
                self.assertNotIn("image/png", body)
            t.prepare_continuation()
            self.assertEqual(str(t.request).count("image/png"), len(angles))
            self.assertIn("set_material", t.allowed)
            t.prepare_continuation()
            self.assertNotIn("image/png", str(t.request))
            self.assertFalse(t.extra_views)
            self.assertIsNone(t.queue_preview(48))

    def test_draft_no_automatic_previews(self):
        t = self.turn("Draft")
        t.preview_due = True
        self.assertIsNone(t.queue_preview(48))
        self.assertEqual(self.turn("unknown").preview_limit, 2)

    def test_missing_plan_count_never_marks_work_complete(self):
        from turn import normalize_plan

        call = {
            "function": {
                "name": "update_plan",
                "arguments": json.dumps({"steps": ["Block out", "Inspect"]}),
            }
        }
        self.assertTrue(normalize_plan(call))
        self.assertEqual(json.loads(call["function"]["arguments"])["completed"], 0)

    def test_explicit_no_render_disables_automatic_review(self):
        t = self.turn("Ultra")
        turn = Turn(
            dict(
                t.request,
                messages=[dict(role="user", content="Frame this but do not render.")],
            ),
            t.provider,
        )
        self.assertFalse(turn.refine)

    def test_memory_only_uses_retained_history(self):
        history = [
            dict(role="user", content="Make a cup"),
            dict(
                role="tool",
                content=json.dumps(
                    dict(
                        tool="update_plan",
                        success=True,
                        data=dict(steps=["Body", "Handle"], completed=1),
                    )
                ),
            ),
            dict(role="user", content="continue"),
            dict(
                role="tool",
                content=json.dumps(
                    dict(
                        tool="create_primitive",
                        success=True,
                        data=dict(object="Cup", dimensions=[1, 1, 2]),
                    )
                ),
            ),
        ]
        state = project_memory(history)
        self.assertEqual(state["remaining"], ["Handle"])
        self.assertIn("Cup", state["assets"])
        self.assertNotIn("assets", project_memory(history[:2]))
        self.assertNotIn("changes", state)

    def test_industrial_studio_available_once(self):
        from registry import agent_tools

        for prompt in ("speaker grille", "product shot of a bottle and speaker grille"):
            names = [t["function"]["name"] for t in agent_tools(prompt, True, False)]
            self.assertEqual(names.count("product_studio"), 1)
            self.assertNotIn("execute", names)

    def test_already_loaded_group_does_not_expand_permissions(self):
        from registry import agent_tools

        t = Turn(
            dict(messages=[], tools=agent_tools("speaker grille", True, False)),
            dict(agent_permission="Restricted"),
        )
        before = t.allowed.copy()
        call = dict(
            id="load",
            function=dict(name="load_tools", arguments='{"group":"industrial"}'),
        )
        t.begin_tools("", [call], 48)
        ok, body = t.execute(
            t.pending.pop(), lambda *_: self.fail("Unexpected dispatch")
        )
        self.assertTrue(ok, body)
        self.assertIn("create_grille", json.loads(body)["data"]["already_available"])
        t.prepare_continuation()
        self.assertEqual(before, t.allowed)

    def test_structured_checklist_labels(self):
        from turn import normalize_plan

        args = {
            "steps": [
                {"text": "Build body", "status": "done"},
                {"text": "Review", "status": "pending"},
            ]
        }
        call = dict(function=dict(name="update_plan", arguments=json.dumps(args)))
        self.assertTrue(normalize_plan(call))
        self.assertEqual(
            json.loads(call["function"]["arguments"]),
            {"steps": ["Build body", "Review"], "completed": 0},
        )
