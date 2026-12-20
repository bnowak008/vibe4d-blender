"""Exercise evaluated geometry, reference encoding, and prompt rollback together."""

import os
import bpy


def exercise(native):
    from kiln.utils import checkpoints
    from kiln.utils.history_manager import history_manager as history
    from kiln.ui.advanced import reference

    c = bpy.context
    assert bpy.app.background and os.getenv("KILN_ISOLATED_TEST") == "1"
    chat = history.get_current_chat_id(c)
    before = history.snapshot_messages(c)
    objects = set(c.scene.objects.keys())
    images = set(bpy.data.images.keys())
    path = os.path.join(
        os.environ["KILN_TEST_ROOT"], "docs", "preview", "half-empty-live.png"
    )
    image = reference.load(path)
    request = {"messages": [{"role": "user", "content": "match the reference"}]}
    from kiln.engine.registry import REGISTRY, agent_tools

    request["tools"] = agent_tools("Create a relief", True, False)
    assert "reference_mesh" not in [t["function"]["name"] for t in request["tools"]]
    image.attach(request)
    assert request["tools"][-1]["function"]["name"] == "reference_mesh"
    assert request["messages"][0]["content"][1]["image_url"]["url"].startswith(
        "data:image/png;base64,"
    )
    assert max(image.width, image.height) <= 1280 and images == set(
        bpy.data.images.keys()
    )
    image.preview.cleanup()

    def checkpoint(key):
        assert checkpoints.capture(key)
        history.add_messages(
            c,
            [
                dict(role="user", message_id=key, content="create " + key),
                dict(role="assistant", content="OK"),
            ],
        )

    checkpoint("forms")
    from kiln.engine.reference_mesh import review, MeshJob

    settings = dict(mode="relief", size=0.5, name="Plaque")
    details, uri = review(request, settings)
    assert details["processing"] == "Blender only"
    with MeshJob(uri, settings).stage():
        native("reference_mesh", **settings)
    info = native("review_mesh", target="Plaque")
    assert (
        info["non_manifold_edges"] == info["inconsistent_edges"] == 0
        and info["signed_volume"] > 0
    ), info
    assert abs(max(info["dimensions"]) - 0.5) < 1e-5
    assert "Reference" in c.scene.objects["Plaque"].data.color_attributes
    # Exercise the asynchronous bridge path without requiring model weights.
    import time
    from unittest.mock import patch
    from kiln.engine import reference_mesh as ref

    fixture = ref.validate_geometry(
        dict(
            vertices=[[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]],
            triangles=[[0, 2, 1], [0, 1, 3], [1, 2, 3], [2, 0, 3]],
            colors=[[0.1, 0.4, 0.7]] * 4,
        ),
        0.4,
    )
    settings = dict(mode="triposr", size=0.4, name="BridgeFixture")
    with patch.dict(os.environ, KILN_TRIPOSR="1"), patch.object(
        ref, "reconstruct", return_value=fixture
    ):
        _, uri = review(request, settings)
        job = MeshJob(uri, settings)
        deadline = time.monotonic() + 3
        while not job.ready and time.monotonic() < deadline:
            time.sleep(0.01)
        with job.stage():
            native("reference_mesh", **settings)
        mesh = c.scene.objects["BridgeFixture"].data
        assert (
            len(mesh.polygons) == 4
            and len(mesh.color_attributes["Reference"].data) == 4
        )
        assert abs(max(v.co.z for v in mesh.vertices) - 0.4) < 1e-5
    import runpy

    runpy.run_path(
        os.path.join(os.environ["KILN_TEST_ROOT"], "tests", "forms_smoke.py")
    )["exercise"](native)
    assert checkpoints.restore("forms") == "create forms"
    assert set(c.scene.objects.keys()) == objects
    checkpoint("layout_a")
    a, b = "Layout A", "Layout B"
    for name, y in [(a, 0), (b, 0.3)]:
        native(
            "create_primitive",
            shape="cube",
            name=name,
            dimensions=[1, 1, 1],
            location=[y / 2, y, y / 4],
        )
    overlap = native("inspect_layout", target=a, reference=b)
    assert overlap["surfaces_intersect"] and overlap["possible_intersections"]
    native("create_primitive", shape="cube", name="Insert", dimensions=[0.25] * 3)
    inside = native("inspect_layout", target="Insert", reference=a)
    assert (
        not inside["surfaces_intersect"]
        and inside["possible_intersections"][0]["part"] == "Insert"
    )
    info = native("mount_part", target="Insert", host=a, side="top")
    assert not info["assembly"]["possible_intersections"]
    native("create_primitive", shape="cube", name="Insert2", dimensions=[0.2] * 3)
    info = native("mount_part", target="Insert2", host=a, side="top", offset=[0.06, 0])
    assert info["assembly"]["possible_intersections"]
    scan = native("review_mesh", target=a)["assembly"]
    assert scan["pairs_checked"] == 3 and len(scan["possible_intersections"]) == 1
    native("mount_part", target="Insert2", host=a, side="top", offset=[0.32, 0])
    assert not native("review_mesh", target=a)["assembly"]["possible_intersections"]
    checkpoint("layout_b")
    native("place_relative", target=b, reference=a, relation="behind", gap=0.25)
    info = native("inspect_layout", target=b, reference=a)
    assert (
        info["bounds_separated"] and abs(info["bounds_gap_xyz"][1] - 0.25) < 1e-5
    ), info
    assert abs(info["sampled_clearance_upper_bound"] - 0.25) < 1e-5
    c.scene.camera = None
    info = native(
        "frame_camera", target=a, include=[b], composition="auto", camera="GardenCam"
    )
    assert c.scene.camera.name == "GardenCam"
    assert (
        info["selection_bounds_in_frame"] and abs(c.scene.camera.location.x) > 0.01
    ), info
    print("Testing refinement and project grouping")
    from kiln.engine import assets, refinement, still_job
    from mathutils import Matrix

    camera = c.scene.camera
    named = native(
        "frame_camera", target=a, name="GardenCam", include=[b], composition="auto"
    )
    assert named["object"] == "GardenCam" and c.scene.camera == camera
    best = refinement.BestFrame()
    assert best.record(c, [a, b])["undo_checkpoint"]
    assert not best.record(c, [a, b]).get("undo_checkpoint")
    job = still_job.StillJob(c.scene, {"orbit": still_job.orbit_pose(c, [a, b], 55)})
    job.stage_angle()
    assert c.scene.camera != camera
    job.close()
    assert c.scene.camera == camera
    bad = bpy.data.objects.new("Offscreen", camera.data)
    bad.matrix_world = Matrix.Translation((500, 0, 0)) @ camera.matrix_world
    try:
        refinement.protect_framing(c, [a, b], camera, bad)
    except ValueError:
        pass
    else:
        raise AssertionError("Clipped shot accepted")
    finally:
        bpy.data.objects.remove(bad, do_unlink=True)
    with assets.project(chat, "Garden"):
        native("create_grass", name="Grass0", blades=500, seed=1)
        native("create_grass", revise="Grass0", blades=300)
        native("create_rock", name="Rock1", seed=2)
        native("create_rock", name="Rock2", seed=3)
    native("move_object", target="Rock1", location=[1, 2, 0.01])
    assert abs(c.scene.objects["Rock1"].location.z - 0.01) < 1e-6
    native("create_rock", revise="Rock1", location=[0, 1, 0])
    assert c.scene.objects["Rock1"].location.y == 1
    grass = c.scene.objects["Grass0"]
    assert 2100 < len(grass.data.vertices) < 2300
    assert max(p.material_index for p in grass.data.polygons) == 5
    assert grass.users_collection[0].get("kiln_group") == "Vegetation/Grass"
    assert (
        c.scene.objects["Rock1"].users_collection[0]
        == c.scene.objects["Rock2"].users_collection[0]
    )
    assert native("review_mesh", target="Rock1")["signed_volume"] > 0
    assert not c.scene.objects[a].users_collection[0].get("kiln_project")
    c.scene.objects[a].select_set(True)
    assert "FINISHED" in bpy.ops.kiln.organize_assets("EXEC_DEFAULT", True)
    assert c.scene.objects[a].users_collection[0].get("kiln_project") == chat
    assert not c.scene.objects[b].users_collection[0].get("kiln_project")
    result = native(
        "geometry_pattern", pattern="linear", target=a, count=3, offset=[2, 0, 0]
    )
    assert result["vertices"] == 24, result
    result = native("geometry_pattern", pattern="radial", target=a, count=5, radius=3)
    assert result["vertices"] == 40 and len(result["modifiers"]) == 1, result
    result = native(
        "surface_relief", target=b, strength=0.1, feature_size=0.28, levels=3
    )
    assert result["vertices"] == 386 and max(result["dimensions"]) > 1, result
    assert checkpoints.restore("layout_b") == "create layout_b"
    assert (
        not c.scene.objects[a].modifiers
        and abs(c.scene.objects[b].location.y - 0.3) < 1e-5
    )
    assert history.snapshot_messages(c)[:-2] == before
    assert history.snapshot_messages(c)[-2]["message_id"] == "layout_a"
    assert checkpoints.restore("layout_a") == "create layout_a"
    assert (
        set(c.scene.objects.keys()) == objects
        and history.snapshot_messages(c) == before
    )
    assert c.scene.kiln_current_chat_id == chat and not checkpoints.available(
        "layout_b"
    )
    print("Reference, Geometry Nodes, layout, composition and prompt rollback passed")

    # A missing undo token must leave both the latest scene and its messages intact.
    old_steps = c.preferences.edit.undo_steps
    old_frame = c.scene.frame_start
    try:
        c.preferences.edit.undo_steps = 4
        checkpoint("layout_expired")
        for i in range(8):
            c.scene.frame_start = i + 1
            bpy.ops.ed.undo_push(message="Manual change")
        latest = history.snapshot_messages(c)
        try:
            checkpoints.restore("layout_expired")
        except ValueError as exc:
            assert "no longer has" in str(exc), exc
        else:
            raise AssertionError("Expected an expired checkpoint")
        assert c.scene.frame_start == 8 and history.snapshot_messages(c) == latest
        assert not checkpoints.available("layout_expired")
        history.replace_messages(c, before)
        history._persist(c)
    finally:
        c.preferences.edit.undo_steps = old_steps
        c.scene.frame_start = old_frame
