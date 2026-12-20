# Plan: Agent Rotate Tool (edit_selected rotation + manage_object rotate)

Status: PLANNED (unexecuted; reviewed 2026-12-19 — citations verified, four
execution defects folded in, ready). Grounded against working tree on `dev`
(dirty —
many unrelated modified/untracked files exist; commit only the files listed
here, and only with owner sign-off per project convention).

## Problem (verified)

The agent has **no tool to rotate an existing object**. Rotation is reachable
only via:

- `rotation_degrees` at creation, Z-axis only — `create_furniture`
  (engine/registry.py:86), `create_wall` (:104), `add_label` (:315).
- `keyframe_transform` with channel `rotation_euler` — animation keys, not a
  static edit (engine/registry.py:440,446).
- `execute` generated Python — blocked in Restricted mode
  (engine/registry.py:1239-1247), approval-gated in Standard.

`edit_selected` supports only `location | scale | color`
(engine/registry.py:572; operators/execution.py:42-46; engine/tools.py:74).
`manage_object` has no transform action (engine/registry.py:477-489;
engine/scene_ops.py:71-170).

## Design decisions (fixed; do not re-litigate during execution)

- **Units: degrees.** Matches `rotation_degrees` elsewhere and the
  keyframe_transform description ("Euler rotation values in degrees",
  engine/registry.py:440).
- **Value: absolute local Euler XYZ degrees** (order XYZ, the RNA default),
  pivoting around the object origin. Matches `edit_selected`'s existing
  "absolute local" contract (engine/registry.py:562) and how creation tools
  assign `rotation_euler` (engine/interiors.py:428).
- **Two coverage paths, one shared semantic:**
  1. `edit_selected` action `rotation` — always-loaded core tool (verified in
     registry: `edit_selected` appears in no `GROUPS`/`TERMS` tuple
     (engine/registry.py:1015-1035, 1036-1194), so `spec()` gives it group
     `core` (engine/registry.py:1231) and it is in every tool list; it is
     Restricted-allowed via the explicit set at engine/registry.py:1242-1247).
     Constraint: the operator requires the target to be **selected**
     (operators/execution.py:51) — fine for freshly created objects (build
     selects the created mesh, engine/build_tools.py:789-796) and for
     user-selected objects.
  2. `manage_object` action `rotate` — exact-named object regardless of
     selection (`lookup()` at engine/scene_ops.py:23-27; it must be visible and
     editable). This is the autonomous-chat path ("rotate the vase") in
     Restricted mode: `manage_object` is Restricted-eligible (in `TOOLS`, not
     in `RESTRICTED_EXCLUSIONS`, engine/registry.py:1242-1247, 1202-1208) and
     provably loadable in Restricted turns via `load_tools group=scene`
     (asserted in tests/test_turn.py:492-516).
- **No new top-level tool.** A dedicated `rotate_object` would need new GROUPS
  + TERMS + LABELS entries, its own dispatch and receipt branch, and would
  often cost a `load_tools` round trip. Rejected as higher surface for the same
  capability. (Relative-angle / world / element-bottom pivots are explicit v2
  candidates, out of scope.)
- **Undoability:** both paths run inside operators registered with
  `{'REGISTER','UNDO'}` (`KILN_OT_edit_selected`,
  operators/execution.py:39; `KILN_OT_build`, engine/build_tools.py).

## Phase 1 — `edit_selected` rotation (core path)

- [ ] 1.1 Schema (engine/registry.py:561-585, `QUERY_TOOLS[0]`):
      - `"enum": ["location", "scale", "color"]` (:572) → add `"rotation"`.
      - Description (:562): "Set absolute local location, scale or a new RGB
        material…" → "Set absolute local location, local Euler rotation in
        degrees, scale or a new RGB material…".
      - `value` description (:579): `"XYZ or linear RGB (0 to 1)"` → "XYZ
        (rotation: Euler degrees; color: RGB 0 to 1)".
- [ ] 1.2 Operator (operators/execution.py:35-72):
      - Add `import math` at top (file currently has none).
      - Enum items (:42-46): add
        `("rotation", "Rotation", "Absolute local Euler XYZ in degrees")`.
      - In `execute`, branch before the generic `setattr` (:66-67):
        `if self.action == "rotation": obj.rotation_euler = tuple(math.radians(v) for v in self.value)`
        — must be a tuple/list; a bare generator expression raises TypeError
        in mathutils. (`setattr(obj, "rotation", …)` would be an
        AttributeError — the RNA attribute is `rotation_euler`.)
- [ ] 1.3 Handler (engine/tools.py:67-97 `_edit_selected`):
      - Accept the action: `action not in ("location", "scale", "color")`
        (:74) → add `"rotation"`.
      - Animated-target guard **before** invoking the op
        (`context.scene.objects.get(target)`): if `action == "rotation"` and
        the object has a fcurve on `rotation_euler`
        (`obj.animation_data and obj.animation_data.action` and any
        `fc.data_path.startswith("rotation_euler")`), return
        `False, "Object rotation is animated. Use keyframe_transform instead."`
        (mirrors the animated guard in engine/scene_ops.py:112-113).
      - Readback (:84-85): the current `list(getattr(obj, action))` reads
        **radians** for `rotation_euler`. Map:
        `attr = "rotation_euler" if action == "rotation" else action`;
        for rotation report `[math.degrees(a) for a in obj.rotation_euler]`.
      - Verification (:86): direct `isclose` fails when Blender normalizes
        (e.g. 270 → −90). For rotation use wrap-safe compare per axis:
        `abs((a − b + 180) % 360 − 180) <= 1e-4` (keep the existing isclose for
        the other actions).
      - Receipt: extend the bounding-box condition (:88)
        `action in ("location", "scale")` → `("location", "scale", "rotation")`
        so rotating a grounded object proves the world Z range. The comment at
        :91-92 already warns the box loosens under rotation.
- [ ] 1.4 Chat receipt (ui/advanced/views/main_view.py:797-801): loop key
      tuple `("scale", "location", "color")` → add `"rotation"` so verified
      edits show `[✓ Object · rotation (0, 45, 0)]`.
- [ ] 1.5 No change needed (verified): visual-review trigger already includes
      `edit_selected` (api/turn.py:758-775); labels already exist
      (engine/registry.py:943-947); `AgentText` name set pulls from `REGISTRY`
      (api/turn.py:55); `get_object` already reports
      `"rotation": [math.degrees(r) for r in obj.rotation_euler]`
      (engine/tools.py:749) for read-back.

## Phase 2 — `manage_object` rotate (any named object)

- [ ] 2.1 Schema (engine/registry.py:470-498): action enum (:477-489) add
      `"rotate"`; add property
      `"euler": triple(-360, 360, "Local Euler XYZ degrees")` (helper at
      engine/registry.py:12-19). `manage_object` uses `placement=False` (:497),
      so no auto `name`/`location` keys to worry about. No review needed
      (`REVIEWS`, engine/registry.py:1195-1201, stays untouched).
- [ ] 2.2 Terms (engine/registry.py:1163-1180): scene `TERMS` tuple add
      `"rotat"`, `"angle"`, `"tilt"` so rotate prompts load the scene group in
      one round (do **not** add `"spin"` — it already routes to animation's
      turntable intent at engine/registry.py:1088 and modeling's lathe intent
      at :1105; `"turn"` matches nothing today, only `"turntable"` at :1086).
      Note `agent_tools()` matching is additive (`any(t in text ...)`,
      engine/registry.py:1296) — new scene terms load scene *alongside* other
      matched groups, never instead of them.
- [ ] 2.3 Execution (engine/scene_ops.py `manage()`):
      - `options` (:74-80): add `"rotate": {"euler"}` — the generic
        required/unexpected-key checks (:81-88) then validate arguments for free.
      - New `elif action == "rotate":` branch replicating only the guard line
        `if obj.constraints or obj.animation_data: raise ValueError(
        "Transform edits require an unrigged object")` (:112-113). **Do not**
        add `"rotate"` to the `{"parent", "unparent", "ground"}` set at :111 —
        that block also runs `obj.parent = None; obj.parent_type = "OBJECT"`
        (:127-128) and would silently unparent the object. Then
        `obj.rotation_euler = Euler((radians(x), radians(y), radians(z)), 'XYZ')`
        (add `Euler` to the `mathutils` import at :12 and `radians`/`degrees`
        via `import math`). Rotation is local, about the object origin;
        translation is untouched.
      - Receipt (`run_edit`, engine/scene_ops.py:250-287): generic path already
        resolves `obj = scene.objects[args["target"]]` for non-join/rename
        actions (:269-274) and the UI card prints `object · action`
        generically (ui/advanced/views/main_view.py:732-733). Add
        `if action == "rotate": info["rotation_degrees"] = [degrees(a) for a in obj.rotation_euler]`
        at the **top level** of `run_edit`, just after the
        `if obj.type == "MESH":` block closes (:283-286). The `smooth/flat`
        case at :285-286 is nested inside that MESH check; rotation also
        applies to empties/curves/text, which must still get the field.
- [ ] 2.4 Confirm dispatch needs no change (verified, do not edit):
      `build()` routes `scene_ops.EDITS` → `run_edit`
      (engine/build_tools.py:832-833) and `KILN_OT_build.execute` routes
      `scene_ops.EDITS` → `scene_ops.edit` (engine/build_tools.py:636-638,
      EDITS set at engine/scene_ops.py:14-20) — `manage_object` is already a
      member, and adding an action does not change routing. Validation runs
      automatically: `TOOLS` is rebuilt from `SCHEMAS` (engine/registry.py:555)
      and `validate()`/`validate_value()` enforce the new enum/triple bounds
      (engine/build_tools.py:18-66).

## Phase 3 — prompts, docs, tests

- [ ] 3.1 Prompt (llm/token_optimizer.py:80): "Prefer edit_selected for a
      selected object's color, scale or location." → add "rotation in degrees".
      Leave llm/request_builder.py:366 generic wording as is. Optionally add
      "scene (manage objects, rotate …)" mention at request_builder.py:389.
- [ ] 3.2 Docs (docs/local-first-build.md):
      - :180 "Scale and location are local to the object's parent." → include
        rotation; state degrees and origin pivot.
      - :182 "supports location, scale and color in Object Mode" → "location,
        rotation in degrees, scale and color".
- [ ] 3.3 Smoke test (tests/blender_smoke.py:485-508): insert
      `("rotation", [0, 0, 45])` **before** the `("location", [3, 1, 0])`
      entry (order matters: the undo/redo assertions at :503-507 assume the
      last op is the location edit). Use a **Z-only** value: the existing
      `bounding_box_world_z_range == [-1, 1]` assertion at :497 runs during
      the later location iteration, and any X/Y tilt widens the rotated box
      to ±√2 and breaks it (leave :497 untouched; Z rotation keeps it exact).
      In the loop, when `action == "rotation"`, assert
      `[math.degrees(a) for a in Cube.rotation_euler] ≈ [0, 0, 45]` and
      `result["verified"]` (already asserted), plus
      `bounding_box_world_z_range` is present for rotation (still [-1, 1]
      under Z-only rotation).
- [ ] 3.4 Offline tests (`python3 -m pytest tests/` from repo root):
      - Budget check `test_registry_and_core_schema_budget`
        (tests/test_turn.py:478-488): core JSON `//4 ≤ 1500` includes
        `edit_selected`. Measured on 2026-12-19: currently 1125/1500,
        projected ~1145 after this change — ample headroom, expect no trim.
        Rerun anyway and, if it ever fails, shorten the schema descriptions
        first (never trim other core tools).
      - Add/extend a `test_turn.py` case asserting `"rotation"` is in the
        `edit_selected` action enum and `"rotate"`/`"euler"` in the
        `manage_object` schema (mirror :478-488 iteration style).
- [ ] 3.5 Blender E2E (`sh tests/verify.sh`, needs Blender on PATH): runs unit
      tests, builds the ZIP, and exercises `tests/blender_smoke.py` with
      simulated model responses.

## Acceptance criteria

- Restricted mode: `edit_selected {target, action:"rotation", value:[0,0,45]}`
  on a selected object returns `verified: true`, is undone by one Ctrl+Z, and
  survives redo (blender_smoke covers this; manual spot-checks may use any
  axis).
- Restricted mode: after `load_tools {group:"scene"}` (or when TERMS hit),
  `manage_object {target:"Vase", action:"rotate", euler:[0,-90,0]}` rotates an
  unselected visible object and its receipt carries `rotation_degrees`.
- Requesting `rotation` on an object with animated `rotation_euler` fails with
  the `keyframe_transform` hint and changes nothing.
- `pytest tests/` green; `sh tests/verify.sh` green where Blender is
  available; report honestly when the Blender half was not run.

## Validation log

- 2026-12-19 — Plan review: all ~40 code citations re-verified against the
  working tree and found accurate. Four execution defects folded in: generator
  vs tuple assignment (1.2), unparent trap in the manage() guard (2.3),
  receipt nesting inside the MESH block (2.3), and the smoke-test bounding-box
  assertion at blender_smoke.py:497 (3.3, now Z-only). Core schema budget
  measured 1125/1500 (projected ~1145 after change). Ready for implementation.

## Out of scope / v2 candidates

- Relative rotation (`+45° around Z`), pivot modes (`world`, `bottom`,
  another object), quaternion input — would justify a dedicated
  `rotate_object` tool with its own group entry and TERMS.
- Sibling transform gaps found during analysis (separate plans):
  hide/show in viewport/render, `apply_transform`, mirror copies
  (`geometry_pattern` is linear/radial only), non-area lights
  (sun/point/spot), non-transform property keyframes, animation/video output.
- Note: `.agent/plans/README.md` references a nonexistent
  `.agent/rules/plans.md`; this file follows the existing plan style instead.
