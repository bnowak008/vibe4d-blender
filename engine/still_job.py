"""Interactive still rendering. Blender owns the render thread, timers own RNA."""

import base64
import os
import tempfile
from pathlib import Path

import bpy

from .scene_ops import review_details


def describe(context, args, preview, share):
    info = review_details("render_still", args, context)
    if preview:
        scale = min(1, 640 / max(info["width"], info["height"]))
        for key in ("width", "height"):
            info[key] = max(16, int(info[key] * scale))
        info.update(engine="CYCLES", samples=16, preview=True)
    if share:
        info["send_preview_to"] = share
    return info


def orbit_pose(context, names, degrees):
    from math import radians
    from mathutils import Vector, Matrix
    from .build_tools import subject_bounds

    points = []
    for name in dict.fromkeys(names):
        obj = context.scene.objects.get(name) if name else None
        if obj and obj.type == "MESH":
            points.extend(subject_bounds(context, obj))
    if not points:
        raise ValueError("No visible orbit subject")
    center = Vector([(min(axis) + max(axis)) / 2 for axis in zip(*points)])
    offset = context.scene.camera.matrix_world.translation - center
    if offset.length < 1e-6:
        raise ValueError("Camera is inside the subject")
    offset = Matrix.Rotation(radians(degrees), 3, "Z") @ offset
    return {
        "location": list(center + offset),
        "rotation": list((-offset).to_track_quat("-Z", "Y").to_euler()),
    }


def projected_bounds(context, name, camera=None):
    """Camera-space boxes include off-origin mesh geometry. No occlusion inference."""
    from bpy_extras.object_utils import world_to_camera_view
    from mathutils import Vector

    scene = context.scene
    camera = camera or scene.camera
    names = name if isinstance(name, list) else [name]
    targets = [scene.objects.get(n) for n in names if n and n in scene.objects]
    if not targets or camera.data.type not in {"PERSP", "ORTHO"}:
        return {}
    graph = context.evaluated_depsgraph_get()
    boxes = {}
    for obj in targets + [
        child for target in targets for child in target.children_recursive
    ]:
        if obj.type != "MESH" or obj.hide_render or not obj.visible_get():
            continue
        evaluated = obj.evaluated_get(graph)
        points = [
            world_to_camera_view(scene, camera, evaluated.matrix_world @ Vector(v))
            for v in evaluated.bound_box
        ]
        if min(p.z for p in points) > 0:
            boxes[obj.name] = [
                round(f(p[i] for p in points), 3) for i in (0, 1) for f in (min, max)
            ]
        if len(boxes) >= 12:
            break
    return boxes


BOX_KEY = "projected_bounds_xmin_xmax_ymin_ymax_from_bottom_left"


def exposure(image, boxes=None):
    """Measure linearized preview RGB. Projected regions can include background."""
    import array

    width, height = image.size
    values = array.array("f", [0]) * (4 * width * height)
    image.pixels.foreach_get(values)

    def measure(box):
        x0, x1, y0, y1 = box
        left, right = max(0, int(x0 * width)), min(width, int(x1 * width))
        bottom, top = max(0, int(y0 * height)), min(height, int(y1 * height))
        if left >= right or bottom >= top:
            return None
        step = max(1, int(((right - left) * (top - bottom) / 4096) ** 0.5))
        levels = []
        white = black = 0
        for y in range(bottom, top, step):
            for x in range(left, right, step):
                i = 4 * (y * width + x)
                if values[i + 3] <= 0.5:
                    continue
                r, g, b = values[i : i + 3]
                white += min(r, g, b) > 0.97
                black += max(r, g, b) < 0.003
                levels.append(0.2126 * r + 0.7152 * g + 0.0722 * b)
        if not levels:
            return None
        levels.sort()
        n = len(levels)
        lo, mid, hi = [round(levels[int((n - 1) * p)], 4) for p in (0.1, 0.5, 0.9)]
        result = dict(
            near_white_fraction=round(white / n, 3),
            near_black_fraction=round(black / n, 3),
            luma_p10_p50_p90=[lo, mid, hi],
        )
        if n >= 32:
            if white / n > 0.12 or lo > 0.68:
                result["check"] = (
                    "Bright region. Inspect lost detail before lowering light power."
                )
            elif black / n > 0.25 or hi < 0.035:
                result["check"] = (
                    "Dark region. Inspect shadow detail before raising light power."
                )
            elif hi - lo < 0.045:
                result["check"] = (
                    "Low contrast. Check silhouette and material separation."
                )
        return result

    result = measure((0, 1, 0, 1)) or {"warning": "No opaque pixels sampled"}
    if boxes:
        regions = {}
        for name, box in list(boxes.items())[:4]:
            stats = measure(box)
            if stats:
                regions[name] = stats
        result["bounds_including_background"] = regions
    return result


def thumbnail(scene, path, info):
    """Downsample a display-referred PNG, never an arbitrary model-supplied path."""
    image = bpy.data.images.load(str(path), check_existing=False)
    try:
        width, height = image.size
        if max(width, height) > 640 or scene.render.image_settings.color_depth != "8":
            factor = min(1, 640 / max(width, height))
            image.scale(max(1, int(width * factor)), max(1, int(height * factor)))
            image.filepath_raw = str(path.with_name("thumb.png"))
            image.file_format = "PNG"
            image.save()
            path = Path(image.filepath_raw)
        info["exposure"] = exposure(image, info.get(BOX_KEY))
        if path.stat().st_size > 3_000_000:
            raise ValueError("Preview is too large to send")
        return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode(
            "ascii"
        )
    finally:
        bpy.data.images.remove(image)


class StillJob:
    """One invocation. No output is published until the initiating turn collects it."""

    def __init__(self, scene, details):
        self.scene = scene
        self.info = details.copy()
        self.restore = []
        self.finished = False
        self.cancelled = False
        self.ready = False
        self.error = None
        self.handlers = []
        self.orbit_camera = None

    def _complete(self, scene, *_):
        if scene == self.scene:
            self.finished = True

    def _cancel(self, scene, *_):
        if scene == self.scene:
            self.cancelled = True

    def _set(self, obj, key, value):
        self.restore.append((obj, key, getattr(obj, key), value))
        setattr(obj, key, value)

    def stage_angle(self):
        pose = self.info.get("orbit")
        if pose:
            obj = bpy.data.objects.new("Kiln • Inspection", self.scene.camera.data)
            self.orbit_camera = obj
            self.scene.collection.objects.link(obj)
            obj.location = pose["location"]
            obj.rotation_euler = pose["rotation"]
            self._set(self.scene, "camera", obj)
            bpy.context.view_layer.update()

    def start(self):
        scene = self.scene
        r = scene.render
        if bpy.app.is_job_running("RENDER") or r.use_multiview:
            raise ValueError("Finish the active render and disable multiview first")
        if self.info["engine"] not in {"CYCLES", "BLENDER_EEVEE", "BLENDER_WORKBENCH"}:
            raise ValueError("Choose a supported render engine")
        try:
            self.stage_angle()
            if self.info.get("preview"):
                self._set(r, "engine", "CYCLES")
                self._set(r, "resolution_percentage", 100)
                self._set(r, "resolution_x", self.info["width"])
                self._set(r, "resolution_y", self.info["height"])
                self._set(scene.cycles, "samples", self.info["samples"])
            self._set(r, "use_compositing", False)
            self._set(r, "use_sequencer", False)
            self._set(r.image_settings, "file_format", "PNG")
            for handlers, callback in (
                (bpy.app.handlers.render_complete, self._complete),
                (bpy.app.handlers.render_cancel, self._cancel),
            ):
                handlers.append(callback)
                self.handlers.append((handlers, callback))
            result = bpy.ops.render.render(
                "INVOKE_DEFAULT", write_still=False, scene=scene.name
            )
            if not result.intersection({"RUNNING_MODAL", "FINISHED"}):
                raise ValueError("Blender could not start the render")
            # Cleanup must run even when Stop removes the client's timer.
            bpy.app.timers.register(self.poll, first_interval=0.08)
        except Exception:
            self.close()
            raise

    def poll(self):
        if bpy.app.is_job_running("RENDER"):
            return 0.1
        if not self.finished or self.cancelled:
            self.error = "Render cancelled or incomplete. No file saved."
        self.close()
        self.ready = True
        return None

    def close(self):
        for handlers, callback in self.handlers:
            if callback in handlers:
                handlers.remove(callback)
        self.handlers.clear()
        for obj, key, old, temporary in reversed(self.restore):
            try:
                if getattr(obj, key) == temporary:
                    setattr(obj, key, old)
            except (ReferenceError, RuntimeError, TypeError) as exc:
                self.error = str(exc)
        self.restore.clear()
        if self.orbit_camera is not None:
            bpy.data.objects.remove(self.orbit_camera, do_unlink=True)
            self.orbit_camera = None

    def collect(self, share):
        if self.error or not self.ready:
            raise ValueError(self.error or "Render still active")
        if bpy.app.is_job_running("RENDER"):
            raise ValueError("Another render started. Skipping publication.")
        info = self.info.copy()
        info.pop("send_preview_to", None)
        if share:
            info["visual_review"] = True
        path = Path(info["path"]) if info["path"] != "Render Result only" else None
        uri = None
        if path or share:
            with tempfile.TemporaryDirectory(
                dir=path.parent if path else None, prefix=".kiln-"
            ) as folder:
                file = Path(folder) / "render.png"
                settings = self.scene.render.image_settings
                previous = settings.file_format
                try:
                    settings.file_format = "PNG"
                    bpy.data.images["Render Result"].save_render(
                        filepath=str(file), scene=self.scene
                    )
                finally:
                    settings.file_format = previous
                if share:
                    uri = thumbnail(self.scene, file, info)
                if path:
                    info["bytes"] = file.stat().st_size
                    if not info["bytes"]:
                        raise ValueError("Empty render")
                    os.link(file, path)
        return info, uri
