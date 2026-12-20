"""Measured bottle inserts in vessel-local coordinates. No scene operators."""

import math
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

SEGMENTS = 96


def vessel_profile(style, radius, height):
    neck, shoulder, throat = {
        "bottle": (0.37, 0.54, 0.81),
        "jar": (0.86, 0.8, 0.91),
        "vase": (0.53, 0.35, 0.86),
    }[style]
    # Coordinates are fractions of body radius and overall height.
    profile = [
        (0.22, 0.024),
        (0.55, 0.016),
        (0.79, 0.002),
        (0.85, 0),
        (0.89, 0),
        (0.935, 0.003),
        (0.97, 0.01),
        (0.992, 0.022),
        (1, 0.038),
        (1, 0.055),
        (0.996, 0.07),
        (0.996, shoulder),
    ]
    for i in range(1, 25):
        t = i / 24
        blend = t * t * (3 - 2 * t)
        profile.append(
            (0.996 + (neck - 0.996) * blend, shoulder + (throat - shoulder) * t)
        )
    inner = [(r - 0.065, z) for r, z in reversed(profile[10:])]
    profile.extend(
        [
            (neck, 0.926),
            (neck + 0.012, 0.932),
            (neck + 0.037, 0.938),
            (neck + 0.04, 0.944),
            (neck + 0.011, 0.953),
            (neck + 0.01, 0.965),
            (neck + 0.07, 0.975),
            (neck + 0.079, 0.982),
            (neck + 0.079, 0.99),
            (neck + 0.061, 0.997),
            (neck + 0.036, 1),
            (neck - 0.031, 1),
            (neck - 0.056, 0.997),
            (neck - 0.065, 0.991),
            (neck - 0.065, 0.926),
        ]
    )
    # Trace the inside in reverse, down to a raised interior floor.
    profile.extend(inner)
    profile.extend(
        [
            (0.925, 0.055),
            (0.908, 0.043),
            (0.872, 0.035),
            (0.79, 0.032),
            (0.55, 0.044),
            (0.22, 0.052),
        ]
    )
    return [
        (0, height * 0.025, 0),
        *((r * radius, z * height, 0) for r, z in profile),
        (0, height * 0.053, 0),
    ]


def interior(obj):
    mesh = obj.data
    axis = obj.matrix_world.to_3x3()
    if any(abs(axis[i][j] - int(i == j)) > 1e-5 for i in range(3) for j in range(3)):
        raise ValueError("Use an upright vessel with original rotation and scale")
    radius = max(v[0] for v in obj.bound_box)
    height = max(v[2] for v in obj.bound_box)
    profile = vessel_profile("bottle", radius, height)
    if (
        radius <= 0
        or height <= 0
        or obj.modifiers
        or mesh.shape_keys
        or len(mesh.vertices) != (len(profile) - 2) * SEGMENTS + 2
        or len(mesh.polygons) != (len(profile) - 1) * SEGMENTS
    ):
        raise ValueError("Use an unmodified create_vessel bottle")
    # Check the original shape too, so legacy bottles work without custom properties.
    expected, _ = revolve(profile, SEGMENTS)
    if any(
        (v.co - point).length > max(radius, height) * 1e-6
        for v, point in zip(mesh.vertices, expected)
    ):
        raise ValueError("Expected an unmodified Kiln longneck bottle")
    inner = []
    for r, z, _ in reversed(profile):
        inner.append((r, z))
        if z == height:
            break
    return radius, inner


def revolve(profile, n):
    verts, faces = [], []
    for r, z, amplitude in profile:
        start = len(verts)
        if not r:
            verts.append(Vector((0, 0, z)))
        else:
            for i in range(n):
                angle = math.tau * i / n
                rad = r + amplitude * math.cos(21 * angle)
                verts.append(Vector((rad * math.cos(angle), rad * math.sin(angle), z)))
        if start:
            for i in range(n):
                a, b = start - n + i, start - n + (i + 1) % n
                faces.append(
                    (0, b + n, a + n)
                    if start == 1
                    else (a, b, b + n, a + n) if r else (a, b, start)
                )
    return verts, faces


def volume(profile):
    # Signed frusta include the raised center (punt) and 96-sided cross sections.
    return (
        SEGMENTS
        * math.sin(math.tau / SEGMENTS)
        / 6
        * sum(
            (b - a) * (r * r + r * s + s * s)
            for (r, a), (s, b) in zip(profile, profile[1:])
        )
    )


def liquid(profile, fraction):
    capacity = volume(profile)
    low, high = profile[0][1], profile[-1][1]
    for _ in range(36):
        z = (low + high) / 2
        cut = next(i for i, (_, h) in enumerate(profile) if h > z)
        r, a = profile[cut - 1]
        s, b = profile[cut]
        edge = r + (s - r) * (z - a) / (b - a)
        # Tiny separation prevents coincident interfaces. Curve the contact line.
        section = [(r * 0.9999, h + edge * 0.0001) for r, h in profile[:cut]]
        section.extend(
            (edge * k, z + edge * (rise - 0.016))
            for k, rise in [
                (0.9999, 0.016),
                (0.997, 0.008),
                (0.99, 0.003),
                (0.97, 0.0005),
                (0.93, 0),
                (0, 0),
            ]
        )
        if volume(section) < capacity * fraction:
            low = z
        else:
            high = z
    if abs(volume(section) / capacity - fraction) > 1e-5:
        raise ValueError("Fill is below the raised base of this bottle")
    verts, faces = revolve([(r, h, 0) for r, h in section], SEGMENTS)
    return (
        verts,
        faces,
        dict(fill_fraction=fraction, level_z=section[-1][1], capacity=capacity),
    )


def crown(obj, radius, side):
    # Underside, folded corrugated skirt, rolled shoulder and stamped top.
    profile = [
        (0, 0.12, 0),
        (0.73, 0.12, 0),
        (0.80, 0.10, 0),
        (0.84, 0.045, 0.006),
        (0.86, -0.07, 0.022),
        (0.94, -0.22, 0.057),
        (0.948, -0.228, 0.057),
        (0.96, -0.223, 0.057),
        (0.965, -0.21, 0.057),
        (0.89, -0.06, 0.022),
        (0.865, 0.065, 0.006),
        (0.835, 0.124, 0),
        (0.79, 0.15, 0),
        (0.74, 0.151, 0),
        (0.69, 0.142, 0),
        (0.65, 0.14, 0),
        (0, 0.14, 0),
    ]
    verts, faces = revolve(profile, 168)
    radial = Vector((1 if side == "right" else -1, -0.67, 0)).normalized()
    rotation = (radial + Vector((0, 0, 0.48))).to_track_quat("Z", "Y")
    verts = [rotation @ (v * (radius * 0.47)) for v in verts]
    ground = min(v.z for v in verts)
    for v in verts:
        v.z -= ground
    wall = BVHTree.FromObject(obj, bpy.context.evaluated_depsgraph_get(), deform=False)

    def placed(offset):
        return [v + radial * offset for v in verts]

    def intersects(offset):
        return wall.overlap(BVHTree.FromPolygons(placed(offset), faces))

    lo, hi = radius, radius * 2
    if not intersects(lo) or intersects(hi):
        raise ValueError("Could not bracket cap contact with the bottle wall")
    for _ in range(22):
        mid = (lo + hi) / 2
        if intersects(mid):
            lo = mid
        else:
            hi = mid
    verts = placed(hi)
    return (
        verts,
        faces,
        dict(side=side, wall_gap_max=hi - lo, ground_gap=min(v.z for v in verts)),
    )


def condensation(obj, radius, count, seed):
    """Scatter a deterministic set of small beads along the external glass profile."""
    import random

    rng = random.Random(seed)
    height = max(v[2] for v in obj.bound_box)
    profile = vessel_profile("bottle", radius, height)
    bands = [
        (min(v[2] for v in c.bound_box), max(v[2] for v in c.bound_box))
        for c in obj.children
        if c.type == "MESH" and c.data.get("kiln_label_slot")
    ]
    verts, faces, centers = [], [], []
    # Unit spherical mesh, subsequently flattened in the surface normal direction.
    unit, polys = revolve(
        [
            (
                math.sin(math.pi * j / 8) if j not in (0, 8) else 0,
                -math.cos(math.pi * j / 8),
                0,
            )
            for j in range(9)
        ],
        12,
    )
    for _ in range(count * 12):
        z = rng.uniform(0.06, 0.92) * height
        size = radius * (0.004 + 0.024 * rng.random() ** 3)
        if any(a - 2 * size < z < b + 2 * size for a, b in bands):
            continue
        i = next(i for i, (_, h, _) in enumerate(profile) if h > z)
        r, a, _ = profile[i - 1]
        s, b, _ = profile[i]
        t = rng.uniform(0, math.tau)
        radial = Vector((math.cos(t), math.sin(t), 0))
        tangent = Vector((-radial.y, radial.x, 0))
        normal = (radial + Vector((0, 0, (r - s) / (b - a)))).normalized()
        vertical = normal.cross(tangent)
        center = (
            radial * (r + (s - r) * (z - a) / (b - a))
            + Vector((0, 0, z))
            + normal * (size * 0.12)
        )
        if any(
            (p - center).length_squared < (1.28 * (size + other)) ** 2
            for p, other in centers
        ):
            continue
        centers.append((center, size))
        start = len(verts)
        stretch = rng.uniform(1, 1.26)
        verts.extend(
            center
            + size * (v.x * tangent + v.y * stretch * vertical + v.z * 0.69 * normal)
            for v in unit
        )
        faces.extend(tuple(start + j for j in face) for face in polys)
        if len(centers) == count:
            break
    if not centers:
        raise ValueError("No exposed glass available for droplets")
    return verts, faces, dict(droplets=len(centers), seed=seed)


def finish(obj, args, context, material_settings):
    radius, profile = interior(obj)
    specs = {}
    if "fill_fraction" in args:
        specs["Liquid"] = liquid(profile, args["fill_fraction"])
    if "cap" in args:
        specs["Crown"] = crown(obj, radius, args["cap"])
    if "droplets" in args:
        specs["Condensation"] = condensation(
            obj, radius, args["droplets"], args.get("seed", 42)
        )
    if not specs or ("drink" in args and "Liquid" not in specs):
        raise ValueError(
            "Supply fill_fraction for a drink, cap for a leaning cap, or both"
        )
    staged = []
    try:
        for kind, (verts, faces, info) in specs.items():
            matches = [c for c in obj.children if c.get("kiln_part") == kind]
            child = matches[0] if matches else None
            if child and (
                len(matches) > 1
                or child.type != "MESH"
                or child.modifiers
                or child.constraints
                or child.animation_data
                or not child.matrix_basis.is_identity
                or not child.matrix_parent_inverse.is_identity
                or child.library
            ):
                raise ValueError(
                    "Inspect duplicate or edited " + kind + " before updating"
                )
            mesh = bpy.data.meshes.new(kind)
            mat = bpy.data.materials.new(kind)
            staged.append([mesh, mat, child, child.data if child else None])
            mesh.from_pydata(verts, [], faces)
            mesh.update()
            for face in mesh.polygons:
                face.use_smooth = True
            if kind == "Condensation":
                material_settings(mat, dict(transmission=1, ior=1.333, roughness=0.035))
            elif kind == "Liquid":
                drink = args.get(
                    "drink", child.data.get("drink", "beer") if child else "beer"
                )
                info["drink"] = drink
                material_settings(mat, dict(transmission=1, ior=1.336, roughness=0.022))
                if drink != "water":
                    tree = mat.node_tree
                    absorb = tree.nodes.new("ShaderNodeVolumeAbsorption")
                    absorb.inputs["Color"].default_value = (
                        (1, 0.55, 0.045, 1)
                        if drink == "beer"
                        else (0.65, 0.02, 0.08, 1)
                    )
                    absorb.inputs["Density"].default_value = (
                        1.02 if drink == "beer" else 3.6
                    ) / radius
                    out = next(n for n in tree.nodes if n.type == "OUTPUT_MATERIAL")
                    tree.links.new(absorb.outputs[0], out.inputs["Volume"])
            else:
                material_settings(
                    mat,
                    dict(
                        color=[0.86, 0.46, 0.095],
                        metallic=0.92,
                        roughness=0.26,
                        coat=0.3,
                        surface="brushed",
                        strength=0.1,
                    ),
                )
            mesh.materials.append(mat)
            for key, value in info.items():
                mesh[key] = value
        for row, kind in zip(staged, specs):
            mesh, mat, child, old = row
            if child:
                child.data = mesh
            else:
                row[2] = child = bpy.data.objects.new(obj.name + " " + kind, mesh)
                child["kiln_part"] = kind
                child.parent = obj
                context.collection.objects.link(child)
    except Exception:
        for mesh, mat, child, old in staged:
            if old and child.data == mesh:
                child.data = old
            elif child and not old:
                bpy.data.objects.remove(child, do_unlink=True)
            bpy.data.meshes.remove(mesh)
            bpy.data.materials.remove(mat)
        raise
    for _, _, _, old in staged:
        if old and not old.users:
            materials = list(old.materials)
            bpy.data.meshes.remove(old)
            for mat in materials:
                if mat and not mat.users:
                    bpy.data.materials.remove(mat)


def receipt(obj, args):
    result = {"object": obj.name}
    for child in obj.children:
        kind = child.get("kiln_part")
        if kind == "Condensation" and "droplets" in args:
            result.update(condensation=child.name, droplets=child.data["droplets"])
        if kind == "Crown" and "cap" in args:
            result.update(
                cap=child.name,
                **{k: child.data[k] for k in ("side", "wall_gap_max", "ground_gap")}
            )
        if kind == "Liquid" and "fill_fraction" in args:
            result.update(
                liquid=child.name,
                **{
                    k: child.data[k]
                    for k in ("drink", "level_z", "fill_fraction", "capacity")
                }
            )
    return result
