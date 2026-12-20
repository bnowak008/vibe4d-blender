"""Editable furniture, wall and botanical meshes in local coordinates."""

import array
import hashlib
import json
import math
import random

import bmesh
import bpy
from mathutils import Vector

from .bottle import revolve
from .registry import FINISHES

from .landscape import grass, rock

from .forms import grille, organic, sweep


def furniture(mesh, args):
    kind = args.get("kind", "table")
    w, d, h = {
        "table": (1.55, 0.82, 0.75),
        "chair": (0.49, 0.48, 0.46),
        "bench": (1.25, 0.43, 0.45),
    }[kind]
    w, d, h = args.get("width", w), args.get("depth", d), args.get("height", h)
    scale = min(w, d, h)
    leg = 0.115 * scale
    thick = 0.076 * scale
    cushion = "cushion" in args
    if cushion and kind == "table":
        raise ValueError("Cushions are for benches or chairs")
    seat = h - (0.14 * scale if cushion else 0)
    x, y = w / 2 - leg, d / 2 - leg
    wood = args.get("wood", "oak")
    materials = [dict(preset=wood), dict(preset=wood, grain_axis=(11, 9, 0.9))]
    bm = bmesh.new()

    def board(center, size, bevel, slot=0, taper=1):
        # Bevel each part independently so joints remain editable as mesh islands.
        part = bmesh.new()
        try:
            bmesh.ops.create_cube(part, size=1)
            for v in part.verts:
                k = taper if v.co.z < 0 else 1
                v.co = Vector(
                    (v.co.x * size[0] * k, v.co.y * size[1] * k, v.co.z * size[2])
                ) + Vector(center)
            part.normal_update()
            bmesh.ops.bevel(
                part,
                geom=list(part.edges),
                offset=bevel,
                segments=5,
                profile=0.5,
                clamp_overlap=True,
            )
            verts = {v: bm.verts.new(v.co) for v in part.verts}
            for f in part.faces:
                face = bm.faces.new([verts[v] for v in f.verts])
                face.material_index = slot
        finally:
            part.free()

    try:
        board((0, 0, seat - thick / 2), (w, d, thick), thick * 0.27)
        base = seat - thick
        for sign in (-1, 1):
            for other in (-1, 1):
                board(
                    (sign * x, other * y, base / 2),
                    (leg, leg, base),
                    leg * 0.12,
                    1,
                    0.63,
                )
            board(
                (0, sign * y, base - leg * 0.52),
                (2 * x - leg, leg * 0.52, leg * 1.04),
                leg * 0.08,
            )
            board(
                (sign * x, 0, base - leg * 0.52),
                (leg * 0.52, 2 * y - leg, leg * 1.04),
                leg * 0.08,
            )
        if kind == "chair":
            back = scale * 0.91
            for i in range(-2, 3):
                board(
                    (x * i / 2, y, seat + back * 0.45),
                    (leg * 0.57, leg * 0.54, back * 0.9),
                    leg * 0.17,
                    1,
                )
            board((0, y, seat + back * 0.9), (w, leg, back * 0.22), leg * 0.32)
        if cushion:
            materials.append(dict(preset="linen", color=args["cushion"]))
            inset = leg * 1.6 if kind == "chair" else 0
            board(
                (0, -inset / 2, (h + seat) / 2),
                (w - 0.035 * scale, d - inset - 0.035 * scale, h - seat),
                0.062 * scale,
                2,
            )
        bm.normal_update()
        bm.to_mesh(mesh)
    finally:
        bm.free()
    return materials


def wall(mesh, args):
    """Tile the front in XZ, then bridge only boundary edges to the back."""
    width, height, depth = (
        args.get("width", 4),
        args.get("height", 2.8),
        args.get("thickness", 0.16),
    )
    shape = args.get("opening", "none")
    points = {}
    faces = []
    boundary = set()

    def panel(a, b, lo, top_a, top_b, lo_b=None):
        face = []
        for point in (
            (a, lo),
            (b, lo if lo_b is None else lo_b),
            (b, top_b),
            (a, top_a),
        ):
            face.append(points.setdefault(point, len(points)))
        faces.append(face)
        for edge in zip(face, face[1:] + face[:1]):
            if edge[::-1] in boundary:
                boundary.remove(edge[::-1])
            else:
                boundary.add(edge)

    if shape == "none":
        if any(
            key in args for key in ("sill", "opening_height", "opening_width", "offset")
        ):
            raise ValueError("Choose rectangle or arch for opening dimensions")
        panel(-width / 2, width / 2, 0, height, height)
    else:
        offset = args.get("offset", 0)
        radius = args.get("opening_width", 1.2) / 2
        sill = args.get("sill", 0)
        top = sill + args.get("opening_height", 2.2)
        spring = top - (radius if shape == "arch" else 0)
        left, right = offset - radius, offset + radius
        if min(width / 2 - abs(offset) - radius, height - top, spring - sill) < 0.015:
            raise ValueError(
                "Leave 0.015 clearance at the sides and top and enough height for the arch"
            )
        levels = [0, spring, height]
        if sill:
            levels.insert(1, sill)
            panel(left, right, 0, sill, sill)
        for a, b in ((-width / 2, left), (right, width / 2)):
            for z1, z2 in zip(levels, levels[1:]):
                panel(a, b, z1, z2, z2)
        curve = [(left, spring)]
        if shape == "arch":
            for i in range(1, 49):
                t = math.pi * i / 49
                curve.append(
                    (offset - radius * math.cos(t), spring + radius * math.sin(t))
                )
        curve.append((right, spring))
        for (a, z1), (b, z2) in zip(curve, curve[1:]):
            panel(a, b, z1, height, height, z2)
    n = len(points)
    verts = [(x, y, z) for y in (-depth / 2, depth / 2) for x, z in points]
    back = [tuple(i + n for i in reversed(face)) for face in faces]
    sides = [(b, a, a + n, b + n) for a, b in sorted(boundary)]
    mesh.from_pydata(verts, [], faces + back + sides)
    return [dict(preset="plaster", color=args.get("color", FINISHES["plaster"][0]))]


def plant(mesh, args):
    rng = random.Random(args.get("seed", 42))
    height = args.get("height", 0.85)
    count = args.get("leaves", 22)
    verts, faces, slots = [], [], []

    def append(v, f, slot):
        start = len(verts)
        verts.extend(v)
        faces.extend(tuple(start + i for i in face) for face in f)
        slots.extend([slot] * len(f))

    for slot, section in enumerate(
        (
            [
                (0, 0),
                (0.105, 0),
                (0.113, 0.006),
                (0.116, 0.014),
                (0.149, 0.203),
                (0.152, 0.208),
                (0.152, 0.224),
                (0.149, 0.23),
                (0.136, 0.23),
                (0.131, 0.225),
                (0.131, 0.208),
                (0.105, 0.032),
                (0, 0.032),
            ],
            [(0, 0.038), (0.102, 0.038), (0.129, 0.202), (0.122, 0.208), (0, 0.212)],
        )
    ):
        append(*revolve([(r, z, 0) for r, z in section], 64), slot)
    grass = args.get("style") == "grass"
    for i in range(count):
        angle = i * 2.39996 + rng.uniform(-0.25, 0.25)
        out = Vector((math.cos(angle), math.sin(angle), 0))
        side = Vector((-out.y, out.x, 0))
        up = Vector((0, 0, 1))
        age = i / (count - 1)
        length = rng.uniform(0.83, 1.15) * (0.09 + 0.36 * age)
        rise = (0.79 - 0.56 * age) * rng.uniform(0.87, 1.05)
        width = rng.uniform(0.012, 0.022) if grass else rng.uniform(0.047, 0.084)
        curl = rng.uniform(-0.08, 0.08)

        def axis(t):
            return (
                out * (0.038 + length * t**1.45)
                + side * (curl * t * t)
                + up * (0.193 + rise * t + age * 0.19 * math.sin(math.pi * t))
            )

        # Stems and pointed folded leaves are separate closed surfaces.
        for blade in ((True,) if grass else (False, True)):
            part, polys = [], []
            rings, segments = (24, 16) if blade else (12, 8)
            for j in range(rings + 1):
                u = j / rings
                t = u if grass else (0.41 + u * 0.59 if blade else u * 0.46)
                center = axis(t)
                normal = (axis(t + 0.001) - center).cross(side).normalized()
                radius = (
                    width * math.sin(math.pi * u) ** 0.78 * (1.22 - 0.5 * u) + 0.0005
                    if blade
                    else 0.004 * (1 - 0.55 * u)
                )
                for k in range(segments):
                    theta = math.tau * k / segments
                    x = math.cos(theta)
                    y = math.sin(theta)
                    bend = (0.31 * x * x + 0.035 * abs(x)) if blade else 0
                    part.append(
                        center
                        + side * (x * radius)
                        + normal * (radius * (y * (0.052 if blade else 1) + bend))
                    )
                    if j:
                        a = j * segments + k
                        b = j * segments + (k + 1) % segments
                        polys.append((a - segments, b - segments, b, a))
            polys.extend(
                [
                    tuple(reversed(range(segments))),
                    tuple(range(rings * segments, len(part))),
                ]
            )
            append(part, polys, 2 + (i % 3 if blade else 0))
    vertical = height / max(p[2] for p in verts)
    mesh.from_pydata(
        [(x * height, y * height, z * vertical) for x, y, z in verts], [], faces
    )
    for f, slot in zip(mesh.polygons, slots):
        f.material_index = slot
        f.use_smooth = True
    green = args.get("leaf_color", [0.075, 0.245, 0.046])
    return [
        dict(preset="plaster", color=args.get("pot_color", [0.59, 0.205, 0.082])),
        dict(preset="matte", color=[0.055, 0.024, 0.009], surface="grain"),
    ] + [
        dict(
            preset="plastic",
            roughness=0.46,
            coat=0.12,
            color=[min(1, c * k) for c in green],
        )
        for k in (0.51, 0.79, 1.13)
    ]


GENERATORS = {
    "create_grille": grille,
    "create_sweep": sweep,
    "create_organic": organic,
    "create_grass": grass,
    "create_rock": rock,
    "create_wall": wall,
    "create_furniture": furniture,
    "create_plant": plant,
}
TOOLS = frozenset(GENERATORS)


def signature(mesh):
    """Detect direct edits before replacing a generated mesh."""
    digest = hashlib.sha256()
    for values, prop, size, kind in (
        (mesh.vertices, "co", 3, "f"),
        (mesh.edges, "vertices", 2, "i"),
        (mesh.loops, "vertex_index", 1, "i"),
        (mesh.polygons, "material_index", 1, "i"),
    ):
        buf = array.array(kind, [0]) * (len(values) * size)
        values.foreach_get(prop, buf)
        digest.update(buf)
    return digest.hexdigest()


def describe(obj):
    if obj.type != "MESH" or obj.data.get("kiln_generator") not in TOOLS:
        return {}
    try:
        settings = json.loads(obj.data.get("kiln_parameters", "{}"))
    except (ValueError, TypeError):
        return {}
    return dict(
        generator=obj.data["kiln_generator"],
        parameters=settings,
        base_z=(
            min((obj.matrix_world @ v.co).z for v in obj.data.vertices)
            if obj.data.get("kiln_generator") in {"create_sweep", "create_organic"}
            and obj.data.vertices
            else obj.matrix_world.translation.z
        ),
    )


def build(tool, args, context, material_settings, validate):
    target = None
    if "revise" in args:
        target = context.view_layer.objects.get(args["revise"])
        if (
            not target
            or target.type != "MESH"
            or not target.visible_get()
            or not target.is_editable
            or target.data.users != 1
            or target.data.shape_keys
            or target.data.get("kiln_generator") != tool
            or target.modifiers
        ):
            raise ValueError(
                "Choose a visible matching Kiln design without modifiers or shared data"
            )
        if (
            target.data.get("kiln_signature") != signature(target.data)
            or target.data.uv_layers
            or target.vertex_groups
            or target.data.animation_data
        ):
            raise ValueError(
                "The generated mesh has been edited. Revise a fresh design to keep custom work intact."
            )
        if args.get("name", target.name) != target.name:
            raise ValueError("Revise retains the current name.")
        if "location" in args:
            from .layout_tools import move

            if set(args) <= {"revise", "location", "name"}:
                move(target, args["location"], context)
                return
            raise ValueError(
                "Use move_object separately to change position before revising geometry."
            )
        args = {**json.loads(target.data["kiln_parameters"]), **args}
    if tool == "create_wall" and args.get("opening") == "none":
        for k in ("sill", "offset", "opening_width", "opening_height"):
            args.pop(k, None)
    validate(tool, args, context)
    name = (
        target.name
        if target
        else args.get(
            "name",
            "Kiln "
            + args.get(
                "kind", "table" if tool == "create_furniture" else tool[7:]
            ).title(),
        )
    )
    mesh = bpy.data.meshes.new(name)
    mats = []
    new = None
    try:
        specs = GENERATORS[tool](mesh, args)
        mesh.update()
        mesh["kiln_generator"] = tool
        mesh["kiln_parameters"] = json.dumps(
            {
                k: v
                for k, v in args.items()
                if k not in {"location", "revise", "name", "rotation_degrees"}
            }
        )
        keys = [json.dumps(spec, sort_keys=True) for spec in specs]
        mesh["kiln_finishes"] = json.dumps(keys)
        prior = json.loads(target.data["kiln_finishes"]) if target else []
        for i, spec in enumerate(specs):
            if (
                target
                and i < len(prior)
                and keys[i] == prior[i]
                and i < len(target.data.materials)
                and target.data.materials[i]
            ):
                mesh.materials.append(target.data.materials[i])
                continue
            preset = spec["preset"]
            color, metallic, roughness = FINISHES[preset]
            mat = bpy.data.materials.new(name + " " + preset.title())
            mats.append(mat)
            mat["kiln_generated"] = True
            material_settings(
                mat,
                dict(
                    {"color": color, "metallic": metallic, "roughness": roughness},
                    **spec
                ),
                glass=preset == "glass",
            )
            mesh.materials.append(mat)
        mesh["kiln_signature"] = signature(mesh)
        if target:
            old = target.data
            target.data = mesh
        else:
            new = bpy.data.objects.new(name, mesh)
            new.location = args.get("location", (0, 0, 0))
            context.collection.objects.link(new)
            context.view_layer.update()
            if not new.visible_get():
                raise ValueError("Choose a visible collection")
            new.select_set(True)
            if not new.select_get():
                raise ValueError("Choose a selectable collection")
            for other in context.selected_objects:
                if other != new:
                    other.select_set(False)
            context.view_layer.objects.active = new
        if "rotation_degrees" in args:
            (target or new).rotation_euler.z = math.radians(args["rotation_degrees"])
    except Exception:
        if new:
            bpy.data.objects.remove(new, do_unlink=True)
        if target and target.data == mesh:
            target.data = old
        bpy.data.meshes.remove(mesh)
        for mat in mats:
            bpy.data.materials.remove(mat)
        raise
    if target and not old.users:
        previous = list(old.materials)
        bpy.data.meshes.remove(old)
        for mat in set(previous):
            if mat and not mat.users and mat.get("kiln_generated"):
                bpy.data.materials.remove(mat)
