"""Bounded procedural mesh modifiers and world-space layout helpers."""

import math
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def procedural(obj, args, context):
    pattern = "pattern" in args
    key = "Kiln Pattern" if pattern else "Kiln Relief"
    existing = obj.modifiers.get(key)
    if not obj.is_editable or (
        existing
        and (
            existing.type != "NODES"
            or not existing.node_group
            or existing.node_group.get("kiln_generator") != key
        )
    ):
        raise ValueError("Choose an editable mesh without a conflicting modifier")
    if existing and existing != obj.modifiers[-1]:
        raise ValueError(
            "Move the generated modifier to the end of the stack before revising it"
        )
    if pattern:
        radial = args["pattern"] == "radial"
        if radial and ("offset" in args or args["count"] < 3 or "radius" not in args):
            raise ValueError(
                "Radial patterns need radius and at least three copies, without offset"
            )
        if not radial and (
            "radius" in args or Vector(args.get("offset", [0, 0, 0])).length < 1e-6
        ):
            raise ValueError("Linear patterns need a nonzero offset without radius")
    graph = context.evaluated_depsgraph_get()
    mesh = obj.evaluated_get(graph).data
    multiplier = args["count"] if pattern else 4 ** args.get("levels", 1)
    # Conservative for revisions. Never disable a live modifier just to estimate cost.
    if max(len(mesh.vertices), len(mesh.loops) // 3) * multiplier > 400000:
        raise ValueError("Reduce the count or subdivision level for this mesh")
    tree = bpy.data.node_groups.new(key, "GeometryNodeTree")
    mod = None
    try:
        tree["kiln_generator"] = key
        for io in ("INPUT", "OUTPUT"):
            tree.interface.new_socket(
                name="Geometry", in_out=io, socket_type="NodeSocketGeometry"
            )

        def node(kind, x, y=0):
            item = tree.nodes.new(kind)
            item.location = (x, y)
            return item

        link = tree.links.new
        source = node("NodeGroupInput", -640)
        output = node("NodeGroupOutput", 440)
        if pattern:
            points = node(
                "GeometryNodeMeshCircle" if radial else "GeometryNodeMeshLine",
                -380,
                250,
            )
            if radial:
                points.inputs["Vertices"].default_value = args["count"]
                points.inputs["Radius"].default_value = args["radius"]
            else:
                points.mode = "OFFSET"
                points.inputs["Count"].default_value = args["count"]
                points.inputs["Offset"].default_value = args["offset"]
            instances = node("GeometryNodeInstanceOnPoints", -110, 180)
            link(points.outputs["Mesh"], instances.inputs["Points"])
            link(source.outputs["Geometry"], instances.inputs["Instance"])
            realize = node("GeometryNodeRealizeInstances", 180, 180)
            link(instances.outputs["Instances"], realize.inputs["Geometry"])
            result = realize.outputs["Geometry"]
        else:
            subdiv = node("GeometryNodeSubdivideMesh", -380)
            subdiv.inputs["Level"].default_value = args.get("levels", 1)
            link(source.outputs["Geometry"], subdiv.inputs["Mesh"])
            noise = node("ShaderNodeTexNoise", -640, -230)
            noise.inputs["Scale"].default_value = 1 / args["feature_size"]
            center = node("ShaderNodeMath", -370, -230)
            center.operation = "MULTIPLY_ADD"
            center.inputs[1].default_value = args["strength"]
            center.inputs[2].default_value = -args["strength"] / 2
            link(noise.outputs["Fac"], center.inputs[0])
            normal = node("GeometryNodeInputNormal", -360, -520)
            offset = node("ShaderNodeVectorMath", -100, -220)
            offset.operation = "SCALE"
            link(normal.outputs[0], offset.inputs[0])
            link(center.outputs[0], offset.inputs["Scale"])
            position = node("GeometryNodeSetPosition", 170)
            link(offset.outputs[0], position.inputs["Offset"])
            link(subdiv.outputs["Mesh"], position.inputs["Geometry"])
            result = position.outputs["Geometry"]
        link(result, output.inputs["Geometry"])
        old = existing.node_group if existing else None
        mod = existing or obj.modifiers.new(key, "NODES")
        mod.node_group = tree
        context.view_layer.update()
        if not obj.evaluated_get(graph).data.vertices:
            raise ValueError("Generated mesh was empty")
    except Exception:
        if mod:
            if existing:
                mod.node_group = old
            else:
                obj.modifiers.remove(mod)
        bpy.data.node_groups.remove(tree)
        raise
    if old and not old.users:
        bpy.data.node_groups.remove(old)


def bounds(points):
    return [(min(axis), max(axis)) for axis in zip(*points)]


def move(obj, location, context):
    if (
        not obj.is_editable
        or (obj.parent and obj.parent_type != "OBJECT")
        or obj.constraints
        or obj.animation_data
        or any(obj.lock_location)
    ):
        raise ValueError(
            "Choose an editable unlocked mesh with no animation, constraints, bone or vertex parenting"
        )
    before = obj.location.copy()
    try:
        destination = Vector(location)
        if obj.parent:
            parent_space = obj.parent.matrix_world @ obj.matrix_parent_inverse
            destination = parent_space.inverted() @ destination
        obj.location = destination - obj.delta_location
        context.view_layer.update()
        if (obj.matrix_world.translation - Vector(location)).length > 1e-5:
            raise ValueError("Could not verify requested world location")
    except Exception:
        obj.location = before
        context.view_layer.update()
        raise


def place(obj, other, args, context, subject_bounds):
    if obj == other or other in obj.children_recursive:
        raise ValueError("Choose a reference outside the moving assembly")
    a = bounds(subject_bounds(context, obj))
    if obj in other.children_recursive:
        # Exclude the moving part and its siblings when aligning to a host.
        host = other.evaluated_get(context.evaluated_depsgraph_get())
        b = bounds([host.matrix_world @ Vector(p) for p in host.bound_box])
    else:
        b = bounds(subject_bounds(context, other))
    axis, side = {
        "left": (0, -1),
        "right": (0, 1),
        "front": (1, -1),
        "behind": (1, 1),
        "above": (2, 1),
        "below": (2, -1),
    }[args["relation"]]
    delta = Vector([(sum(y) - sum(x)) / 2 for x, y in zip(a, b)])
    if axis != 2:
        delta.z = b[2][0] - a[2][0]
    delta[axis] = (
        b[axis][int(side > 0)] - a[axis][int(side < 0)] + side * args.get("gap", 0)
    )
    move(obj, obj.matrix_world.translation + delta, context)


def inspect(a, b, context):
    if a == b:
        raise ValueError("Inspect two different meshes")
    graph = context.evaluated_depsgraph_get()
    objects = [o.evaluated_get(graph) for o in (a, b)]
    if (
        any(not o.data.polygons for o in objects)
        or sum(len(o.data.loops) for o in objects) > 300000
    ):
        raise ValueError(
            "Choose two meshes with faces and at most 300k combined face corners"
        )
    vertices = [[o.matrix_world @ v.co for v in o.data.vertices] for o in objects]
    gaps = [max(x[0] - y[1], y[0] - x[1]) for x, y in zip(*map(bounds, vertices))]
    separated = max(gaps) > 1e-6
    inside = []
    crosses = False
    upper = None
    if not separated or sum(map(len, vertices)) < 20000:
        trees = [
            BVHTree.FromPolygons(v, [p.vertices[:] for p in o.data.polygons])
            for o, v in zip(objects, vertices)
        ]
        crosses = not separated and bool(trees[0].overlap(trees[1]))
        if not separated and max(gaps) < 0:
            for i, obj in enumerate(objects):
                hit = interior_sample(obj, bounds(vertices[1 - i]), trees[1 - i])
                if hit:
                    inside.append(
                        dict(part=obj.name, inside=objects[1 - i].name, **hit)
                    )
        # Sample both meshes. This gives an upper bound, not exact edge-to-edge clearance.
        distances = []
        for index, points in enumerate(vertices):
            for point in points[:: max(1, len(points) // 1024)]:
                distance = trees[1 - index].find_nearest(point)[3]
                if distance is not None:
                    distances.append(distance)
        upper = min(distances, default=None)
    hint = {}
    if a.data.get("kiln_generator") in {"create_grille", "create_sweep"}:
        axis = 1 if a.data.get("kiln_generator") == "create_grille" else 2
        front = axis == 1
        origin = objects[0].matrix_world.translation.copy()
        origin[axis] += (
            bounds(vertices[1])[axis][int(not front)]
            - bounds(vertices[0])[axis][int(front)]
        )
        hint["if_flush_front" if front else "if_flush_top"] = dict(
            move_object_target=a.name,
            location=list(origin),
            note="Align bounds only. Use mount_part for centered attachment.",
        )
    return dict(
        **hint,
        objects=[a.name, b.name],
        bounds_gap_xyz=gaps,
        bounds_separated=separated,
        clearance_lower_bound=math.sqrt(sum(max(0, g) ** 2 for g in gaps)),
        sampled_clearance_upper_bound=upper,
        surfaces_intersect=crosses,
        possible_intersections=inside,
        note="Surface intersections may be contact. Interior samples assume closed solids and may miss small penetrations.",
    )


def compose(groups):
    """Rank front-facing angles by approximate orthographic silhouette overlap."""

    def score(angle, height):
        direction = Vector((math.sin(angle), -math.cos(angle), height))
        inverse = (-direction).to_track_quat("-Z", "Y").inverted()
        rects = [bounds([inverse @ p for p in group])[:2] for group in groups]
        cost = 0.04 * abs(angle) + 0.08 * (height - 0.12)
        for i, a in enumerate(rects):
            for b in rects[:i]:
                overlap = math.prod(
                    max(0, min(x[1], y[1]) - max(x[0], y[0])) for x, y in zip(a, b)
                )
                area = min(math.prod(hi - lo for lo, hi in r) for r in (a, b))
                cost += overlap / max(1e-12, area)
        return cost, direction

    return min(
        (
            score(math.radians(a), h)
            for a in (0, 25, -25, 50, -50)
            for h in (0.12, 0.38, 0.7)
        ),
        key=lambda pair: pair[0],
    )[1]


def mount(obj, host, args, context):
    """Mount to evaluated host geometry, ignoring already attached siblings."""
    if (
        obj == host
        or host in obj.children_recursive
        or (obj.parent and obj.parent != host)
        or obj.constraints
        or obj.animation_data
        or any(obj.lock_location)
        or not obj.is_editable
    ):
        raise ValueError(
            "Use an editable unlocked part without animation or a different parent"
        )
    if host.constraints or any(
        getattr(mod, "object", None) == obj for mod in host.modifiers
    ):
        raise ValueError("Choose a host independent of this part")
    graph = context.evaluated_depsgraph_get()

    def box(item):
        item = item.evaluated_get(graph)
        return bounds([item.matrix_world @ Vector(p) for p in item.bound_box])

    a, b = box(obj), box(host)
    axis, side = {
        "top": (2, 1),
        "bottom": (2, -1),
        "front": (1, -1),
        "back": (1, 1),
        "left": (0, -1),
        "right": (0, 1),
    }[args["side"]]
    delta = Vector([(sum(y) - sum(x)) / 2 for x, y in zip(a, b)])
    delta[axis] = (
        b[axis][int(side > 0)] - a[axis][int(side < 0)] + side * args.get("gap", 0)
    )
    for i, offset in zip(
        [i for i in range(3) if i != axis], args.get("offset", [0, 0])
    ):
        if abs(offset) >= (b[i][1] - b[i][0] + a[i][1] - a[i][0]) / 2:
            raise ValueError("Offset places the part fully outside the host bounds")
        delta[i] += offset
    before = obj.matrix_world.copy()
    inverse = obj.matrix_parent_inverse.copy()
    parent = obj.parent
    parent_type = obj.parent_type
    loc = obj.location.copy()
    try:
        if not parent:
            inv = host.matrix_world.inverted()
            obj.parent = host
            obj.parent_type = "OBJECT"
            obj.matrix_parent_inverse = inv
        local = (
            host.matrix_world @ obj.matrix_parent_inverse
        ).to_3x3().inverted() @ delta
        obj.location += local
        context.view_layer.update()
        if (obj.matrix_world.translation - before.translation - delta).length > 1e-5:
            raise ValueError("Could not verify part placement")
    except Exception:
        obj.parent = parent
        obj.parent_type = parent_type
        obj.matrix_parent_inverse = inverse
        obj.location = loc
        context.view_layer.update()
        raise


def interior_sample(source, target_bounds, tree):
    """Look for a surface point inside another solid by bounded odd/even ray tests."""
    # Avoid shared edges, broad coplanar contact and grazing hits.
    epsilon = max(1e-7, max(b - a for a, b in target_bounds) * 1e-6)
    directions = [
        Vector(d).normalized()
        for d in ((1, 0.321, 0.153), (-0.265, 1, -0.415), (0.363, -0.183, 1))
    ]

    def odd(point, direction):
        for i in range(24):
            hit, normal, _, distance = tree.ray_cast(point, direction)
            if hit is None:
                return i % 2 == 1
            if distance < epsilon or abs(normal.dot(direction)) < 1e-5:
                return False
            point = hit + direction * epsilon
        return False

    for items, attr in ((source.data.vertices, "co"), (source.data.polygons, "center")):
        for i in range(0, len(items), max(1, math.ceil(len(items) / 48))):
            point = source.matrix_world @ getattr(items[i], attr)
            if not all(
                a + epsilon < p < b - epsilon for p, (a, b) in zip(point, target_bounds)
            ):
                continue
            distance = tree.find_nearest(point)[3]
            if (
                distance
                and distance > epsilon
                and all(odd(point, d) for d in directions)
            ):
                return dict(
                    point_xyz=[round(x, 7) for x in point], depth=round(distance, 7)
                )
    return None


def assembly(host, context, part=None):
    """Bound work on the main thread. Check direct children only, including siblings."""
    from itertools import combinations

    graph = context.evaluated_depsgraph_get()
    children = [
        o
        for o in host.children
        if o.type == "MESH" and o != part and o.visible_get() and not o.hide_render
    ]
    members = [host, *children[:12]]
    pairs = ((part, o) for o in members) if part else combinations(members, 2)
    cache = {}
    budget = 250000

    def geometry(o):
        nonlocal budget
        if o not in cache:
            item = o.evaluated_get(graph)
            if (
                not item.data.polygons
                or len(item.data.loops) + len(item.data.vertices) > budget
            ):
                return None
            budget -= len(item.data.loops) + len(item.data.vertices)
            points = [item.matrix_world @ v.co for v in item.data.vertices]
            cache[o] = (
                item,
                bounds(points),
                BVHTree.FromPolygons(
                    points, [f.vertices[:] for f in item.data.polygons]
                ),
            )
        return cache[o]

    warnings = []
    scanned = 0
    total = len(children) + 1 if part else len(children) * (len(children) + 1) // 2
    for a, b in pairs:
        if len(warnings) >= 6:
            break
        first, second = geometry(a), geometry(b)
        if first is None or second is None:
            continue
        scanned += 1
        if any(x[1] <= y[0] or y[1] <= x[0] for x, y in zip(first[1], second[1])):
            continue
        for obj, other in ((first, second), (second, first)):
            hit = interior_sample(obj[0], other[1], other[2])
            if hit:
                warnings.append(dict(part=obj[0].name, inside=other[0].name, **hit))
                break
    return dict(
        pairs_checked=scanned,
        unchecked=total - scanned,
        possible_intersections=warnings,
        note="Sampled direct mesh parts. Check intentional inserts and open surfaces visually. Small overlaps can be missed.",
    )


def camera_parts(context, camera, parts):
    """Viewport ray probes for opaque parts. Glass, cutouts and render overrides can differ."""
    from bpy_extras.object_utils import world_to_camera_view

    if camera.data.type != "PERSP":
        return {}
    graph = context.evaluated_depsgraph_get()
    eye = camera.matrix_world.translation
    result = {}
    for part in parts[:8]:
        mesh = part.evaluated_get(graph)
        faces = mesh.data.polygons
        if not faces:
            continue
        seen = 0
        probes = 0
        for i in range(0, len(faces), math.ceil(len(faces) / 32)):
            point = mesh.matrix_world @ faces[i].center
            x, y, z = world_to_camera_view(context.scene, camera, point)
            if (
                0 <= x <= 1
                and 0 <= y <= 1
                and camera.data.clip_start <= z <= camera.data.clip_end
            ):
                probes += 1
                hit, _, _, _, obj, _ = context.scene.ray_cast(
                    graph, eye, (point - eye).normalized()
                )
                if hit and obj == part:
                    seen += 1
        result[part.name] = dict(visible_rays=seen, in_frame_probes=probes)
    return result


def part_checks(context, camera, target, others):
    """Inspect named parts and generated panels/sweeps in this assembly's chat."""
    projects = {
        c.get("kiln_project") for c in target.users_collection if c.get("kiln_project")
    }
    attached = set(target.children_recursive)
    parts = []
    for o in context.scene.objects:
        if o == target or o.type != "MESH" or o.hide_render or not o.visible_get():
            continue
        if o.name in others or (
            o.data.get("kiln_generator") in {"create_sweep", "create_grille"}
            and (
                o in attached
                or any(c.get("kiln_project") in projects for c in o.users_collection)
            )
        ):
            parts.append(o)
            if len(parts) >= 8:
                break
    report = camera_parts(context, camera, parts)
    graph = context.evaluated_depsgraph_get()

    def box(o):
        e = o.evaluated_get(graph)
        return bounds([e.matrix_world @ Vector(v) for v in e.bound_box])

    host = box(target)
    for o in parts:
        if o.name not in report:
            continue
        row = report[o.name]
        if not row["visible_rays"]:
            row["check"] = (
                "No visible samples. Check for burial or occlusion. For a front panel try mount_part on front."
            )
        if o.data.get("kiln_generator") == "create_sweep":
            gap = box(o)[2][0] - host[2][1]
            if gap > 1e-5:
                row["above_host_gap"] = round(gap, 7)
                row["check_contact"] = (
                    "Check supports. For direct contact use mount_part on top."
                )
    return report
