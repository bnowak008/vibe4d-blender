"""Measure framing regressions without undoing unrelated edits or trusting model scores."""

import bpy
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view


def assess(context, names, camera):
    if not camera or camera.data.type not in {"PERSP", "ORTHO"}:
        return None
    scene = context.scene
    graph = context.evaluated_depsgraph_get()
    subjects = {}
    for name in names:
        obj = scene.objects.get(name) if name else None
        if obj:
            for child in [obj, *obj.children_recursive]:
                if child.type == "MESH" and not child.hide_render:
                    subjects[child.name] = child
    if not subjects:
        return None
    points = []
    clipped = []
    for name, obj in list(subjects.items())[:48]:
        evaluated = obj.evaluated_get(graph)
        corners = [
            world_to_camera_view(scene, camera, evaluated.matrix_world @ Vector(c))
            for c in evaluated.bound_box
        ]
        if not all(
            0 <= x <= 1
            and 0 <= y <= 1
            and camera.data.clip_start <= z <= camera.data.clip_end
            for x, y, z in corners
        ):
            clipped.append(name)
        points.extend(corners)
    coverage = max(max(axis) - min(axis) for axis in list(zip(*points))[:2])
    return dict(
        checked=min(len(subjects), 48),
        clipped_count=len(clipped),
        clipped=clipped[:6],
        frame_span=round(coverage, 3),
    )


class BestFrame:
    """Keep the best measured main view, only for the same camera, subjects and frame."""

    def __init__(self):
        self.scores = {}

    def record(self, context, names):
        scene = context.scene
        camera = scene.camera
        metrics = assess(context, names, camera)
        if not metrics:
            return {}
        key = (camera.session_uid, scene.frame_current, tuple(names))
        score = (metrics["clipped_count"], abs(0.85 - metrics["frame_span"]))
        if key not in self.scores or score < self.scores[key]:
            if (
                context.preferences.edit.use_global_undo
                and context.mode == "OBJECT"
                and bpy.ops.ed.undo_push.poll()
            ):
                result = bpy.ops.ed.undo_push(message="Kiln • Best framing")
                metrics["undo_checkpoint"] = "FINISHED" in result
            self.scores[key] = score
        return metrics


def protect_framing(context, subject_names, original, candidate):
    """Discard a proposed correction if it clips more objects than the existing shot."""
    before = assess(context, subject_names, original)
    after = assess(context, subject_names, candidate)
    if before and after and after["clipped_count"] > before["clipped_count"]:
        raise ValueError(
            "Kept prior framing. Proposed camera clipped more subject bounds. Increase margin or change direction."
        )
