"""Offline Blender integration tests. Invoked inside the layout rollback fixture."""

import bpy
import bmesh
from mathutils.bvhtree import BVHTree


def exercise(native):
    scene = bpy.context.scene

    def closed(name):
        bm = bmesh.new()
        try:
            bm.from_mesh(scene.objects[name].data)
            assert all(e.is_contiguous for e in bm.edges), name
            assert all(f.calc_area() > 0 for f in bm.faces), name
            assert bm.calc_volume(signed=True) > 0, name
            return BVHTree.FromBMesh(bm)
        finally:
            bm.free()

    native("create_grille", name="Vent", rows=3, columns=3)
    tree = closed("Vent")
    assert tree.ray_cast((0, -1, 0.1), (0, 1, 0))[0] is None
    assert tree.ray_cast((0, -1, 0.002), (0, 1, 0))[0] is not None
    native("create_grille", revise="Vent", pattern="round", rows=6)
    closed("Vent")
    native(
        "create_sweep",
        name="Horn",
        path=[[0, 0, 0, 0.14], [0, 0.25, 0.4, 0.1], [0.25, 0.3, 0.75, 0.005]],
    )
    closed("Horn")
    horn = native("review_mesh", target="Horn")
    assert horn["base_z"] < 0 and abs(horn["base_z"] - horn["world_z_range"][0]) < 1e-6
    count = len(bpy.data.metaballs)
    native("create_organic", name="Form", blobs=[[0, 0, 0, 1], [0.5, 0, 0.25, 0.7]])
    assert len(bpy.data.metaballs) == count
    closed("Form")
    for preset in (
        "brushed_metal",
        "enamel",
        "patina",
        "leather",
        "anodized",
        "rubber",
    ):
        native("set_material", target="Horn", preset=preset)
        shader = next(
            n
            for n in scene.objects["Horn"].active_material.node_tree.nodes
            if n.type == "BSDF_PRINCIPLED"
        )
        assert all(
            shader.inputs[k].is_linked for k in ("Normal", "Roughness", "Base Color")
        )
    native("create_primitive", shape="cube", name="InsetTest")
    native("modify_mesh", target="InsetTest", action="inset", width=0.1, distance=-0.1)
    closed("InsetTest")
    info = native(
        "mount_part", target="Vent", host="InsetTest", side="front", offset=[0.25, 0]
    )
    assert info["parent"] == "InsetTest" and abs(info["world_origin"][0] - 0.25) < 1e-5
    native("move_object", target="InsetTest", location=[0.5, 0, 0])
    assert abs(scene.objects["Vent"].matrix_world.translation.x - 0.75) < 1e-5
    moved = native("move_object", target="Vent", location=[1.2, 0.25, 0.3])
    assert moved["parent"] == "InsetTest" and abs(moved["location"][0] - 1.2) < 1e-5
    assert abs(scene.objects["Vent"].matrix_world.translation.x - 1.2) < 1e-5
    info = native(
        "mount_part", target="Vent", host="InsetTest", side="front", offset=[0, 0]
    )
    assert abs(info["world_origin"][0] - 0.5) < 1e-5
    native("modify_mesh", target="InsetTest", action="bevel", width=0.005, segments=6)
    assert scene.objects["InsetTest"].modifiers[-1].segments == 6
    shot = native("frame_camera", target="InsetTest", direction=[0, -1, 0])
    assert shot["sampled_parts"]["Vent"]["visible_rays"] > 0, shot
    native("move_object", target="Vent", location=[0.5, 0, 0])
    shot = native("frame_camera", target="InsetTest", direction=[0, -1, 0])
    assert shot["sampled_parts"]["Vent"]["visible_rays"] == 0, shot
    fix = native("inspect_layout", target="Vent", reference="InsetTest")[
        "if_flush_front"
    ]
    native("move_object", target="Vent", location=fix["location"])
    shot = native("frame_camera", target="InsetTest", direction=[0, -1, 0])
    assert shot["sampled_parts"]["Vent"]["visible_rays"] > 0, shot
    placed = native(
        "place_relative",
        target="Vent",
        reference="InsetTest",
        relation="above",
        gap=0.02,
    )
    assert placed["parent"] == "InsetTest"
    pair = native("inspect_layout", target="Vent", reference="InsetTest")
    assert abs(pair["bounds_gap_xyz"][2] - 0.02) < 1e-5
    native("modify_mesh", target="InsetTest", action="mirror", axis="Y")
    native("create_primitive", shape="plane", name="Sheet")
    thick = native("modify_mesh", target="Sheet", action="solidify", width=0.03)
    assert thick["non_manifold_edges"] == 0
    print(
        "Grille apertures, organic and swept forms, hard surface edits and layered materials passed"
    )
