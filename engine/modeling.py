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
    if args["action"] == "extrude" and not args.get("distance"):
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
        if args["action"] == "inset":
            width = args.get("width", 0)
            if not 0 < width < min(edge.calc_length() for edge in face.edges) / 2:
                raise ValueError(
                    "Inset width must be positive and less than half the shortest face edge"
                )
            bmesh.ops.inset_individual(
                bm,
                faces=[face],
                thickness=width,
                depth=args.get("distance", 0),
                use_even_offset=True,
            )
            bm.normal_update()
            if any(f.calc_area() == 0 for f in bm.faces):
                raise ValueError("Inset collapsed a face. Use a smaller width.")
            bm.to_mesh(obj.data)
            obj.data.update()
            return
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


def broken_faces(mesh):
    if len(mesh.loops) > 350000:
        return None
    return sum(p.area <= 0 for p in mesh.polygons)


def modify(obj, args, context):
    action = args["action"]
    if not obj.is_editable or not obj.data.polygons:
        raise ValueError("Choose an editable object with faces")
    options = {
        "extrude": {"distance", "face"},
        "inset": {"width", "face", "distance"},
        "mirror": {"axis"},
        "solidify": {"width"},
        "array": {"count", "offset"},
        "subdivide": {"levels"},
        "bevel": {"width", "segments"},
        "boolean": {"cutter", "operation"},
    }
    if set(args) - options[action] - {"action", "target"}:
        raise ValueError(f"Use {sorted(options[action])} for {action}")
    if action in ("extrude", "inset"):
        extrude(obj, args)
        return
    levels = args.get("levels", 1)
    count = args.get("count", 2)
    factor = {
        "mirror": 2,
        "solidify": 5,
        "subdivide": 4**levels,
        "array": count,
        "bevel": max(12, args.get("segments", 3) ** 2 * 2),
        "boolean": 1,
    }[action]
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
    from .assets import revising

    prior = broken_faces(current) if revising() else None
    mod = obj.modifiers.new("Kiln " + action.title(), kind)
    try:
        if action == "mirror":
            mod.use_axis = tuple(args.get("axis", "X") == axis for axis in "XYZ")
        elif action == "solidify":
            mod.thickness = args.get("width", 0.001)
            mod.offset = -1
            mod.use_even_offset = True
        elif action == "subdivide":
            mod.levels = mod.render_levels = levels
        elif action == "bevel":
            mod.width = args.get("width", 0.01)
            mod.segments = args.get("segments", 3)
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
        if prior is not None:
            after = broken_faces(evaluated)
            if after is not None and after > prior:
                raise ValueError(
                    "Rolled back modifier that added zero-area faces. Try smaller settings."
                )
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
        array_counts={m.name: m.count for m in obj.modifiers if m.type == "ARRAY"},
        render_hidden=obj.hide_render,
    )
    from .interiors import describe

    info.update(describe(obj))
    if len(data.loops) <= 600000:
        bm = bmesh.new()
        try:
            bm.from_mesh(data)
            info["non_manifold_edges"] = sum(not e.is_manifold for e in bm.edges)
            info["degenerate_faces"] = sum(f.calc_area() == 0 for f in bm.faces)
            info["loose_vertices"] = sum(not v.link_edges for v in bm.verts)
            info["inconsistent_edges"] = sum(
                e.is_manifold and not e.is_contiguous for e in bm.edges
            )
            if (
                bm.faces
                and not info["non_manifold_edges"]
                and not info["inconsistent_edges"]
            ):
                info["signed_volume"] = (
                    bm.calc_volume(signed=True)
                    * mesh.matrix_world.to_3x3().determinant()
                )
            heights = [(mesh.matrix_world @ v.co).z for v in bm.verts]
            if heights:
                info["world_z_range"] = [min(heights), max(heights)]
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


def loft(mesh, args):
    """Closed elliptical sections with continuous twist and optional longitudinal ribs."""
    import math

    sections = args["sections"]
    if any(x <= 0 or y <= 0 for x, y, z in sections) or any(
        a[2] >= b[2] for a, b in zip(sections, sections[1:])
    ):
        raise ValueError("Supply positive X/Y radii at strictly increasing heights")
    ribs = args.get("ribs", 0)
    depth = args.get("depth", 0.05) if ribs else 0
    count = max(64, ribs * 8)
    twist = math.radians(args.get("twist", 0))
    z0 = sections[0][2]
    span = sections[-1][2] - z0
    verts = []
    faces = []

    def ring(x, y, z):
        start = len(verts)
        rotation = twist * (z - z0) / span
        c, s = math.cos(rotation), math.sin(rotation)
        for i in range(count):
            t = math.tau * i / count
            k = 1 + depth * math.cos(ribs * t)
            u, v = x * k * math.cos(t), y * k * math.sin(t)
            verts.append((u * c - v * s, u * s + v * c, z))
            if start:
                a, b = start + i, start + (i + 1) % count
                faces.append((a - count, b - count, b, a))

    ring(*sections[0])
    for a, b in zip(sections, sections[1:]):
        turns = abs(twist) * (b[2] - a[2]) / span
        steps = max(1, math.ceil(turns * max(12, ribs * 2) / math.pi))
        for j in range(1, steps + 1):
            ring(*(u + (v - u) * j / steps for u, v in zip(a, b)))
    # Triangles keep scalloped, concave end caps planar.
    for end, offset in enumerate((0, len(verts) - count)):
        center = len(verts)
        verts.append((0, 0, verts[offset][2]))
        for i in range(count):
            a, b = offset + i, offset + (i + 1) % count
            faces.append((center, a, b) if end else (center, b, a))
    mesh.from_pydata(verts, [], faces)
    for face in mesh.polygons:
        face.use_smooth = len(face.vertices) == 4
    mesh.update()


def natural_finish(mat, shader, args):
    """Procedural albedo and relief with no external texture dependencies."""
    preset = args.get("preset")
    if preset not in {"oak", "walnut", "linen", "plaster", "marble"}:
        return
    tree = mat.node_tree
    link = tree.links.new

    def node(kind, x, y):
        n = tree.nodes.new("ShaderNode" + kind)
        n.location = (x, y)
        return n

    wood = preset in {"walnut", "oak"}
    tex = node("TexCoord", -1280, -430)
    mapping = node("Mapping", -1080, -430)
    link(tex.outputs["Object"], mapping.inputs["Vector"])
    mapping.inputs["Scale"].default_value = (
        args.get("grain_axis", (0.9, 9, 12)) if wood else (1, 1, 1)
    )
    noise = node("TexNoise", -850, -430)
    link(mapping.outputs[0], noise.inputs["Vector"])
    noise.inputs["Scale"].default_value = args.get(
        "texture_scale", {"marble": 1.9, "linen": 175, "plaster": 45}.get(preset, 4)
    )
    noise.inputs["Detail"].default_value = 5
    noise.inputs["Distortion"].default_value = 0.35 if wood else 0.1
    factor = noise.outputs["Fac"]
    if preset == "linen":
        weave = node("Math", -425, -815)
        weave.operation = "MULTIPLY"
        for i, axis in enumerate(("X", "Z")):
            wave = node("TexWave", -680, -845 - 420 * i)
            wave.bands_direction = axis
            wave.inputs["Scale"].default_value = args.get("texture_scale", 180)
            wave.inputs["Distortion"].default_value = 1.5
            link(mapping.outputs[0], wave.inputs["Vector"])
            link(wave.outputs["Fac"], weave.inputs[i])
        factor = weave.outputs[0]
        shader.inputs["Sheen Weight"].default_value = 0.28
    ramp = node("ValToRGB", -540, -430)
    link(factor, ramp.inputs[0])
    stops = {
        "marble": [
            (0.24, 1.04),
            (0.455, 0.92),
            (0.473, 0.3),
            (0.482, 0.79),
            (0.503, 1.05),
            (0.64, 0.93),
            (0.68, 0.79),
            (0.72, 0.99),
        ],
        "plaster": [(0.22, 0.87), (0.8, 1.09)],
        "linen": [(0, 0.79), (0.9, 1.12)],
    }.get(
        preset,
        [
            (0.2, 0.42),
            (0.41, 0.71),
            (0.46, 0.54),
            (0.48, 0.89),
            (0.63, 1.05),
            (0.75, 0.74),
        ],
    )
    elements = ramp.color_ramp.elements
    elements.remove(elements[1])
    for i, (pos, brightness) in enumerate(stops):
        point = elements.new(pos) if i else elements[0]
        point.position = pos
        point.color = (*(min(1, x * brightness) for x in mat.diffuse_color[:3]), 1)
    link(ramp.outputs[0], shader.inputs["Base Color"])
    if args.get("surface", "smooth") == "smooth":
        bump = node("Bump", -200, -480)
        bump.inputs["Strength"].default_value = args.get("strength", 0.19)
        bump.inputs["Distance"].default_value = (
            0.00012 if preset in {"linen", "marble"} else 0.0007
        )
        link(factor, bump.inputs["Height"])
        link(bump.outputs[0], shader.inputs["Normal"])


def layered_finish(mat, shader, args):
    """Local-unit grain, tint and roughness. Preserve optional wear and normal chains."""
    preset = args.get("preset")
    if preset == "brushed_metal":
        brushed_finish(mat, shader, args)
        return
    if preset not in {"anodized", "patina", "enamel", "leather", "rubber"}:
        return
    nodes, links = mat.node_tree.nodes, mat.node_tree.links

    def node(kind, x, y):
        n = nodes.new("ShaderNode" + kind)
        n.location = (x, y)
        return n

    coords = node("TexCoord", -1400, -720)
    mapping = node("Mapping", -1150, -720)
    links.new(coords.outputs["Object"], mapping.inputs["Vector"])
    mapping.inputs["Scale"].default_value = (
        (1, 1, 28) if preset == "anodized" else (1, 1, 1)
    )
    macro = node("TexNoise", -900, -690)
    links.new(mapping.outputs[0], macro.inputs[0])
    macro.inputs["Scale"].default_value = {
        "patina": 9,
        "rubber": 50,
        "enamel": 70,
        "leather": 24,
        "anodized": 35,
    }[preset]
    macro.inputs["Detail"].default_value = 5
    ramp = node("ValToRGB", -600, -650)
    a, b = ramp.color_ramp.elements
    a.position, b.position = (0.48, 0.56) if preset == "patina" else (0.24, 0.8)
    base = mat.diffuse_color[:3]
    a.color = (
        *(c * (0.6 if preset in {"leather", "patina"} else 0.89) for c in base),
        1,
    )
    b.color = (
        (0.04, 0.28, 0.21, 1)
        if preset == "patina"
        else (*(min(1, c * 1.1) for c in base), 1)
    )
    links.new(macro.outputs["Fac"], ramp.inputs[0])
    links.new(ramp.outputs[0], shader.inputs["Base Color"])
    if preset == "enamel":
        a.color = (*(c * 0.97 for c in base), 1)
        b.color = (*(min(1, c * 1.03) for c in base), 1)
        shader.inputs["Coat Weight"].default_value = args.get("coat", 0.6)
        shader.inputs["Coat Roughness"].default_value = 0.14
    if preset == "leather":
        shader.inputs["Sheen Weight"].default_value = 0.15
    if preset == "patina":
        mask = node("MapRange", -580, -970)
        for key, value in (
            ("From Min", 0.48),
            ("From Max", 0.56),
            ("To Min", mat.metallic),
            ("To Max", 0.03),
        ):
            mask.inputs[key].default_value = value
        links.new(macro.outputs["Fac"], mask.inputs[0])
        links.new(mask.outputs[0], shader.inputs["Metallic"])
    if not shader.inputs["Roughness"].is_linked:
        rough = node("MapRange", -325, -785)
        spread = 0.035 if preset == "enamel" else 0.12
        rough.inputs["To Min"].default_value = max(0, mat.roughness - spread)
        rough.inputs["To Max"].default_value = min(
            1, mat.roughness + (0.45 if preset == "patina" else spread)
        )
        links.new(macro.outputs["Fac"], rough.inputs[0])
        links.new(rough.outputs[0], shader.inputs["Roughness"])
    fine = node("TexVoronoi" if preset == "leather" else "TexNoise", -880, -1180)
    if preset == "leather":
        fine.feature = "DISTANCE_TO_EDGE"
    fine.inputs["Scale"].default_value = args.get(
        "texture_scale",
        {"patina": 220, "enamel": 490, "leather": 850, "rubber": 1450, "anodized": 410}[
            preset
        ],
    )
    links.new(mapping.outputs[0], fine.inputs["Vector"])
    bump = node("Bump", -270, -1150)
    bump.inputs["Strength"].default_value = args.get(
        "strength", 0.29 if preset == "leather" else 0.14
    )
    bump.inputs["Distance"].default_value = {
        "leather": 0.00022,
        "rubber": 0.00008,
        "enamel": 0.000034,
        "patina": 0.00031,
        "anodized": 0.00002,
    }[preset]
    links.new(fine.outputs[0], bump.inputs["Height"])
    normal = shader.inputs["Normal"]
    if normal.is_linked:
        links.new(normal.links[0].from_socket, bump.inputs["Normal"])
    links.new(bump.outputs[0], normal)


def brushed_finish(mat, shader, args):
    """Directional machined finish with fine grooves in local object coordinates."""
    nodes, links = mat.node_tree.nodes, mat.node_tree.links

    def node(kind, x, y):
        n = nodes.new("ShaderNode" + kind)
        n.location = (x, y)
        return n

    coords = node("TexCoord", -1400, -760)
    scale = node("VectorMath", -1170, -760)
    scale.operation = "MULTIPLY"
    scale.inputs[1].default_value = (0.018, 0.8, 1)
    links.new(coords.outputs["Object"], scale.inputs[0])
    noise = node("TexNoise", -940, -760)
    noise.inputs["Scale"].default_value = args.get("texture_scale", 1800)
    noise.inputs["Detail"].default_value = 2
    links.new(scale.outputs[0], noise.inputs["Vector"])
    shade = node("ValToRGB", -660, -640)
    for point, gain in zip(shade.color_ramp.elements, (0.84, 1.08)):
        point.color = (*(min(1, c * gain) for c in mat.diffuse_color[:3]), 1)
    links.new(noise.outputs["Fac"], shade.inputs[0])
    links.new(shade.outputs[0], shader.inputs["Base Color"])
    if not shader.inputs["Roughness"].is_linked:
        rough = node("MapRange", -390, -880)
        rough.inputs["To Min"].default_value = max(0, mat.roughness - 0.18)
        rough.inputs["To Max"].default_value = min(1, mat.roughness + 0.18)
        links.new(noise.outputs["Fac"], rough.inputs[0])
        links.new(rough.outputs[0], shader.inputs["Roughness"])
    bump = node("Bump", -150, -1080)
    bump.inputs["Distance"].default_value = 0.000018
    bump.inputs["Strength"].default_value = args.get("strength", 0.23)
    links.new(noise.outputs["Fac"], bump.inputs["Height"])
    normal = shader.inputs["Normal"]
    if normal.is_linked:
        links.new(normal.links[0].from_socket, bump.inputs["Normal"])
    links.new(bump.outputs[0], normal)
    (
        shader.inputs.get("Anisotropic") or shader.inputs["Anisotropic IOR Level"]
    ).default_value = 0.52
