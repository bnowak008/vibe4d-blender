"""Physical cutouts and organic profiles. All generators write to a staged mesh."""

import math
import uuid

import bmesh
import bpy
from mathutils import Vector


def finish(args, default):
    spec = {"preset": args.get("preset", default)}
    for k in ("color", "metallic", "roughness"):
        if k in args:
            spec[k] = args[k]
    return [spec]


def grille(mesh, args):
    """Share plate seams across cells. Each aperture has a continuous inner wall."""
    w, h, t = (
        args.get("width", 0.4),
        args.get("height", 0.2),
        args.get("thickness", 0.004),
    )
    rows, cols = args.get("rows", 7), args.get("columns", 2)
    dx, dz = w / cols, h / rows
    gap = min(dx, dz) * (1 - args.get("openness", 0.65)) * 0.5
    if min(dx, dz) < 0.0001 or max(dx, dz) > min(dx, dz) * 100:
        raise ValueError("Use fewer apertures or a less extreme aspect ratio")
    bm = bmesh.new()
    try:
        bevel = min(t * 0.17, gap * 0.24)
        layers = {}
        corners = {}
        perimeter = {}

        def pair(x, z):
            return [bm.verts.new((x, y, z)) for y in (-t / 2, t / 2)]

        def bridge(a, b):
            bm.faces.new((a[0], a[1], b[1], b[0]))

        for j in range(rows):
            for i in range(cols):
                x, z = (i + 0.5) * dx - w / 2, (j + 0.5) * dz
                rx, rz = dx / 2 - gap, dz / 2 - gap
                if args.get("pattern") == "round":
                    rx = rz = min(rx, rz)
                radius = min(rx, rz) * 0.98
                outer = []
                inner = []
                for k, (sx, sz) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
                    key = i + int(sx > 0), j + int(sz > 0)
                    if key not in corners:
                        corners[key] = pair(key[0] * dx - w / 2, key[1] * dz)
                    outer.append(corners[key])
                    arc = []
                    for step in range(7):
                        theta = (k + step / 6) * math.pi / 2
                        rim = []
                        for m in range(4):
                            phi = m * math.pi / 6
                            r = radius + bevel * (1 - math.sin(phi))
                            thickness = t / 2 - bevel * (1 - math.cos(phi))
                            rim.append(
                                [
                                    bm.verts.new(
                                        (
                                            x
                                            + sx * (rx - radius)
                                            + r * math.cos(theta),
                                            y,
                                            z
                                            + sz * (rz - radius)
                                            + r * math.sin(theta),
                                        )
                                    )
                                    for y in (-thickness, thickness)
                                ]
                            )
                        layers[rim[0][0]] = rim
                        arc.append(rim[0])
                    inner.append(arc)
                for k in range(4):
                    a, b = outer[k], outer[(k + 1) % 4]
                    edge = frozenset((a[0], b[0]))
                    if edge in perimeter:
                        del perimeter[edge]
                    else:
                        perimeter[edge] = (a, b)
                    u = inner[k]
                    v = inner[(k + 1) % 4][0]
                    for p, q in zip(u, u[1:] + [v]):
                        rings = list(zip(layers[p[0]], layers[q[0]]))
                        for (f, g), (ff, gg) in zip(rings, rings[1:]):
                            bm.faces.new((f[0], g[0], gg[0], ff[0]))
                            bm.faces.new((g[1], f[1], ff[1], gg[1]))
                        bridge(rings[-1][1], rings[-1][0])
                    for side in (0, 1):
                        strip = [a[side], b[side], v[side], u[-1][side]]
                        bm.faces.new(strip[::-1] if side else strip)
                        for p, q in zip(u, u[1:]):
                            tri = (a[side], q[side], p[side])
                            bm.faces.new(tri[::-1] if side else tri)
        for a, b in perimeter.values():
            bridge(a, b)
        bm.normal_update()
        if not all(e.is_contiguous for e in bm.edges) or any(
            f.calc_area() == 0 for f in bm.faces
        ):
            raise ValueError("Panel rim collapsed. Increase spacing.")
        bm.to_mesh(mesh)
    finally:
        bm.free()
    return finish(args, "anodized")


def sweep(mesh, args):
    """Cubic center line with a rotation-minimizing frame and linear radius."""
    path = args.get("path")
    if not path:
        raise ValueError("Supply a path of [x,y,z,radius] sections")
    pts = [Vector(row[:3]) for row in path]
    radii = [row[3] for row in path]
    if min(radii) < 0.00001 or any(
        (a - b).length < 0.00001 for a, b in zip(pts, pts[1:])
    ):
        raise ValueError("Use distinct path points and positive radii")
    sides = args.get("sides", 24)
    ratio = args.get("aspect", 1)
    curve = []
    steps = args.get("steps", 6)
    for i, (b, c) in enumerate(zip(pts, pts[1:])):
        a, d = pts[max(0, i - 1)], pts[min(i + 2, len(pts) - 1)]
        for k in range(steps):
            s = k / steps
            p = 0.5 * (
                2 * b
                + (c - a) * s
                + (2 * a - 5 * b + 4 * c - d) * s * s
                + (3 * b - 3 * c + d - a) * s**3
            )
            curve.append((p, radii[i] * (1 - s) + radii[i + 1] * s))
    curve.append((pts[-1], radii[-1]))
    verts = []
    faces = []
    for i, (point, radius) in enumerate(curve):
        axis = (
            curve[min(i + 1, len(curve) - 1)][0] - curve[max(i - 1, 0)][0]
        ).normalized()
        if not axis.length or (i and prior.dot(axis) < -0.75):
            raise ValueError("Path doubles back. Space bends more gradually.")
        if i:
            u = prior.rotation_difference(axis) @ u
        else:
            u = axis.orthogonal().normalized()
        prior = axis
        v = axis.cross(u).normalized()
        u = v.cross(axis)
        start = len(verts)
        for j in range(sides):
            theta = math.tau * j / sides
            verts.append(
                point + radius * (math.cos(theta) * u + ratio * math.sin(theta) * v)
            )
            if i:
                a, b = start + j, start + (j + 1) % sides
                faces.append((a - sides, b - sides, b, a))
    faces.extend([tuple(reversed(range(sides))), tuple(range(start, start + sides))])
    mesh.from_pydata(verts, [], faces)
    for f in mesh.polygons:
        f.use_smooth = f.index < len(faces) - 2
    return finish(args, "matte")


def organic(mesh, args):
    """Evaluate an isolated metaball family and keep the resulting editable mesh."""
    blobs = args.get("blobs")
    if not blobs or min(row[3] for row in blobs) <= 0:
        raise ValueError("Supply [x,y,z,positive radius] blobs")
    largest = max(row[3] for row in blobs)
    if largest < 0.0001 or any(
        max(abs(c) for c in row[:3]) > largest * 20 for row in blobs
    ):
        raise ValueError(
            "Keep blob coordinates local, within 20 field radii. Move with location."
        )
    if min(row[3] for row in blobs) < largest * 0.08:
        raise ValueError("Use similar blob sizes (at least 8% of largest)")
    family = "KilnField" + uuid.uuid4().hex
    field = bpy.data.metaballs.new(family)
    obj = bpy.data.objects.new(family, field)
    bm = bmesh.new()
    try:
        # Normalize units to keep Blender's minimum metaball resolution independent of scale.
        field.resolution = field.render_resolution = 1 / args.get("resolution", 22)
        field.threshold = args.get("threshold", 0.6)
        for row in blobs:
            e = field.elements.new()
            e.co = Vector(row[:3]) / largest
            e.radius = row[3] / largest
        bpy.context.scene.collection.objects.link(obj)
        bpy.context.view_layer.update()
        evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
        tmp = evaluated.to_mesh()
        try:
            if not tmp or not tmp.polygons or len(tmp.vertices) > 500000:
                raise ValueError("Use fewer blobs or lower resolution")
            bm.from_mesh(tmp)
        finally:
            evaluated.to_mesh_clear()
        bmesh.ops.scale(bm, vec=(largest,) * 3, verts=list(bm.verts))
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        for f in bm.faces:
            f.smooth = True
        bm.to_mesh(mesh)
    finally:
        bm.free()
        bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.metaballs.remove(field)
    return finish(args, "matte")
