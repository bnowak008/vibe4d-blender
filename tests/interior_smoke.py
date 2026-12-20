"""Geometry, revision and undo checks for native interiors."""

import os
import bpy
import bmesh
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def exercise(native):
    assert os.getenv("KILN_ISOLATED_TEST") == "1" and bpy.app.background
    scene = bpy.context.scene
    from kiln.engine.tools import tools_manager

    def closed(name):
        obj = scene.objects[name]
        bm = bmesh.new()
        try:
            bm.from_mesh(obj.data)
            assert all(e.is_manifold and e.is_contiguous for e in bm.edges)
            assert all(f.calc_area() > 0 for f in bm.faces)
            assert bm.calc_volume(signed=True) > 0
            return BVHTree.FromBMesh(bm)
        finally:
            bm.free()

    def through(tree, x, z):
        return tree.ray_cast(Vector((x, -3, z)), Vector((0, 1, 0)))[0] is None

    before = set(scene.objects.keys())
    native(
        "create_wall",
        name="Opening",
        opening="arch",
        opening_width=2,
        opening_height=2.4,
        location=[0, 2, 0],
    )
    tree = closed("Opening")
    assert through(tree, 0, 0.1) and through(tree, 0, 2.3)
    assert not through(tree, 0.9, 2.3) and not through(tree, 1.2, 1)
    native(
        "create_wall",
        revise="Opening",
        opening="rectangle",
        sill=0.7,
        opening_height=1.3,
    )
    tree = closed("Opening")
    assert through(tree, 0.9, 1.8) and not through(tree, 0, 0.3)
    original = scene.objects["Opening"].data
    assert not tools_manager.handle_tool_call(
        "create_wall", dict(revise="Opening", offset=10), bpy.context
    )[0]
    assert scene.objects["Opening"].data == original
    native(
        "create_furniture",
        name="OakSeat",
        kind="chair",
        cushion=[0.5, 0.2, 0.1],
        rotation_degrees=30,
    )
    closed("OakSeat")
    chair = scene.objects["OakSeat"]
    assert len(chair.material_slots) == 3
    linen = chair.data.materials[2]
    native("create_furniture", revise="OakSeat", width=0.62)
    assert abs(chair.dimensions.x - 0.62) < 1e-5 and chair.data.materials[2] == linen
    assert abs(chair.rotation_euler.z - 0.523599) < 1e-5
    assert native("review_mesh", target=chair.name)["parameters"]["kind"] == "chair"
    native("create_plant", name="Foliage", height=1, location=[1, 0, 0], seed=8)
    closed("Foliage")
    native("create_plant", revise="Foliage", style="grass", leaves=16)
    closed("Foliage")
    framing = native("frame_camera", target="OakSeat", include=["Foliage"])
    assert framing["selection_bounds_in_frame"]
    from kiln.engine.still_job import projected_bounds

    assert set(projected_bounds(bpy.context, ["Foliage", "OakSeat"])) == {
        "Foliage",
        "OakSeat",
    }
    for preset in ("walnut", "plaster", "linen", "marble", "oak"):
        native("set_material", target="OakSeat", preset=preset)
        shader = next(
            n
            for n in chair.active_material.node_tree.nodes
            if n.type == "BSDF_PRINCIPLED"
        )
        assert (
            shader.inputs["Base Color"].is_linked and shader.inputs["Normal"].is_linked
        )
    chair.data.vertices[0].co.z += 0.1
    assert not tools_manager.handle_tool_call(
        "create_furniture", dict(revise=chair.name, width=1), bpy.context
    )[0]
    for _ in range(12):
        assert bpy.ops.ed.undo() == {"FINISHED"}
    assert set(bpy.context.scene.objects.keys()) == before
    print(
        "Native interiors, through openings, group framing, procedural finishes and undo passed"
    )
