"""Project collections for Kiln creations. Never infer ownership from a name."""

from contextlib import contextmanager
import re
import bpy

_active = None
_revising = False


def revising():
    return _revising


def family(name):
    return re.sub(r"[ ._-]*\d+$", "", name).strip() or "Objects"


def category(obj):
    root = obj
    while root.parent and root.parent.type == "MESH":
        root = root.parent
    if root.type in ("CAMERA", "LIGHT"):
        return "Cameras" if root.type == "CAMERA" else "Lighting"
    generator = root.data.get("kiln_generator") if root.type == "MESH" else ""
    if generator in {"create_grass", "create_plant"}:
        return "Vegetation"
    if generator == "create_rock":
        return "Landscape"
    name = family(root.name)
    if re.search(
        r"grass|blade|leaf|leaves|flower|plant|fern|tree|bush|moss", name, re.I
    ):
        return "Vegetation"
    if re.search(r"rock|stone|pebble|cliff|terrain|ground|landscape|sand", name, re.I):
        return "Landscape"
    if re.search(r"backdrop|studio|floor|sweep", name, re.I):
        return "Studio"
    if root.type == "EMPTY":
        return "Controls"
    return "Models"


def organize(context, objects, chat, title, automatic=False):
    """Move only single-linked local objects. Preserve parenting and world transforms."""
    scene = context.scene
    created = []
    moved = []
    cache = {}

    def folder(parent, key, label):
        path = (parent, key)
        if path in cache:
            return cache[path]
        col = next(
            (
                c
                for c in parent.children
                if c.get("kiln_group") == key and c.get("kiln_project") == chat
            ),
            None,
        )
        if not col:
            col = bpy.data.collections.new(label[:60])
            created.append(col)
            col["kiln_group"] = key
            col["kiln_project"] = chat
            parent.children.link(col)
        if (
            not col.is_editable
            or col.hide_render
            or col.hide_viewport
            or col.hide_select
        ):
            raise ValueError("Make the project collections visible and editable first")
        cache[path] = col
        return col

    try:
        for obj in sorted(objects, key=lambda x: x.name):
            if (
                not obj.is_editable
                or len(obj.users_collection) != 1
                or len(obj.users_scene) != 1
            ):
                continue
            source = obj.users_collection[0]
            if not source.is_editable or (
                automatic
                and source not in (context.collection, scene.collection)
                and not source.get("kiln_project")
            ):
                continue
            group = category(obj)
            root = folder(scene.collection, "root", "Kiln · " + title)
            dest = folder(root, group, group)
            if group in ("Vegetation", "Landscape"):
                design = obj.data.get("kiln_generator") if obj.type == "MESH" else ""
                kind = {
                    "create_grass": "Grass",
                    "create_rock": "Rock",
                    "create_plant": "Plants",
                }.get(design, family(obj.name))
                dest = folder(dest, group + "/" + kind, kind)
            elif group == "Models":
                owner = obj
                while owner.parent and owner.parent.type == "MESH":
                    owner = owner.parent
                kind = family(owner.name)
                dest = folder(dest, group + "/" + kind, kind)
            if source == dest:
                continue
            dest.objects.link(obj)
            moved.append((obj, source, dest))
            source.objects.unlink(obj)
        if moved:
            context.view_layer.update()
            if any(o.name not in context.view_layer.objects for o, _, _ in moved):
                raise ValueError("Project collection is excluded from this view layer")
        return len(moved)
    except Exception:
        for o, src, dst in reversed(moved):
            if o.name not in src.objects:
                src.objects.link(o)
            dst.objects.unlink(o)
        for c in reversed(created):
            bpy.data.collections.remove(c)
        raise


@contextmanager
def project(chat, title, revising=False):
    global _active, _revising
    previous = _revising
    _revising = revising
    old = _active
    _active = (chat, title) if chat else None
    try:
        yield
    finally:
        _active = old
        _revising = previous


def created(context, before):
    if _active:
        new = set(context.scene.objects) - before
        if new:
            try:
                organize(context, new, *_active, automatic=True)
            except Exception as exc:
                print("Kiln kept original collections:", exc)


class KILN_OT_organize_assets(bpy.types.Operator):
    """Sort selected single-collection objects into this chat's project and category folders"""

    bl_idname = "kiln.organize_assets"
    bl_label = "Kiln: Organize Selected Assets"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and bool(context.selected_objects)

    def execute(self, context):
        from ..utils.history_manager import history_manager

        try:
            count = organize(
                context,
                context.selected_objects,
                history_manager.get_current_chat_id(context),
                "Scene assets",
            )
        except Exception as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        self.report({"INFO"}, f"Organized {count} objects")
        return {"FINISHED"} if count else {"CANCELLED"}
