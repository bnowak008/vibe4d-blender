"""Bounded mesh operations, editable paths and procedural finishes for Kiln."""

import bmesh
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view


def make_curve(data, args):
    points = args["points"]
    if any(a == b for a, b in zip(points, points[1:])):
        raise ValueError("Adjacent curve points must differ")
    data.dimensions = "3D"
    data.bevel_depth = args["radius"]
    data.bevel_resolution = 4
    data.use_fill_caps = True
    spline = data.splines.new(args.get("style", "BEZIER"))
    if spline.type == "BEZIER":
        spline.bezier_points.add(len(points) - 1)
        for knot, point in zip(spline.bezier_points, points):
            knot.co = point
            knot.handle_left_type = knot.handle_right_type = "AUTO"
    else:
        spline.points.add(len(points) - 1)
        for knot, point in zip(spline.points, points):
            knot.co = (*point, 1)


def extrude(obj, args):
    if obj.data.users != 1 or not obj.data.is_editable or obj.data.shape_keys:
        raise ValueError(
            "Extrusion needs a single-user editable mesh without shape keys"
        )
    if not args.get("distance"):
        raise ValueError("Specify a nonzero extrusion distance")
    bm = bmesh.new()
    try:
        bm.from_mesh(obj.data)
        bm.faces.ensure_lookup_table()
        index = args.get("face")
        if index is None:
            face = max(bm.faces, key=lambda f: f.calc_center_median().z)
        elif index >= len(bm.faces):
            raise ValueError("Base mesh face index out of range")
        else:
            face = bm.faces[index]
        if not face.normal.length:
            raise ValueError("Face has no normal")
        offset = face.normal * args["distance"]
        geom = bmesh.ops.extrude_face_region(bm, geom=[face, *face.edges, *face.verts])[
            "geom"
        ]
        verts = [v for v in geom if isinstance(v, bmesh.types.BMVert)]
        bmesh.ops.translate(bm, verts=verts, vec=offset)
        bm.normal_update()
        bm.to_mesh(obj.data)
        obj.data.update()
    finally:
        bm.free()


def modify(obj, args, context):
    action = args["action"]
    if not obj.is_editable or not obj.data.polygons:
        raise ValueError("Choose an editable object with faces")
    options = {
        "extrude": {"distance", "face"},
        "array": {"count", "offset"},
        "subdivide": {"levels"},
        "bevel": {"width"},
        "boolean": {"cutter", "operation"},
    }
    if set(args) - options[action] - {"action", "target"}:
        raise ValueError(f"Use {sorted(options[action])} for {action}")
    if action == "extrude":
        extrude(obj, args)
        return
    levels = args.get("levels", 1)
    count = args.get("count", 2)
    factor = {"subdivide": 4**levels, "array": count, "bevel": 12, "boolean": 1}[action]
    current = obj.evaluated_get(context.evaluated_depsgraph_get()).data
    if max(len(current.vertices), len(current.polygons)) * factor > 750000:
        raise ValueError("Projected mesh is too dense. Reduce the modifier settings.")
    if action == "array" and not any(args.get("offset", ())):
        raise ValueError("Specify a nonzero local XYZ offset")
    cutter = None
    if action == "boolean":
        cutter = context.view_layer.objects.get(args.get("cutter", ""))
        if (
            not cutter
            or cutter == obj
            or cutter.type != "MESH"
            or not cutter.is_editable
            or not cutter.visible_get()
        ):
            raise ValueError("Choose another visible editable mesh as cutter")
        if obj.data.get("kiln_label_slot") or cutter.data.get("kiln_label_slot"):
            raise ValueError(
                "Labels are open surfaces. Revise the label with add_label instead."
            )
        if any(getattr(m, "object", None) == obj for m in cutter.modifiers):
            raise ValueError("Cutter depends on the target")
    kind = "SUBSURF" if action == "subdivide" else action.upper()
    mod = obj.modifiers.new("Kiln " + action.title(), kind)
    try:
        if action == "subdivide":
            mod.levels = mod.render_levels = levels
        elif action == "bevel":
            mod.width = args.get("width", 0.01)
            mod.segments = 3
        elif action == "array":
            mod.count = count
            mod.use_relative_offset = False
            mod.use_constant_offset = True
            mod.constant_offset_displace = args["offset"]
        else:
            mod.operation = args.get("operation", "DIFFERENCE")
            mod.object = cutter
            mod.solver = "EXACT"
        evaluated = obj.evaluated_get(context.evaluated_depsgraph_get()).data
        if not evaluated.polygons:
            raise ValueError("Modifier produced an empty mesh")
        if cutter:
            cutter.display_type = "WIRE"
            cutter.hide_render = True
    except Exception:
        obj.modifiers.remove(mod)
        raise


def review(obj, context):
    mesh = obj.evaluated_get(context.evaluated_depsgraph_get())
    data = mesh.data
    info = dict(
        object=obj.name,
        dimensions=list(mesh.dimensions),
        vertices=len(data.vertices),
        faces=len(data.polygons),
        materials=[m.name for m in data.materials if m],
        modifiers=[m.name for m in obj.modifiers],
        render_hidden=obj.hide_render,
    )
    if len(data.loops) <= 600000:
        bm = bmesh.new()
        try:
            bm.from_mesh(data)
            info["non_manifold_edges"] = sum(not e.is_manifold for e in bm.edges)
            info["degenerate_faces"] = sum(f.calc_area() == 0 for f in bm.faces)
        finally:
            bm.free()
    else:
        info["topology"] = "Skipped dense mesh"
    camera = context.scene.camera
    if camera and camera.data.type in {"PERSP", "ORTHO"}:
        points = [
            world_to_camera_view(context.scene, camera, mesh.matrix_world @ Vector(v))
            for v in mesh.bound_box
        ]
        info["render_camera"] = camera.name
        info["bounds_in_frame"] = all(
            0 <= x <= 1
            and 0 <= y <= 1
            and camera.data.clip_start <= z <= camera.data.clip_end
            for x, y, z in points
        )
    return info


def surface(mat, shader, args):
    """Generated coordinates keep surface detail independent of UV availability."""
    style = args.get("surface", "smooth")
    if style == "smooth":
        return
    nodes, links = mat.node_tree.nodes, mat.node_tree.links

    def new(kind, x, y):
        node = nodes.new("ShaderNode" + kind)
        node.location = (x, y)
        return node

    tex = new("TexCoord", -1130, 50)
    mapping = new("Mapping", -920, 50)
    links.new(tex.outputs["Generated"], mapping.inputs["Vector"])
    mapping.inputs["Scale"].default_value = {
        "scratches": (1, 55, 55),
        "brushed": (1, 1, 80),
    }.get(style, (1, 1, 1))
    wave = style == "fingerprints"
    noise = new("TexWave" if wave else "TexNoise", -675, 50)
    links.new(mapping.outputs[0], noise.inputs["Vector"])
    if wave:
        noise.wave_type = "RINGS"
        noise.rings_direction = "Z"
        noise.inputs["Distortion"].default_value = 6
    noise.inputs["Scale"].default_value = args.get(
        "texture_scale",
        {"grain": 95, "scratches": 6, "brushed": 5, "fingerprints": 18, "smudges": 4}[
            style
        ],
    )
    noise.inputs["Detail"].default_value = 3
    ramp = new("ValToRGB", -445, 50)
    links.new(noise.outputs["Fac"], ramp.inputs[0])
    strength = args.get("strength", 0.32)
    for elem, pos, delta in zip(
        ramp.color_ramp.elements,
        (0.65, 0.72) if style == "scratches" else (0.25, 0.75),
        (-0.25, 0.5),
    ):
        elem.position = pos
        value = min(1, max(0, mat.roughness + delta * strength))
        elem.color = (value, value, value, 1)
    links.new(ramp.outputs["Color"], shader.inputs["Roughness"])
    if style not in {"smudges", "fingerprints"}:
        bump = new("Bump", -160, -265)
        bump.inputs["Strength"].default_value = strength
        bump.inputs["Distance"].default_value = 0.00015
        bump.invert = style == "scratches"
        links.new(ramp.outputs[0], bump.inputs["Height"])
        links.new(bump.outputs[0], shader.inputs["Normal"])
