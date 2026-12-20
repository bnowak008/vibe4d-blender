"""Undoable native animation primitives for Blender actions and camera rigs."""

import math
import bpy
from mathutils import Vector


def curves(obj):
    animation = obj.animation_data
    action = animation.action
    if hasattr(animation, "action_slot"):
        for layer in action.layers:
            for strip in layer.strips:
                bag = strip.channelbag(animation.action_slot)
                if bag:
                    yield from bag.fcurves
    else:
        yield from action.fcurves


def key(obj, path, value, frame, interpolation):
    setattr(obj, path, value)
    if not obj.keyframe_insert(data_path=path, frame=frame):
        raise ValueError("Unable to key this channel")
    for curve in curves(obj):
        if curve.data_path == path:
            for point in curve.keyframe_points:
                if point.co.x == frame:
                    point.interpolation = interpolation
            curve.update()


def transform(context, obj, args):
    path = args["channel"]
    value = args["value"]
    if path == "rotation_euler":
        if obj.rotation_mode in {"QUATERNION", "AXIS_ANGLE"}:
            raise ValueError("Rotation keys require an Euler object")
        value = [math.radians(v) for v in value]
    if path == "scale" and any(abs(v) < 1e-6 for v in value):
        raise ValueError("Use nonzero scale")
    if any(getattr(obj, "lock_" + path.removesuffix("_euler"))):
        raise ValueError("Unlock the requested channel first")
    animation = obj.animation_data
    if animation and (
        animation.drivers
        or animation.nla_tracks
        or (
            animation.action
            and (animation.action.users > 1 or not animation.action.is_editable)
        )
    ):
        raise ValueError("Use a single-user editable action without drivers or NLA")
    original = getattr(obj, path).copy()
    try:
        key(obj, path, value, args["frame"], args.get("interpolation", "BEZIER"))
    finally:
        setattr(obj, path, original)
        scene = context.scene
        scene.frame_set(scene.frame_current, subframe=scene.frame_subframe)


def orbit(context, target, args, points, aim):
    scene = context.scene
    start = args.get("start", 1)
    duration = args.get("frames", 120)
    if any(o.get("kiln_orbit") == target for o in scene.objects):
        raise ValueError("A Kiln turntable already exists for this subject")
    center = Vector([(min(axis) + max(axis)) * 0.5 for axis in zip(*points)])
    # Enclose every azimuth, including the object's children.
    radius = max((p - center).xy.length for p in points)
    extent = max(abs(p.z - center.z) for p in points)
    if radius <= 0:
        raise ValueError("Choose a nonempty product")
    bounds = [
        center + Vector((x * radius, y * radius, z * extent))
        for x in (-1, 1)
        for y in (-1, 1)
        for z in (-1, 1)
    ]
    rig = bpy.data.objects.new("Kiln Orbit", None)
    data = bpy.data.cameras.new("Kiln Turntable")
    camera = bpy.data.objects.new("Kiln Turntable", data)
    original = (scene.camera, scene.frame_start, scene.frame_end, scene.frame_current)
    try:
        rig["kiln_orbit"] = target
        rig.location = center
        rig.empty_display_size = radius * 0.3
        data.lens = args.get("lens_mm", 65)
        aim(
            camera,
            dict(direction=[0, -1, args.get("elevation", 0.16)], margin=1.12),
            context,
            bounds,
        )
        camera.location -= center
        camera.parent = rig
        for obj in (rig, camera):
            context.collection.objects.link(obj)
        for frame, angle in ((start, 0), (start + duration, math.tau)):
            key(rig, "rotation_euler", (0, 0, angle), frame, "LINEAR")
        scene.camera = camera
        scene.frame_start = start
        scene.frame_end = start + duration - 1
        scene.frame_set(start)
    except Exception:
        scene.camera, scene.frame_start, scene.frame_end, current = original
        scene.frame_set(current)
        for obj in (camera, rig):
            bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.cameras.remove(data)
        raise
