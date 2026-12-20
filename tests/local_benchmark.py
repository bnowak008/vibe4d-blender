"""Run only via local_benchmark.sh. Restricted live loopback agent with a fixed render harness."""

import os, json, time
from pathlib import Path
import bpy
import kiln
from kiln.engine import assets
from kiln.engine.tools import tools_manager
from kiln.api.turn import Turn
from kiln.api.enhanced_openrouter_client import enhanced_openrouter_client as client
from kiln.llm.request_builder import LLMRequestBuilder
from kiln.utils.storage import config_storage

assert (
    bpy.app.background
    and os.getenv("KILN_ISOLATED_TEST") == "1"
    and not bpy.data.filepath
)
kiln.register()
case = os.environ["KILN_CASE"]
out = Path(os.environ["KILN_RESULTS"]) / case
prompts = {
    "speaker": "Make a compact retro portable speaker. Rounded teal enamel case, contrasting front metal vent grille, two knobs on top and a curved brown leather carry handle. Fit the parts together.",
    "bottle": "Create a clear beer bottle half empty with amber beer and exactly one gold crown cap leaning against its right side. Use create_vessel then bottle_details.",
    "garden": "Build a small garden vignette with a potted plant, 3 separate grey rocks named Rock1 through Rock3 and a patch of green grass. Keep the plant visible.",
    "mug": "Create a glazed ceramic coffee mug with a curved handle, foot and rolled rim.",
    "perfume": "Build an elegant perfume bottle with a gold cap, glass body and readable LUNE label.",
    "chair": "Create an oak dining chair with four legs and a backrest.",
    "keyboard": "Model a mechanical keyboard with 60 keys on a beveled case.",
    "fan": "Create a vintage three-blade desk fan with a wire guard.",
    "camera": "Make a DSLR camera with a zoom lens, shutter button and molded grip.",
    "engine": "Model a motorcycle engine with a finned cylinder and exhaust pipe.",
    "study": "Create a furnished Victorian study with a desk, bookshelf and reading chair.",
    "creature": "Create a stylized fantasy creature with curved horns, eyes, wings and a tail.",
}
round_limit = int(os.getenv("KILN_ROUNDS", "24"))
if not 1 <= round_limit <= client.MAX_TOOL_ROUNDS:
    raise ValueError(f"Choose 1 to {client.MAX_TOOL_ROUNDS} rounds")
prompt = (
    prompts[case]
    + f" Use native tools only. Stage with lights and frame the complete subject using frame_camera. Do not render or export. Finish in {round_limit} rounds."
)
cfg = dict(
    type="openai_compat",
    base_url="http://localhost:8080/v1",
    agent_permission="Restricted",
    fast_response=True,
    quality=os.getenv("KILN_QUALITY", "High"),
)
assert config_storage.save_provider_config(cfg)
ok, models, error = client.fetch_models()
assert ok and models, error
model = os.getenv("KILN_MODEL") or models[0]["id"]
cfg.update(model=model, manual_model=True)
assert config_storage.save_provider_config(cfg)
ctx = bpy.context
for obj in list(ctx.scene.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
ctx.scene.kiln_current_chat_id = "eval"
ctx.scene.render.resolution_x = ctx.scene.render.resolution_y = 480
ctx.scene.render.resolution_percentage = 100
request = LLMRequestBuilder.build_openrouter_request(
    ctx, prompt, model=model, include_history=False
)
turn = Turn(request, config_storage.load_provider_config())
assert "execute" not in turn.allowed and turn.permission == "Restricted"
started = time.monotonic()
report = dict(
    case=case,
    round_limit=round_limit,
    prompt=prompt,
    model=model,
    quality=turn.quality,
    calls=[],
    skipped=0,
    first_change_s=None,
    completed=False,
)


def dispatch(name, args):
    before = {o.session_uid for o in ctx.scene.objects}
    with assets.project("eval", case.title()):
        success, result = tools_manager.handle_tool_call(name, args, ctx)
    if report["first_change_s"] is None and any(
        o.session_uid not in before and o.type == "MESH" for o in ctx.scene.objects
    ):
        report["first_change_s"] = round(time.monotonic() - started, 2)
    return success, result


try:
    for i in range(round_limit + 1):
        turn.read(client._open_response)
        while True:
            kind, value = turn.events.get_nowait()
            if kind in ("done", "tools", "error"):
                break
        if kind == "error":
            raise ValueError(value)
        if kind == "done":
            report["completed"] = True
            break
        turn.begin_tools(*value, round_limit)
        while turn.pending:
            call = turn.pending.pop(0)
            if call["function"]["name"] == "update_plan":
                print("CHECKLIST", call["function"]["arguments"][:500], flush=True)
            success, body = turn.execute(call, dispatch)
            report["skipped"] += int(bool(json.loads(body).get("skipped")))
            report["calls"].append([call["function"]["name"], success])
            print("BENCH", body[:200], flush=True)
        if turn.stop_reason:
            raise ValueError(turn.stop_reason)
        turn.prepare_continuation()
except Exception as exc:
    report["error"] = str(exc)[:300]
report["seconds"] = round(time.monotonic() - started, 2)
report["failures"] = sum(not ok for _, ok in report["calls"]) - report["skipped"]
meshes = [o for o in ctx.scene.objects if o.type == "MESH"]
checks = {
    "mesh": bool(meshes),
    "camera": bool(ctx.scene.camera),
    "light": any(o.type == "LIGHT" for o in ctx.scene.objects),
    "organized": bool(meshes)
    and all(
        any(c.get("kiln_project") == "eval" for c in o.users_collection) for o in meshes
    ),
}
if case == "bottle":
    caps = [o for o in meshes if o.get("kiln_part") == "Crown"]
    checks.update(
        half_beer=any(
            o.data.get("fill_fraction") == 0.5 and o.data.get("drink") == "beer"
            for o in meshes
        ),
        single_right_cap=len(caps) == 1
        and caps[0].data.get("side") == "right"
        and not caps[0].modifiers,
    )
if case == "speaker":
    from kiln.engine import layout_tools

    panels = [o for o in meshes if o.data.get("kiln_generator") == "create_grille"]
    views = (
        layout_tools.camera_parts(ctx, ctx.scene.camera, panels)
        if ctx.scene.camera
        else {}
    )
    report["panel_visibility"] = views
    checks["visible_grille"] = any(r["visible_rays"] > 0 for r in views.values())
    handles = [o for o in meshes if o.data.get("kiln_generator") == "create_sweep"]

    def supported(part):
        for o in meshes:
            if o == part or o.hide_render or o.get("kiln_studio_target"):
                continue
            try:
                pair = layout_tools.inspect(part, o, ctx)
            except ValueError:
                continue
            distance = pair["sampled_clearance_upper_bound"]
            if pair["surfaces_intersect"] or (
                distance is not None and distance < 0.0001
            ):
                return True
        return False

    checks["sweep_contact"] = any(supported(o) for o in handles) if handles else None
    checks["apertures"] = any(
        o.data.get("kiln_generator") == "create_grille" for o in meshes
    )
    checks["handle"] = any(
        o.data.get("kiln_generator") == "create_sweep" for o in meshes
    ) or any(o.type == "CURVE" for o in ctx.scene.objects)
if case == "garden":
    checks["rocks"] = (
        sum(o.data.get("kiln_generator") == "create_rock" for o in meshes) == 3
    )
    checks["grass"] = any(
        o.data.get("kiln_generator") == "create_grass" and len(o.data.vertices) > 300
        for o in meshes
    )
    checks["plant"] = any(
        o.data.get("kiln_generator") == "create_plant" for o in meshes
    )
report["checks"] = checks
report["human_review"] = {
    "silhouette": None,
    "material_realism": None,
    "prompt_match": None,
}
out.with_suffix(".json").write_text(json.dumps(report, indent=2) + "\n")
if ctx.scene.camera and meshes:
    ctx.scene.render.engine = "CYCLES"
    ctx.scene.cycles.device = "CPU"
    ctx.scene.cycles.samples = 12
    ctx.scene.render.filepath = str(out.with_suffix(".png"))
    bpy.ops.render.render(write_still=True)
kiln.unregister()
