"""Deterministic single-mesh landscape elements with base at local Z=0."""

import math
import random
import bmesh
from mathutils import Vector


def grass(mesh, args):
    width, depth = args.get("width", 2), args.get("depth", 2)
    h = args.get("height", 0.085)
    count = args.get("blades", min(16000, max(500, int(width * depth * 4200))))
    rng = random.Random(args.get("seed", 34))
    color = args.get("color", [0.105, 0.245, 0.032])
    vertices = []
    faces = []
    slots = []
    oval = args.get("shape", "oval") == "oval"
    rings = 80 if oval else 4

    def sample():
        if not oval:
            return rng.uniform(-1, 1), rng.uniform(-1, 1)
        angle = rng.random() * math.tau
        radius = math.sqrt(rng.random())
        return radius * math.cos(angle), radius * math.sin(angle)

    # Give the sod a shallow edge and keep all blades in one editable mesh.
    for z in (0, 0.13 * h):
        for i in range(rings):
            theta = i * math.tau / rings
            x, y = (
                (math.cos(theta), math.sin(theta))
                if oval
                else ((1, 1), (-1, 1), (-1, -1), (1, -1))[i]
            )
            vertices.append((x * width * 0.5, y * depth * 0.5, z))
    faces.extend([tuple(reversed(range(rings))), tuple(range(rings, 2 * rings))])
    slots.extend([0, 1])
    for i in range(rings):
        j = (i + 1) % rings
        faces.append((i, j, j + rings, i + rings))
        slots.append(0)
    for _ in range(count):
        u, v = sample()
        x, y = u * width * 0.5, v * depth * 0.5
        scale = 0.72 + 0.16 * math.sin(11 * x + 4 * y) + 0.12 * math.sin(19 * y - 6 * x)
        length = h * scale * rng.uniform(0.6, 1.2)
        half = h * rng.uniform(0.012, 0.038)
        a = rng.random() * math.tau
        dx, dy = math.cos(a), math.sin(a)
        bend = length * rng.uniform(0.14, 0.67)
        slot = rng.choice((2, 2, 3, 3, 4, 5))
        k = len(vertices)
        for t in (0, 0.44, 0.8):
            for sign in (-1, 1):
                d = sign * half * (1 - t * t)
                vertices.append(
                    (
                        x + t * t * dx * bend - dy * d,
                        y + t * t * dy * bend + dx * d,
                        h * 0.13 + length * t,
                    )
                )
        vertices.append((x + dx * bend, y + dy * bend, h * 0.13 + length))
        faces.extend(
            [
                (k, k + 1, k + 3, k + 2),
                (k + 2, k + 3, k + 5, k + 4),
                (k + 4, k + 5, k + 6),
            ]
        )
        slots.extend([1, slot, slot])
    mesh.from_pydata(vertices, [], faces)
    mesh.polygons.foreach_set("material_index", slots)
    return [dict(preset="matte", color=[0.047, 0.025, 0.012], surface="grain")] + [
        dict(preset="matte", roughness=0.64, color=[min(1, c * s) for c in color])
        for s in (0.39, 0.65, 0.85, 1.12, 1.44)
    ]


def rock(mesh, args):
    rng = random.Random(args.get("seed", 19))
    size = args.get("dimensions", [0.4, 0.31, 0.22])
    bm = bmesh.new()
    try:
        bmesh.ops.create_icosphere(bm, subdivisions=4, radius=1)
        waves = [
            (
                Vector([rng.uniform(-1, 1) for i in range(3)]).normalized(),
                rng.uniform(0, 6),
                freq,
            )
            for freq in (3, 4, 6, 7, 11, 17)
        ]
        for vertex in bm.verts:
            p = vertex.co
            p *= 1 + sum(
                math.cos(p.dot(axis) * f + phase) * 0.31 / f for axis, phase, f in waves
            )
            p.z = max(-0.62, p.z * 0.93 + 0.15 * p.x)
        lo, hi = [
            Vector([fn(v.co[i] for v in bm.verts) for i in range(3)])
            for fn in (min, max)
        ]
        for v in bm.verts:
            for i in range(3):
                v.co[i] = size[i] * (
                    (v.co[i] - lo[i]) / (hi[i] - lo[i]) - (0.5 if i < 2 else 0)
                )
        for f in bm.faces:
            f.smooth = True
        bm.to_mesh(mesh)
    finally:
        bm.free()
    return [
        dict(
            preset="matte",
            color=args.get("color", [0.21, 0.185, 0.15]),
            roughness=0.88,
            surface="grain",
        )
    ]
