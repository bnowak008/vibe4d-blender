"""Scene edits run inside Kiln's undo operator. Output jobs are reviewed separately."""

import base64
from contextlib import contextmanager
import json
import os
from pathlib import Path
import struct
import tempfile

import bpy
from mathutils import Vector

EDITS = {
    "manage_object",
    "delete_objects",
    "join_objects",
    "world_preset",
    "render_settings",
}


def lookup(context, name):
    obj = context.view_layer.objects.get(name)
    if obj is None or not obj.visible_get() or not obj.is_editable:
        raise ValueError(f"Choose a visible, editable object. Could not use {name!r}.")
    return obj


def named_objects(context, names):
    if len(set(names)) != len(names):
        raise ValueError("Use each object name once")
    return [lookup(context, name) for name in names]


def single_mesh(obj):
    if obj.type != "MESH" or obj.data.users != 1 or not obj.data.is_editable:
        raise ValueError("Choose an editable single-user mesh")


@contextmanager
def selection(context, objects):
    """Restore by name because joining meshes invalidates source pointers."""
    previous = [obj.name for obj in context.selected_objects]
    active = context.view_layer.objects.active
    active_name = active.name if active else ""
    try:
        for obj in context.selected_objects:
            obj.select_set(False)
        for obj in objects:
            obj.select_set(True)
        if set(context.selected_objects) != set(objects):
            raise ValueError("Could not select exactly the requested objects")
        context.view_layer.objects.active = objects[0]
        yield
    finally:
        for obj in context.selected_objects:
            obj.select_set(False)
        for name in previous:
            obj = context.view_layer.objects.get(name)
            if obj:
                obj.select_set(True)
        context.view_layer.objects.active = context.view_layer.objects.get(active_name)


def checked(result):
    if "FINISHED" not in result:
        raise ValueError("Blender declined this edit")


def manage(context, args):
    obj = lookup(context, args["target"])
    action = args["action"]
    options = {
        "rename": {"name"},
        "duplicate": {"location", "name"},
        "collection": {"collection"},
        "parent": {"parent"},
        "apply_modifier": {"modifier"},
    }
    if set(args) - {"target", "action"} - options.get(action, set()):
        raise ValueError(f"Unexpected parameter for {action}")
    if (
        action in options
        and action != "duplicate"
        and not options[action] <= args.keys()
    ):
        raise ValueError(f"Supply {next(iter(options[action]))} for {action}")
    if action == "rename":
        if (
            bpy.data.objects.get(args["name"]) not in (None, obj)
            or len(args["name"].encode()) > 63
        ):
            raise ValueError("Choose a unique name up to 63 bytes")
        obj.name = args["name"]
    elif action == "duplicate":
        copy = obj.copy()
        try:
            if obj.data:
                copy.data = obj.data.copy()
            if "name" in args:
                copy.name = args["name"]
            context.collection.objects.link(copy)
            if "location" in args:
                matrix = obj.matrix_world.copy()
                matrix.translation = args["location"]
                copy.matrix_world = matrix
        except Exception:
            bpy.data.objects.remove(copy, do_unlink=True)
            raise
    elif action in {"parent", "unparent", "ground"}:
        if obj.constraints or obj.animation_data:
            raise ValueError("Transform edits require an unrigged object")
        matrix = obj.matrix_world.copy()
        if action == "ground":
            if obj.type not in {"MESH", "CURVE", "FONT"}:
                raise ValueError("Grounding requires geometry")
            evaluated = obj.evaluated_get(context.evaluated_depsgraph_get())
            matrix.translation.z -= min(
                (evaluated.matrix_world @ Vector(c)).z for c in evaluated.bound_box
            )
        else:
            parent = lookup(context, args["parent"]) if action == "parent" else None
            if parent == obj or parent in obj.children_recursive:
                raise ValueError("Cannot create a parenting cycle")
            inverse = parent.matrix_world.inverted() if parent else None
            obj.parent = parent
            obj.parent_type = "OBJECT"
            if inverse is not None:
                obj.matrix_parent_inverse = inverse
        obj.matrix_world = matrix
    elif action == "collection":
        if len(obj.users_scene) > 1 or any(
            not c.is_editable for c in obj.users_collection
        ):
            raise ValueError(
                "Cannot move an object shared across scenes or linked collections"
            )
        name = args["collection"]
        dest = bpy.data.collections.get(name)
        if dest is None:
            dest = bpy.data.collections.new(name)
            context.scene.collection.children.link(dest)
        elif not dest.is_editable or dest not in list(
            context.scene.collection.children_recursive
        ):
            raise ValueError("Choose an editable collection in this scene")
        if obj.name not in dest.objects:
            dest.objects.link(obj)
        for old in list(obj.users_collection):
            if old != dest:
                old.objects.unlink(obj)
    elif action in {"smooth", "flat"}:
        single_mesh(obj)
        for face in obj.data.polygons:
            face.use_smooth = action == "smooth"
        obj.data.update()
    else:
        single_mesh(obj)
        with selection(context, [obj]):
            if action == "center_origin":
                checked(
                    bpy.ops.object.origin_set(type="ORIGIN_GEOMETRY", center="BOUNDS")
                )
            elif action == "apply_modifier":
                if not obj.modifiers.get(args["modifier"]):
                    raise ValueError("Use the exact modifier name")
                checked(bpy.ops.object.modifier_apply(modifier=args["modifier"]))
            else:
                raise ValueError("Unknown edit")


def edit(tool, args, context):
    scene = context.scene
    if tool == "manage_object":
        manage(context, args)
    elif tool in {"delete_objects", "join_objects"}:
        objects = named_objects(context, args["objects"])
        if any(len(o.users_scene) > 1 for o in objects):
            raise ValueError("Cannot remove objects shared across scenes")
        if tool == "delete_objects":
            for obj in objects:
                bpy.data.objects.remove(obj, do_unlink=True)
        else:
            if len(objects) < 2:
                raise ValueError("Join requires at least two meshes")
            for obj in objects:
                single_mesh(obj)
                if obj.modifiers or obj.data.shape_keys or obj.children:
                    raise ValueError(
                        "Join requires plain meshes without modifiers, shape keys or children"
                    )
            with selection(context, objects):
                checked(bpy.ops.object.join())
    elif tool == "world_preset":
        preset = args["preset"]
        world = bpy.data.worlds.new("Kiln " + preset.title())
        try:
            world.use_nodes = True
            tree = world.node_tree
            bg = next(n for n in tree.nodes if n.type == "BACKGROUND")
            bg.inputs["Strength"].default_value = args.get("strength", 1)
            if preset == "sky":
                if "color" in args:
                    raise ValueError("Sky derives its color automatically")
                sky = tree.nodes.new("ShaderNodeTexSky")
                sky.location = (-450, 0)
                tree.links.new(sky.outputs[0], bg.inputs["Color"])
            else:
                color = args.get(
                    "color",
                    [0.65, 0.68, 0.75] if preset == "studio" else [0.012, 0.014, 0.018],
                )
                bg.inputs["Color"].default_value = (*color, 1)
            scene.world = world
        except Exception:
            bpy.data.worlds.remove(world)
            raise
    elif tool == "render_settings":
        render = scene.render
        if not args:
            raise ValueError("Supply at least one setting")
        engine = args.get("engine", render.engine)
        if "samples" in args and (engine != "CYCLES" or not hasattr(scene, "cycles")):
            raise ValueError("Samples require Cycles")
        render.engine = engine
        if "width" in args or "height" in args:
            render.resolution_x = args.get("width", render.resolution_x)
            render.resolution_y = args.get("height", render.resolution_y)
            render.resolution_percentage = 100
        if "samples" in args:
            scene.cycles.samples = args["samples"]


def render_info(context):
    scene = context.scene
    render = scene.render
    info = {
        "engine": render.engine,
        "camera": scene.camera.name if scene.camera else None,
        "width": render.resolution_x * render.resolution_percentage // 100,
        "height": render.resolution_y * render.resolution_percentage // 100,
        "frame": scene.frame_current,
    }
    if render.engine == "CYCLES":
        info["samples"] = scene.cycles.samples
    return info


def run_edit(tool, args, context):
    before = set(context.scene.objects)
    result = bpy.ops.kiln.build(
        "EXEC_DEFAULT", True, tool=tool, payload=json.dumps(args)
    )
    checked(result)
    context.view_layer.update()
    scene = context.scene
    if tool == "render_settings":
        return True, render_info(context)
    if tool == "world_preset":
        return True, {"world": scene.world.name, "preset": args["preset"]}
    if tool == "delete_objects":
        deleted = [n for n in args["objects"] if n not in scene.objects]
        return len(deleted) == len(args["objects"]), {"deleted": deleted}
    action = args.get("action", "join")
    if action == "duplicate":
        (obj,) = set(scene.objects) - before
    else:
        name = (
            args["objects"][0]
            if action == "join"
            else args["name"] if action == "rename" else args["target"]
        )
        obj = scene.objects[name]
    info = {
        "object": obj.name,
        "action": action,
        "location": list(obj.matrix_world.translation),
        "parent": obj.parent.name if obj.parent else None,
        "collections": [c.name for c in obj.users_collection],
        "modifiers": [m.name for m in obj.modifiers],
    }
    if obj.type == "MESH":
        info.update(faces=len(obj.data.polygons))
        if action in {"smooth", "flat"}:
            info["smooth_faces"] = sum(p.use_smooth for p in obj.data.polygons)
    return True, info


def output_path(path, extensions):
    if (
        not isinstance(path, str)
        or not path.strip()
        or any(not c.isprintable() for c in path)
    ):
        raise ValueError("Supply a valid file path")
    if path.startswith("//") or not Path(path).is_absolute():
        if not bpy.data.filepath:
            raise ValueError("Save the blend file first or provide an absolute path")
        path = Path(bpy.data.filepath).parent / path.removeprefix("//")
    path = Path(path)
    path = path.parent.resolve(strict=True) / path.name
    if not path.parent.is_dir() or path.suffix not in extensions:
        raise ValueError("Expected an existing folder and " + ", ".join(extensions))
    if os.path.lexists(path):
        raise ValueError("File already exists. Choose a new name.")
    return path


def export_objects(context, names):
    objects = named_objects(context, names)
    if any(o.type not in {"MESH", "CURVE"} for o in objects):
        raise ValueError("Export named meshes or curves only")
    result = dict.fromkeys(objects)
    for obj in objects:
        for child in obj.children_recursive:
            if (
                child.type in {"MESH", "CURVE"}
                and child.visible_get()
                and not child.hide_render
            ):
                result[child] = None
    return list(result)


def review_details(tool, args, context):
    if tool == "export_model":
        path = output_path(args["path"], (".glb", ".gltf", ".obj"))
        objects = export_objects(context, args["objects"])
        return {"path": str(path), "objects": [obj.name for obj in objects]}
    if tool == "render_still":
        if not context.scene.camera:
            raise ValueError("Frame a camera before rendering")
        info = render_info(context)
        info["path"] = (
            str(output_path(args["path"], (".png",)))
            if "path" in args
            else "Render Result only"
        )
        return info
    return args


def embedded_gltf(glb, destination):
    """Embed Blender's binary glTF buffer so a .gltf export has no sidecar writes."""
    with glb.open("rb") as f:
        magic, version, total = struct.unpack("<4sII", f.read(12))
        if magic != b"glTF" or version != 2 or total != glb.stat().st_size:
            raise ValueError("Invalid GLB export")
        size, kind = struct.unpack("<I4s", f.read(8))
        if kind != b"JSON":
            raise ValueError("Missing glTF manifest")
        doc = json.loads(f.read(size))
        if doc.get("buffers"):
            size, kind = struct.unpack("<I4s", f.read(8))
            if kind != b"BIN\0" or len(doc["buffers"]) != 1:
                raise ValueError("Missing embedded glTF data")
            buffer = doc["buffers"][0]
            binary = f.read(size)[: buffer["byteLength"]]
            buffer["uri"] = "data:application/octet-stream;base64," + base64.b64encode(
                binary
            ).decode("ascii")
        destination.write_text(json.dumps(doc), encoding="utf-8")


def render(context, destination):
    scene = context.scene
    settings = scene.render
    if bpy.app.is_job_running("RENDER") or settings.use_multiview:
        raise ValueError("Finish any active render and disable multiview first")
    if settings.engine not in {"CYCLES", "BLENDER_EEVEE", "BLENDER_WORKBENCH"}:
        raise ValueError("Choose a supported Blender render engine")
    previous = (
        settings.use_compositing,
        settings.use_sequencer,
        settings.image_settings.file_format,
    )
    try:
        # Compositor file output nodes must not write unreviewed sidecars.
        settings.use_compositing = False
        settings.use_sequencer = False
        settings.image_settings.file_format = "PNG"
        checked(bpy.ops.render.render(write_still=False, scene=scene.name))
        if destination:
            bpy.data.images["Render Result"].save_render(
                filepath=str(destination), scene=scene
            )
    finally:
        (
            settings.use_compositing,
            settings.use_sequencer,
            settings.image_settings.file_format,
        ) = previous


def output(tool, args, context):
    info = review_details(tool, args, context)
    if "path" not in args:
        render(context, None)
        return info
    path = Path(info["path"])
    with tempfile.TemporaryDirectory(dir=path.parent, prefix=".kiln-") as tmp:
        file = Path(tmp) / ("output" + path.suffix)
        if tool == "render_still":
            render(context, file)
        else:
            with selection(context, named_objects(context, info["objects"])):
                if path.suffix == ".obj":
                    checked(
                        bpy.ops.wm.obj_export(
                            filepath=str(file),
                            export_selected_objects=True,
                            export_materials=False,
                            apply_modifiers=True,
                            check_existing=False,
                        )
                    )
                else:
                    glb = file.with_suffix(".glb")
                    checked(
                        bpy.ops.export_scene.gltf(
                            filepath=str(glb),
                            export_format="GLB",
                            use_selection=True,
                            export_apply=True,
                            export_animations=False,
                            export_skins=False,
                            export_extras=False,
                            check_existing=False,
                        )
                    )
                    if path.suffix == ".gltf":
                        embedded_gltf(glb, file)
        size = file.stat().st_size
        if not size:
            raise ValueError("Empty output")
        # Publish once, with no overwrite even if a file appeared after review.
        os.link(file, path)
        info["bytes"] = size
    return info
