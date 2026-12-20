"""Run in the isolated Blender session created by blender_smoke.py."""

import json
import os
import struct
from pathlib import Path

import bpy


def exercise(native):
    assert os.environ.get("KILN_ISOLATED_TEST") == "1" and bpy.app.background

    def undo():
        assert bpy.ops.ed.undo() == {"FINISHED"}

    def obj(name):
        return bpy.context.scene.objects[name]

    def act(action, **kw):
        return native("manage_object", target="TestBlock", action=action, **kw)

    native(
        "create_primitive",
        shape="cube",
        name="TestBlock",
        location=[3, 4, 7],
        bevel=0.04,
    )
    native("create_primitive", shape="cube", name="OtherBlock", location=[0, 1, 0])
    assert act("ground")["location"] == [3, 4, 1]
    undo()
    assert obj("TestBlock").location.z == 7
    assert act("rename", name="RenamedBlock")["object"] == "RenamedBlock"
    undo()
    assert obj("TestBlock")
    assert act("duplicate", name="Clone", location=[2, 2, 1])["location"] == [2, 2, 1]
    assert obj("Clone").data != obj("TestBlock").data
    undo()
    assert not bpy.context.scene.objects.get("Clone")
    assert act("parent", parent="OtherBlock")["location"] == [3, 4, 7]
    assert obj("TestBlock").parent == obj("OtherBlock")
    assert act("unparent")["location"] == [3, 4, 7]
    undo()
    assert obj("TestBlock").parent == obj("OtherBlock")
    undo()
    assert not obj("TestBlock").parent
    assert act("collection", collection="StudioProps")["collections"] == ["StudioProps"]
    undo()
    assert not bpy.data.collections.get("StudioProps")
    assert act("smooth")["smooth_faces"] == 6
    assert act("flat")["smooth_faces"] == 0
    undo()
    assert obj("TestBlock").data.polygons[0].use_smooth
    undo()
    assert not obj("TestBlock").data.polygons[0].use_smooth
    assert not act("apply_modifier", modifier="Kiln Bevel")["modifiers"]
    assert obj("TestBlock").modifiers.get("Kiln Bevel") is None
    undo()
    assert obj("TestBlock").modifiers.get("Kiln Bevel")
    for v in obj("TestBlock").data.vertices:
        v.co.x += 2
    obj("TestBlock").data.update()
    bpy.ops.ed.undo_push(message="Asymmetric geometry")
    assert act("center_origin")["location"] == [5, 4, 7]
    undo()
    assert obj("TestBlock").location.x == 3
    assert native("delete_objects", objects=["TestBlock"])["deleted"] == ["TestBlock"]
    undo()
    assert obj("TestBlock")
    native("create_primitive", shape="cube", name="ThirdBlock")
    assert native("join_objects", objects=["OtherBlock", "ThirdBlock"])["faces"] == 12
    undo()
    assert obj("ThirdBlock") and len(obj("OtherBlock").data.polygons) == 6
    before = bpy.context.scene.world.name
    for preset in ["sky", "studio", "dark"]:
        native("world_preset", preset=preset)
        assert bpy.context.scene.world.name != before
        undo()
        assert bpy.context.scene.world.name == before
    width = bpy.context.scene.render.resolution_x
    native("render_settings", engine="CYCLES", width=64, height=64, samples=1)
    undo()
    assert bpy.context.scene.render.resolution_x == width
    print("Scene management and undo passed")

    native("create_vessel", name="Showcase", location=[30, 20, 0])
    label = native("add_label", target="Showcase", text="KILN")
    native("add_area_light", location=[31, 19, 1], aim_at=[30, 20, 0.1], power=30)
    native("render_settings", engine="CYCLES", width=320, height=400, samples=1)
    assert native("frame_camera", target="Showcase")["selection_bounds_in_frame"]
    from mathutils import Vector
    from bpy_extras.object_utils import world_to_camera_view

    scene = bpy.context.scene
    product = obj("Showcase")
    ys = [
        world_to_camera_view(scene, scene.camera, product.matrix_world @ Vector(v)).y
        for v in product.bound_box
    ]
    assert 0.78 < max(ys) - min(ys) < 0.96, ys
    native("world_preset", preset="studio")
    native("render_settings", engine="CYCLES", width=64, height=64, samples=1)
    bpy.context.scene.cycles.device = "CPU"
    bpy.context.scene.cycles.use_denoising = False
    output = Path(os.environ["TMPDIR"])
    native("render_still", path=str(output / "demo.png"))
    assert (output / "demo.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    # Drive the same render job and publication code that the UI timer uses.
    from kiln.engine.still_job import describe, StillJob, projected_bounds
    from unittest.mock import patch

    boxes = projected_bounds(bpy.context, product.name)
    x0, x1, y0, y1 = boxes[product.name]
    assert 0 < x0 < x1 < 1 and 0 < y0 < y1 < 1 and label["object"] in boxes
    info = describe(bpy.context, {}, True, ["local", "vision"])
    assert info["preview"] and info["samples"] == 16
    render = scene.render
    original = (render.use_compositing, render.use_sequencer, scene.cycles.samples)
    callbacks = []
    from kiln.engine.still_job import BOX_KEY, exposure

    probe = bpy.data.images.new("Exposure test", 32, 16, float_buffer=True)
    try:
        probe.pixels.foreach_set(([1, 1, 1, 1] * 16 + [0, 0, 0, 1] * 16) * 16)
        stats = exposure(probe, dict(left=[0, 0.5, 0, 1], right=[0.5, 1, 0, 1]))
        assert stats["near_white_fraction"] == 0.5
        areas = stats["bounds_including_background"]
        assert "Bright" in areas["left"]["check"] and "Dark" in areas["right"]["check"]
    finally:
        bpy.data.images.remove(probe)
    info[BOX_KEY] = boxes
    job = StillJob(scene, info)
    with patch.object(
        bpy.app.timers, "register", lambda fn, **kw: callbacks.append(fn)
    ):
        job.start()
    assert callbacks and not job.ready
    assert callbacks[0]() is None and job.ready
    assert original == (
        render.use_compositing,
        render.use_sequencer,
        scene.cycles.samples,
    )
    assert job._complete not in bpy.app.handlers.render_complete
    meta, image = job.collect(True)
    assert product.name in meta["exposure"]["bounds_including_background"]
    assert image.startswith("data:image/png;base64,") and "send_preview_to" not in meta
    assert meta["visual_review"]
    race = output / "exclusive.png"
    job.info["path"] = str(race)
    race.write_bytes(b"existing")
    try:
        job.collect(False)
        raise AssertionError("Overwrote existing file")
    except FileExistsError:
        assert race.read_bytes() == b"existing"
    cancelled = StillJob(scene, info)
    cancelled._cancel(scene)
    cancelled.poll()
    assert cancelled.error
    print("Preview job, restoration, cancellation and exclusive publish passed")
    saved_selection = set(bpy.context.selected_objects)
    for suffix in ("glb", "gltf", "obj"):
        path = output / ("model." + suffix)
        result = native("export_model", path=str(path), objects=["Showcase"])
        assert (
            result["bytes"] == path.stat().st_size
            and set(bpy.context.selected_objects) == saved_selection
        )
        if suffix == "obj":
            assert "v " in path.read_text()
            continue
        if suffix == "glb":
            blob = path.read_bytes()
            assert blob[:4] == b"glTF"
            doc = json.loads(blob[20 : 20 + struct.unpack_from("<I", blob, 12)[0]])
        else:
            doc = json.loads(path.read_text())
            assert doc["buffers"][0]["uri"].startswith("data:")
        assert {n["name"] for n in doc["nodes"]} == {"Showcase", label["object"]}, doc[
            "nodes"
        ]
    print("CPU PNG, GLB, embedded glTF and OBJ passed")
