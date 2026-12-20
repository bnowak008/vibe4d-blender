"""Convert an explicitly approved current-turn reference to local mesh data."""

import array
import base64
from contextlib import contextmanager
from contextvars import ContextVar
import http.client
import json
import math
import os
from pathlib import Path
import tempfile
import threading

PORT = 8766
MAX_BYTES = 20_000_000
_pending = ContextVar("kiln_mesh", default=None)


def enabled():
    return os.environ.get("KILN_TRIPOSR") == "1"


def review(request, args):
    current = request["messages"][-1]
    parts = current.get("content")
    if current.get("role") != "user" or not isinstance(parts, list):
        raise ValueError("Attach a reference to this request")
    uri = next(
        (
            p.get("image_url", {}).get("url", "")
            for p in parts
            if p.get("type") == "image_url"
        ),
        "",
    )
    if not uri.startswith("data:image/png;base64,") or len(uri) > 11000000:
        raise ValueError("Missing PNG reference")
    mode = args["mode"]
    if mode == "triposr" and not enabled():
        raise ValueError("The optional TripoSR bridge is disabled")
    if mode == "triposr" and "relief" in args:
        raise ValueError("Relief depth only applies to relief mode")
    info = {
        "source": "Current attached reference",
        "processing": (
            "Blender only"
            if mode == "relief"
            else f"Send image to TripoSR on 127.0.0.1:{PORT}"
        ),
        **args,
    }
    return info, uri


def validate_geometry(payload, size):
    if not isinstance(payload, dict):
        raise ValueError("Expected a mesh")
    verts, faces, colors = (payload.get(k) for k in ("vertices", "triangles", "colors"))
    if (
        not isinstance(verts, list)
        or not 3 <= len(verts) <= 150000
        or not isinstance(faces, list)
        or not 1 <= len(faces) <= 300000
    ):
        raise ValueError("Mesh exceeds limits or is empty")

    def valid(v, low, high):
        return (
            isinstance(v, list)
            and len(v) == 3
            and all(type(n) in (int, float) and low <= n <= high for n in v)
        )

    if not all(valid(v, -1e4, 1e4) for v in verts):
        raise ValueError("Invalid coordinates")
    if not all(
        isinstance(f, list)
        and len(f) == 3
        and all(type(i) is int and 0 <= i < len(verts) for i in f)
        and len(set(f)) == 3
        for f in faces
    ):
        raise ValueError("Invalid triangles")
    if colors is not None and (
        not isinstance(colors, list)
        or len(colors) != len(verts)
        or not all(valid(v, 0, 1) for v in colors)
    ):
        raise ValueError("Invalid vertex colors")
    bounds = [(min(a), max(a)) for a in zip(*verts)]
    extent = max(b - a for a, b in bounds)
    if extent < 1e-6:
        raise ValueError("Mesh collapsed")
    origin = [(a + b) / 2 for a, b in bounds]
    origin[2] = bounds[2][0]
    return (
        [tuple((p[i] - origin[i]) * size / extent for i in range(3)) for p in verts],
        faces,
        colors,
    )


def reconstruct(png, size):
    # Fixed loopback destination. No redirects, user paths, URLs or proxy settings.
    conn = http.client.HTTPConnection("127.0.0.1", PORT, timeout=180)
    try:
        conn.request(
            "POST",
            "/mesh",
            png,
            {"Content-Type": "image/png", "X-Kiln-Request": "mesh-v1"},
        )
        reply = conn.getresponse()
        if reply.status != 200:
            raise ValueError(f"Image service returned HTTP {reply.status}")
        data = reply.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError("Mesh response too large")
        return validate_geometry(json.loads(data), size)
    finally:
        conn.close()


class MeshJob:
    """The worker handles only PNG bytes and numbers. Blender checks ownership on collection."""

    def __init__(self, uri, args):
        self.ready = False
        self.error = None
        self.geometry = None
        png = base64.b64decode(uri.partition(",")[2], validate=True)
        size = args.get("size", 1.0)
        if args["mode"] == "relief":
            self.geometry = relief(png, size, args.get("relief", 0.08))
            self.ready = True
        else:

            def run():
                try:
                    self.geometry = reconstruct(png, size)
                except Exception as exc:
                    self.error = f"TripoSR bridge unavailable or invalid mesh: {exc}"
                finally:
                    self.ready = True

            threading.Thread(target=run, daemon=True).start()

    @contextmanager
    def stage(self):
        if not self.ready or self.error:
            raise ValueError(self.error or "Mesh still processing")
        token = _pending.set(self.geometry)
        try:
            yield
        finally:
            _pending.reset(token)


def relief(png, size, amount):
    """Closed upright relief plaque with a planar back and raised lighter pixels."""
    import bpy

    with tempfile.TemporaryDirectory(prefix="kiln-relief-") as folder:
        path = Path(folder) / "ref.png"
        path.write_bytes(png)
        image = bpy.data.images.load(str(path), check_existing=False)
        try:
            scale = min(1.0, 160 / max(image.size))
            w, h = [max(2, round(d * scale)) for d in image.size]
            image.scale(w, h)
            samples = array.array("f", [0]) * (w * h * 4)
            image.pixels.foreach_get(samples)
        finally:
            bpy.data.images.remove(image)
    step = size / (max(w, h) - 1)
    verts = []
    faces = []
    colors = []
    for i in range(w * h):
        x, z = i % w, i // w
        r, g, b, a = samples[i * 4 : i * 4 + 4]
        level = (0.2126 * r + 0.7152 * g + 0.0722 * b) * a
        verts.append(((x - (w - 1) / 2) * step, -size * amount * level, z * step))
        colors.append((r, g, b))
        if x and z:
            faces.append((i - w - 1, i - w, i, i - 1))
    rim = [
        *range(w),
        *range(2 * w - 1, w * h, w),
        *range(w * h - 2, w * (h - 1) - 1, -1),
        *range(w * (h - 2), 0, -w),
    ]
    start = len(verts)
    for i, j in enumerate(rim):
        x, _, z = verts[j]
        verts.append((x, 0.025 * size, z))
        colors.append((0.15, 0.15, 0.15))
        k = (i + 1) % len(rim)
        faces.append((j, start + i, start + k, rim[k]))
    # Fan avoids a large concave/collinear n-gon on the back.
    center = len(verts)
    verts.append((0, 0.025 * size, (h - 1) * step / 2))
    colors.append((0.15, 0.15, 0.15))
    for i in range(len(rim)):
        faces.append((center, start + (i + 1) % len(rim), start + i))
    return verts, faces, colors


def populate(mesh, mat):
    if _pending.get() is None:
        raise ValueError("Reference mesh requires a reviewed image job")
    verts, faces, colors = _pending.get()
    mesh.from_pydata(verts, [], faces)
    if mesh.validate() or not mesh.polygons:
        raise ValueError("Invalid source geometry")
    mesh.update()
    if colors:
        attr = mesh.color_attributes.new(
            name="Reference", type="FLOAT_COLOR", domain="POINT"
        )
        attr.data.foreach_set(
            "color", array.array("f", (c for rgb in colors for c in (*rgb, 1.0)))
        )
        nodes = mat.node_tree.nodes
        color = nodes.new("ShaderNodeVertexColor")
        color.layer_name = attr.name
        shader = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
        color.location = (-340, 180)
        mat.node_tree.links.new(color.outputs["Color"], shader.inputs["Base Color"])
