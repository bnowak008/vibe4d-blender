"""Undoable scene construction with a fixed set of Blender operations."""

import json
import math

from . import modeling, bottle, animation, interiors, layout_tools

import bmesh
import bpy
from mathutils import Vector, Matrix
from bpy_extras.object_utils import world_to_camera_view


from .registry import TOOLS, FINISHES
from . import scene_ops


def validate_value(key, value, spec):
    kind = spec["type"]
    if kind in ("number", "integer"):
        if (
            (kind == "integer" and type(value) != int)
            or type(value) not in (float, int)
            or not spec["minimum"] <= value <= spec["maximum"]
        ):
            raise ValueError(
                f"{key} must be between {spec['minimum']} and {spec['maximum']}"
            )
    elif kind == "array":
        if (
            not isinstance(value, list)
            or not spec["minItems"] <= len(value) <= spec["maxItems"]
        ):
            low, high = spec["minItems"], spec["maxItems"]
            expected = str(low) if low == high else f"{low} to {high}"
            raise ValueError(f"{key} must be an array of {expected} items")
        for index, item in enumerate(value):
            validate_value(f"{key}[{index}]", item, spec["items"])
    elif not isinstance(value, str) or not value.strip() or "\0" in value:
        raise ValueError(f"Invalid {key}")
    if "maxLength" in spec and len(value) > spec["maxLength"]:
        raise ValueError(f"{key} is too long")
    if "enum" in spec and value not in spec["enum"]:
        raise ValueError(f"Choose {key} from {spec['enum']}")


def validate(tool, args, context):
    if context.mode != "OBJECT":
        raise ValueError("Switch to Object Mode first")
    spec = TOOLS[tool]
    for key in spec["required"]:
        if key not in args:
            raise ValueError(f"Missing {key}")
    for key, value in args.items():
        if key not in spec["properties"]:
            raise ValueError(f"Unknown {tool} parameter {key}")
        validate_value(key, value, spec["properties"][key])
    if tool == "create_primitive":
        size = args.get("dimensions", [2, 2, 2])
        smallest = min(size[:2] if args["shape"] == "plane" else size)
        if smallest < 0.0001:
            raise ValueError("Each mesh dimension must be at least 0.0001")
        if args.get("bevel", 0) and (
            args["shape"] == "plane" or args["bevel"] >= smallest / 2
        ):
            raise ValueError(
                "Bevel requires a solid and a width below half its smallest dimension"
            )


def mesh_geometry(mesh, args):
    bm = bmesh.new()
    try:
        shape = args["shape"]
        if shape == "cube":
            bmesh.ops.create_cube(bm, size=2)
        elif shape == "plane":
            bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=1)
        elif shape == "sphere":
            bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=1)
        else:
            bmesh.ops.create_cone(
                bm,
                cap_ends=True,
                segments=32,
                radius1=1,
                radius2=0 if shape == "cone" else 1,
                depth=2,
            )
        bm.to_mesh(mesh)
    finally:
        bm.free()
    x, y, z = args.get("dimensions", [2, 2, 2])
    mesh.transform(Matrix.Diagonal((x / 2, y / 2, z / 2 if shape != "plane" else 1, 1)))
    if shape == "sphere":
        for face in mesh.polygons:
            face.use_smooth = True
    mesh.update()


def vessel_geometry(mesh, args):
    """Revolve a closed glass cross-section around Z, leaving the mouth open."""
    style = args.get("style", "bottle")
    radius = args.get("diameter", 0.066) / 2
    height = args.get("height", 0.23)
    profile = bottle.vessel_profile(style, radius, height)
    verts, faces = bottle.revolve(profile, bottle.SEGMENTS)
    mesh.from_pydata(verts, [], faces)
    for face in mesh.polygons:
        face.use_smooth = True
    mesh.update()


def lathe_geometry(mesh, args):
    """Use a single vertex at each pole so profiles may end on the axis."""
    profile = args["profile"]
    if (
        any(r < 0 for r, z in profile)
        or any(not r for r, z in profile[1:-1])
        or not any(r for r, z in profile)
        or profile[0][1] >= profile[-1][1]
    ):
        raise ValueError("Use increasing height and positive radii except at endpoints")
    flutes = args.get("flutes", 0)
    count = max(96, flutes * 8)
    verts, faces = [], []
    previous = None
    for index, (r, z) in enumerate(profile):
        if index:
            prev_r, prev_z = profile[index - 1]
            if z < prev_z or (z == prev_z and r == prev_r):
                raise ValueError("Profile must ascend with distinct adjacent points")
        start = len(verts)
        if r == 0:
            verts.append((0, 0, z))
            ring = [start] * count
        else:
            ring = list(range(start, start + count))
            for i in range(count):
                angle = math.tau * i / count
                radius = r * (0.97 + 0.03 * math.cos(flutes * angle))
                verts.append((radius * math.cos(angle), radius * math.sin(angle), z))
        if previous is not None:
            for i in range(count):
                faces.append(
                    tuple(
                        dict.fromkeys(
                            (previous[i - 1], previous[i], ring[i], ring[i - 1])
                        )
                    )
                )
        elif r:
            faces.append(tuple(reversed(ring)))
        previous = ring
    if profile[-1][0]:
        faces.append(tuple(previous))
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    for poly in mesh.polygons:
        poly.use_smooth = abs(poly.normal.z) < 0.99999


def lettering(context, text, width, height, radius, spacing):
    """Triangulate Blender's bundled font and split long strokes before bending."""
    font = bpy.data.curves.new("Kiln lettering", "FONT")
    obj = bpy.data.objects.new("Kiln lettering", font)
    bm = bmesh.new()
    try:
        font.body = text
        font.space_character = spacing
        font.align_x = "CENTER"
        font.resolution_u = 6
        context.collection.objects.link(obj)
        evaluated = obj.evaluated_get(context.evaluated_depsgraph_get())
        bm.from_mesh(evaluated.to_mesh())
        if not bm.faces:
            raise ValueError("No printable characters in label")
        x, y, _ = zip(*(v.co[:] for v in bm.verts))
        scale = min(width / (max(x) - min(x)), height / (max(y) - min(y)))
        center = Vector(((max(x) + min(x)) / 2, (max(y) + min(y)) / 2, 0))
        for v in bm.verts:
            v.co = (v.co - center) * scale
        steps = math.ceil(width / (radius * 0.09))
        for i in range(1, steps):
            bmesh.ops.bisect_plane(
                bm,
                geom=[*bm.verts, *bm.edges, *bm.faces],
                plane_co=(width * (i / steps - 0.5), 0, 0),
                plane_no=(1, 0, 0),
                dist=radius * 1e-6,
            )
        bm.verts.index_update()
        return (
            [(v.co.x / radius, v.co.y) for v in bm.verts],
            [tuple(v.index for v in f.verts) for f in bm.faces],
        )
    finally:
        bm.free()
        bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.curves.remove(font)


def label_geometry(mesh, args, target, context):
    bounds = target.bound_box
    low, high = min(v[2] for v in bounds), max(v[2] for v in bounds)
    radius = args.get("radius", max(abs(v[0]) for v in bounds) * 1.01)
    height = args.get("height", (high - low) * 0.31)
    z = args.get("center_z", low + (high - low) * 0.31)
    if (
        "center_z" not in args
        and "height" not in args
        and args.get("slot", "body") == "body"
    ):
        for child in target.children:
            if (
                child.get("kiln_part") == "Liquid"
                and 0.27 * high < child.data.get("level_z", 0) < 0.48 * high
            ):
                height = min(0.17 * high, child.data["level_z"] - 0.14 * high)
                z = 0.095 * high + height / 2
    if min(radius, height) < 0.00001:
        raise ValueError("Supply positive label radius and height")
    arc = math.radians(args.get("arc_degrees", 240))
    rotation = math.radians(args.get("rotation_degrees", 0))

    def point(angle, y, r):
        a = angle + rotation
        return (r * math.sin(a), -r * math.cos(a), z + y)

    width = min(arc * 0.84, 2.15) * radius
    verts, faces = [], []
    logo = args.get("emblem", "none")
    subtitle = args.get("subtitle")

    def text_line(text, w, h, offset, spacing):
        letters, polys = lettering(context, text, w, h, radius, spacing)
        start = len(verts)
        verts.extend(point(a, y + offset, radius * 1.004) for a, y in letters)
        faces.extend(tuple(start + i for i in face) for face in polys)

    top = 0.15 if logo != "none" else 0.36
    bottom = -0.17 if subtitle else -0.36
    text_line(
        args["text"],
        width,
        (top - bottom) * height,
        (top + bottom) * height / 2,
        args.get("tracking", 1),
    )
    if subtitle:
        text_line(subtitle, width * 0.75, height * 0.11, -height * 0.29, 1.16)
    accent_start = len(faces)
    if logo != "none":
        size = min(height * 0.095, width * 0.17, radius * 0.19)
        center = len(verts)
        verts.append(point(0, height * 0.29, radius * 1.012))
        count = {"star": 10, "diamond": 4, "seal": 48}[logo]
        for i in range(count):
            angle = math.pi / 2 + math.tau * i / count
            r = size * (0.46 if logo == "star" and i % 2 else 1)
            verts.append(
                point(
                    math.cos(angle) * r / radius,
                    height * 0.29 + math.sin(angle) * r,
                    radius * 1.012,
                )
            )
            faces.append((center, center + 1 + i, center + 1 + (i + 1) % count))

        if logo == "seal":
            # A cut foil rosette with negative space around the central medallion.
            for i in range(96):
                t = i * math.tau / 96
                outer = size * (1.33 + 0.085 * math.cos(16 * t))
                start = len(verts)
                for r in (1.10 * size, outer):
                    verts.append(
                        point(
                            math.cos(t) * r / radius,
                            height * 0.29 + math.sin(t) * r,
                            radius * 1.006,
                        )
                    )
                prev = start - 2 if i else start + 190
                faces.append((prev, prev + 1, start + 1, start))
            for side in (-1, 1):
                for j in range(2):
                    for i in range(49):
                        u = i / 48
                        x = side * (size * 1.65 + (width * 0.42 - size * 1.65) * u)
                        y = height * 0.29 + (0.5 - j) * size * 0.48 * (1 - u)
                        h = 0.045 * size * (1 - 0.85 * u)
                        start = len(verts)
                        for offset in (-h, h):
                            verts.append(point(x / radius, y + offset, radius * 1.005))
                        if i:
                            face = (start - 2, start, start + 1, start - 1)
                            faces.append(face if side == 1 else face[::-1])

    def strip(low, high, r):
        for i in range(129):
            k = len(verts)
            verts.extend(point(arc * (i / 128 - 0.5), y, r) for y in (low, high))
            if i:
                faces.append((k - 2, k, k + 1, k - 1))

    if args.get("border") == "double":
        for side in (-1, 1):
            for mid, half in ((0.46, 0.012), (0.42, 0.004)):
                strip(
                    height * (side * mid - half),
                    height * (side * mid + half),
                    radius * 1.004,
                )
    paper_start = len(faces)
    strip(-height / 2, height / 2, radius)
    mesh.from_pydata(verts, [], faces)
    for poly in mesh.polygons:
        poly.material_index = (
            1 if poly.index < accent_start else 2 if poly.index < paper_start else 0
        )
        poly.use_smooth = True
    mesh.update()


def label_for(target, args):
    slot = args.get("slot", "body")
    matches = [
        child
        for child in target.children
        if child.type == "MESH" and child.data.get("kiln_label_slot") == slot
    ]
    if len(matches) > 1:
        raise ValueError(
            "Multiple labels in this slot. Inspect the children before editing."
        )
    return matches[0] if matches else None


def mesh_target(context, args):
    obj = context.view_layer.objects.get(args["target"])
    if not obj or obj.type != "MESH" or not obj.visible_get() or not obj.data.vertices:
        raise ValueError("Choose a visible non-empty mesh by exact name")
    return obj


def replace_finish(target, args):
    if not target.is_editable or not target.data.is_editable or target.data.users != 1:
        raise ValueError("Choose an editable single-user mesh")
    preset = args["preset"]
    color, metallic, roughness = FINISHES[preset]
    mat = bpy.data.materials.new(target.name + " " + preset.title())
    try:
        material_settings(
            mat,
            dict(
                {"color": color, "metallic": metallic, "roughness": roughness}, **args
            ),
            preset == "glass",
        )
        if target.material_slots:
            target.active_material = mat
        else:
            target.data.materials.append(mat)
    except Exception:
        bpy.data.materials.remove(mat)
        raise


def subject_bounds(context, target):
    graph = context.evaluated_depsgraph_get()
    points = []
    for item in [target, *target.children_recursive]:
        if item.type == "MESH" and item.visible_get():
            mesh = item.evaluated_get(graph)
            points.extend(mesh.matrix_world @ Vector(v) for v in mesh.bound_box)
    return points


def studio_lights(target, context):
    return [
        o
        for o in context.scene.objects
        if o.type == "LIGHT" and o.get("kiln_studio_target") == target
    ]


def tune_studio(target, context, stops):
    lights = studio_lights(target, context)
    if len(lights) != 4 or any(
        o.data.type != "AREA"
        or not o.data.is_editable
        or o.data.users != 1
        or o.data.animation_data
        or not o.get("kiln_base_watts")
        for o in lights
    ):
        raise ValueError(
            "Need four original, editable Kiln studio lights without shared or animated data"
        )
    before = [o.data.energy for o in lights]
    try:
        for o in lights:
            o.data.energy = o["kiln_base_watts"] * 2**stops
    except Exception:
        for o, power in zip(lights, before):
            o.data.energy = power
        raise


def product_studio(target, context, color, stops=0):
    """One seamless sweep and four softboxes scaled to the subject."""
    if any(o.get("kiln_studio_target") == target for o in context.scene.objects):
        raise ValueError(
            "This subject already has a Kiln studio. Reuse the existing lights."
        )
    points = subject_bounds(context, target)
    lo, hi = (Vector([f(axis) for axis in zip(*points)]) for f in (min, max))
    scale = max(hi - lo) / 0.23
    if not 0.001 < scale < 1000:
        raise ValueError("Choose a product with a nonzero height or width")
    base = (lo + hi) / 2
    base.z = lo.z

    def position(x, y, z):
        return base + Vector((x, y, z)) * scale

    path = [(-2, 0)]
    for i in range(33):
        angle = math.pi * i / 64
        path.append((0.40 + 0.25 * math.sin(angle), 0.25 * (1 - math.cos(angle))))
    path.append((0.65, 1.5))
    verts = [(x * scale, y * scale, z * scale) for y, z in path for x in (-2, 2)]
    faces = [(i, i + 1, i + 3, i + 2) for i in range(0, len(verts) - 2, 2)]
    objects = []
    blocks = []
    try:
        mesh = bpy.data.meshes.new("Kiln Sweep")
        blocks.append((bpy.data.meshes, mesh))
        mesh.from_pydata(verts, [], faces)
        mesh.update()
        for face in mesh.polygons:
            face.use_smooth = True
        mat = bpy.data.materials.new("Kiln Studio Paper")
        blocks.append((bpy.data.materials, mat))
        material_settings(mat, dict(color=color, roughness=0.44))
        mesh.materials.append(mat)
        sweep = bpy.data.objects.new("Kiln Sweep", mesh)
        objects.append(sweep)
        sweep.location = base
        sweep["kiln_studio_target"] = target
        for name, xyz, width, height, watts, tint in (
            ("Key", (-0.22, -0.14, 0.215), 0.095, 0.32, 0.69, (1, 0.93, 0.82)),
            ("Rim", (0.23, 0.12, 0.215), 0.055, 0.30, 1.15, (1, 1, 1)),
            ("Backdrop", (-0.08, 0.31, 0.25), 0.42, 0.4, 3.2, (1, 0.88, 0.67)),
            ("Fill", (0.05, -0.30, 0.34), 0.23, 0.15, 0.23, (1, 1, 1)),
        ):
            data = bpy.data.lights.new("Kiln " + name, "AREA")
            blocks.append((bpy.data.lights, data))
            data.shape = "RECTANGLE"
            data.size = width * scale
            data.size_y = height * scale
            data.energy = watts * scale**2
            data.color = tint
            lamp = bpy.data.objects.new(data.name, data)
            lamp["kiln_studio_target"] = target
            lamp["kiln_base_watts"] = data.energy
            data.energy *= 2**stops
            objects.append(lamp)
            aim(
                lamp,
                dict(
                    location=position(*xyz),
                    aim_at=(
                        position(0, 0.65, 0.13)
                        if name == "Backdrop"
                        else position(0, 0, 0.1)
                    ),
                ),
                context,
                [],
            )
        for item in objects:
            context.collection.objects.link(item)
        context.view_layer.update()
        if not all(item.visible_get() for item in objects):
            raise ValueError("Choose a visible collection for the studio")
    except Exception:
        for item in objects:
            bpy.data.objects.remove(item, do_unlink=True)
        for collection, block in blocks:
            collection.remove(block)
        raise


def framing_bounds(context, args, target):
    points = subject_bounds(context, target)
    for name in dict.fromkeys(args.get("include", [])):
        if name != target.name:
            points.extend(
                subject_bounds(context, mesh_target(context, {"target": name}))
            )
    return points


def frame_camera(context, args, target):
    camera = context.scene.camera
    if "camera" in args:
        camera = context.view_layer.objects.get(args["camera"])
        if not camera and (context.scene.camera or args["camera"] in bpy.data.objects):
            raise ValueError("Unknown camera. Omit camera to reuse the active camera.")
        if camera and camera.type != "CAMERA":
            raise ValueError("That name belongs to a non-camera object.")
    if camera and (
        not camera.is_editable
        or not camera.data.is_editable
        or camera.data.users != 1
        or camera.parent
        or camera.constraints
        or camera.animation_data
        or camera.data.animation_data
        or camera.data.type != "PERSP"
        or camera.data.shift_x
        or camera.data.shift_y
    ):
        raise ValueError("Choose a single-user, unrigged, unshifted perspective camera")
    direction = Vector(args.get("direction", [0, -1, 0.12]))
    if direction.length < 1e-5:
        raise ValueError("Camera direction cannot be zero")
    data = camera.data.copy() if camera else bpy.data.cameras.new("Kiln Camera")
    temp = bpy.data.objects.new("Kiln Camera", data)
    try:
        data.lens = args.get("lens_mm", 55)
        if args.get("composition") == "auto" and "direction" not in args:
            names = dict.fromkeys([target.name, *args.get("include", [])])
            groups = [
                subject_bounds(context, mesh_target(context, {"target": name}))
                for name in names
            ]
            args = dict(args, direction=layout_tools.compose(groups))
        aim(temp, args, context, framing_bounds(context, args, target))
        if camera:
            from .assets import revising

            if revising():
                from .refinement import protect_framing

                temp.matrix_world = Matrix.LocRotScale(
                    temp.location, temp.rotation_euler, None
                )
                protect_framing(
                    context, [target.name, *args.get("include", [])], camera, temp
                )
            camera.matrix_world = Matrix.LocRotScale(
                temp.location, temp.rotation_euler, None
            )
            camera.data.lens = data.lens
            camera.data.clip_start = data.clip_start
            camera.data.clip_end = data.clip_end
        else:
            if "camera" in args:
                temp.name = args["camera"]
            context.collection.objects.link(temp)
            camera = temp
        context.scene.camera = camera
    finally:
        if context.scene.camera != temp:
            bpy.data.objects.remove(temp, do_unlink=True)
            bpy.data.cameras.remove(data)


def material_settings(mat, args, glass=False):
    mat.use_nodes = True
    shader = next(
        node for node in mat.node_tree.nodes if node.type == "BSDF_PRINCIPLED"
    )
    if glass:
        shader.inputs["Transmission Weight"].default_value = 1.0
        shader.inputs["IOR"].default_value = 1.5
    for key, socket in (
        ("transmission", "Transmission Weight"),
        ("ior", "IOR"),
        ("coat", "Coat Weight"),
    ):
        if key in args:
            shader.inputs[socket].default_value = args[key]
    mat.diffuse_color = (*args.get("color", [1.0 if glass else 0.8] * 3), 1)
    mat.roughness = args.get("roughness", 0.055 if glass else 0.5)
    mat.metallic = args.get("metallic", 0)
    for key, value in (
        ("Base Color", mat.diffuse_color),
        ("Roughness", mat.roughness),
        ("Metallic", mat.metallic),
    ):
        shader.inputs[key].default_value = value
    modeling.surface(mat, shader, args)
    modeling.natural_finish(mat, shader, args)
    modeling.layered_finish(mat, shader, args)


def selected_bounds(context):
    depsgraph = context.evaluated_depsgraph_get()
    points = []
    for selected in context.selected_objects:
        if selected.type == "MESH":
            mesh = selected.evaluated_get(depsgraph)
            if mesh.data.vertices:
                points.extend(mesh.matrix_world @ Vector(v) for v in mesh.bound_box)
    return points


def aim(obj, args, context, points=None):
    if points is None:
        points = selected_bounds(context)
    center = (
        [(min(axis) + max(axis)) / 2 for axis in zip(*points)] if points else [0, 0, 0]
    )
    target = Vector(args.get("aim_at", center))
    if "location" in args:
        obj.location = args["location"]
    elif obj.type == "LIGHT":
        obj.location = target + Vector((4, -4, 6))
    else:
        # Solve the horizontal and vertical frustum inequalities for each
        # evaluated corner. A single enclosing sphere wastes portrait space.
        axis = Vector(
            args.get("direction", (0, -1, 0.12) if "target" in args else (4, -6, 3))
        ).normalized()
        corner = obj.data.view_frame(scene=context.scene)[0]
        sx, sy = abs(corner.x / corner.z), abs(corner.y / corner.z)
        inverse = (-axis).to_track_quat("-Z", "Y").inverted()
        local = [inverse @ (point - target) for point in points]
        margin = args.get("margin", 1.15)
        distance = max(
            (v.z + max(abs(v.x) / sx, abs(v.y) / sy) * margin for v in local),
            default=margin / min(sx, sy),
        )
        nearest = max((v.z for v in local), default=0)
        distance = max(distance * 1.0001, nearest + 0.001, 0.01)
        obj.location = target + axis * distance
        obj.data.clip_start = min(0.1, (distance - nearest) * 0.5)
        obj.data.clip_end = max(1000, distance * 3)
    direction = target - obj.location
    if direction.length < 1e-5:
        raise ValueError("Location and aim point must differ")
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


class KILN_OT_build(bpy.types.Operator):
    bl_idname = "kiln.build"
    bl_label = "Kiln • Build Scene"
    bl_options = {"UNDO"}

    tool: bpy.props.StringProperty()
    payload: bpy.props.StringProperty()

    def execute(self, context):
        from . import assets

        before = set(context.scene.objects)
        status = self._apply(context)
        if "FINISHED" in status:
            assets.created(context, before)
        return status

    def _apply(self, context):
        data = obj = mat = ink = accent = None
        try:
            args = json.loads(self.payload)
            validate(self.tool, args, context)
            if self.tool in interiors.TOOLS:
                interiors.build(self.tool, args, context, material_settings, validate)
                return {"FINISHED"}
            if self.tool == "turntable":
                target = mesh_target(context, args)
                animation.orbit(
                    context, target, args, subject_bounds(context, target), aim
                )
                return {"FINISHED"}
            if self.tool == "keyframe_transform":
                animation.transform(
                    context, scene_ops.lookup(context, args["target"]), args
                )
                return {"FINISHED"}
            if self.tool == "product_studio":
                target = mesh_target(context, args)
                if studio_lights(target, context):
                    if "stops" not in args or "color" in args:
                        raise ValueError(
                            "Existing studio. Supply target and absolute stops only to adjust power."
                        )
                    tune_studio(target, context, args["stops"])
                else:
                    product_studio(
                        target,
                        context,
                        args.get("color", [0.38, 0.32, 0.25]),
                        args.get("stops", 0),
                    )
                return {"FINISHED"}
            if self.tool == "bottle_details":
                bottle.finish(
                    mesh_target(context, args), args, context, material_settings
                )
                return {"FINISHED"}
            if self.tool in scene_ops.EDITS:
                scene_ops.edit(self.tool, args, context)
                return {"FINISHED"}
            if self.tool in ("geometry_pattern", "surface_relief"):
                layout_tools.procedural(mesh_target(context, args), args, context)
                return {"FINISHED"}
            if self.tool == "move_object":
                layout_tools.move(mesh_target(context, args), args["location"], context)
                return {"FINISHED"}
            if self.tool == "mount_part":
                layout_tools.mount(
                    mesh_target(context, args),
                    mesh_target(context, {"target": args["host"]}),
                    args,
                    context,
                )
                return {"FINISHED"}
            if self.tool == "place_relative":
                layout_tools.place(
                    mesh_target(context, args),
                    mesh_target(context, {"target": args["reference"]}),
                    args,
                    context,
                    subject_bounds,
                )
                return {"FINISHED"}
            if self.tool == "modify_mesh":
                modeling.modify(mesh_target(context, args), args, context)
                return {"FINISHED"}
            if self.tool in ("set_material", "frame_camera"):
                target = mesh_target(context, args)
                if self.tool == "set_material":
                    replace_finish(target, args)
                else:
                    frame_camera(context, args, target)
                return {"FINISHED"}
            glass = self.tool == "create_vessel"
            kind = (
                args.get("style", "bottle")
                if glass
                else args.get("shape", self.tool.partition("_")[2])
            )
            name = args.get("name", "Kiln " + kind.replace("_", " ").title())
            if self.tool == "reference_mesh":
                from .reference_mesh import populate

                collection = bpy.data.meshes
                data = collection.new(name)
                mat = bpy.data.materials.new(name + " Reference")
                material_settings(mat, dict(roughness=0.55))
                populate(data, mat)
                data.materials.append(mat)
                obj = bpy.data.objects.new(name, data)
                obj.location = args.get("location", (0, 0, 0))
            elif self.tool == "create_curve":
                collection = bpy.data.curves
                data = collection.new(name, "CURVE")
                modeling.make_curve(data, args)
                if "color" in args:
                    mat = bpy.data.materials.new(name)
                    material_settings(mat, args)
                    data.materials.append(mat)
                obj = bpy.data.objects.new(name, data)
                obj.location = args.get("location", (0, 0, 0))
            elif self.tool == "add_label":
                target = mesh_target(context, args)
                prior = label_for(target, args)
                if prior:
                    if (
                        not prior.is_editable
                        or not prior.visible_get()
                        or prior.data.users != 1
                        or prior.data.shape_keys
                    ):
                        raise ValueError(
                            "Label must be visible, editable and single-user without shape keys"
                        )
                    args = {**json.loads(prior.data["kiln_label_settings"]), **args}
                    validate(self.tool, args, context)
                if args.get("slot") == "back":
                    args.setdefault("rotation_degrees", 180)
                    args.setdefault("arc_degrees", 100)
                if args.get("slot") == "neck" and not {
                    "radius",
                    "center_z",
                    "height",
                } <= set(args):
                    raise ValueError("Neck labels require radius, center_z and height")
                collection = bpy.data.meshes
                data = collection.new(target.name + " Label")
                mat = bpy.data.materials.new("Kiln Paper")
                ink = bpy.data.materials.new("Kiln Ink")
                material_settings(
                    mat,
                    {
                        "color": args.get("paper_color", (0.96, 0.93, 0.85)),
                        "roughness": 0.74,
                        "surface": "grain",
                        "strength": 0.15,
                        "texture_scale": 260,
                    },
                )
                material_settings(
                    ink, {"color": args.get("ink_color", (0.32, 0.01, 0.01))}
                )
                data.materials.append(mat)
                data.materials.append(ink)
                if (
                    args.get("border") == "double"
                    or args.get("emblem", "none") != "none"
                ):
                    accent = bpy.data.materials.new("Kiln Accent")
                    material_settings(
                        accent,
                        {
                            "color": args.get("accent_color", (0.95, 0.59, 0.12)),
                            "metallic": 0.72,
                            "roughness": 0.23,
                            "surface": "brushed",
                            "strength": 0.12,
                        },
                    )
                    data.materials.append(accent)
                label_geometry(data, args, target, context)
                data["kiln_label_settings"] = json.dumps(args)
                data["kiln_label_slot"] = args.get("slot", "body")
                if prior:
                    prior.data = data
                    return {"FINISHED"}
                obj = bpy.data.objects.new(data.name, data)
                obj.parent = target
            elif (
                self.tool in ("create_primitive", "create_lathe", "create_loft")
                or glass
            ):
                collection = bpy.data.meshes
                data = collection.new(name)
                if glass:
                    vessel_geometry(data, args)
                elif self.tool == "create_loft":
                    modeling.loft(data, args)
                elif self.tool == "create_lathe":
                    lathe_geometry(data, args)
                else:
                    mesh_geometry(data, args)
                obj = bpy.data.objects.new(name, data)
                obj.location = args.get("location", (0, 0, 0))
                if args.get("bevel"):
                    modifier = obj.modifiers.new("Kiln Bevel", "BEVEL")
                    modifier.width = args["bevel"]
                    modifier.segments = 8
                if glass or any(k in args for k in ("color", "roughness", "metallic")):
                    mat = bpy.data.materials.new(obj.name)
                    material_settings(mat, args, glass)
                    data.materials.append(mat)
            else:
                if self.tool == "add_area_light":
                    collection = bpy.data.lights
                    data = collection.new(name, "AREA")
                    data.energy = args.get("power", 800)
                    data.size = args.get("size", 4)
                    if "size_y" in args:
                        data.shape = "RECTANGLE"
                        data.size_y = args["size_y"]
                    data.color = args.get("color", (1, 1, 1))
                else:
                    collection = bpy.data.cameras
                    data = collection.new(name)
                    data.lens = args.get("lens_mm", 50)
                obj = bpy.data.objects.new(name, data)
                aim(obj, args, context)
            context.collection.objects.link(obj)
            context.view_layer.update()
            if not obj.visible_get():
                raise ValueError("Choose a visible collection first")
            if obj.type == "MESH" and self.tool != "add_label":
                obj.select_set(True)
                if not obj.select_get():
                    raise ValueError("Choose a selectable collection")
                for other in context.selected_objects:
                    if other != obj:
                        other.select_set(False)
                context.view_layer.objects.active = obj
            return {"FINISHED"}
        except Exception as exc:
            if obj is not None:
                bpy.data.objects.remove(obj, do_unlink=True)
            if data is not None:
                collection.remove(data)
            if mat is not None:
                bpy.data.materials.remove(mat)
            if ink is not None:
                bpy.data.materials.remove(ink)
            if accent is not None:
                bpy.data.materials.remove(accent)
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}


def build(tool, args, context):
    try:
        # Local models often use the creation tools' name field on frame_camera.
        if tool == "frame_camera" and "name" in args:
            args = dict(args)
            name = args.pop("name")
            if "camera" in args and args["camera"] != name:
                raise ValueError("Supply only one camera name")
            args["camera"] = name
        validate(tool, args, context)
        if tool in {"render_still", "export_model"}:
            return True, scene_ops.output(tool, args, context)
        if tool == "update_plan":
            if args["completed"] > len(args["steps"]):
                raise ValueError("Completed count exceeds plan length")
            return True, args
        if tool == "inspect_layout":
            return True, layout_tools.inspect(
                mesh_target(context, args),
                mesh_target(context, {"target": args["reference"]}),
                context,
            )
        if tool == "review_mesh":
            obj = mesh_target(context, args)
            report = modeling.review(obj, context)
            if obj.children:
                report["assembly"] = layout_tools.assembly(obj, context)
            return True, report
    except ValueError as exc:
        return False, str(exc)
    if tool in scene_ops.EDITS:
        return scene_ops.run_edit(tool, args, context)
    before = set(context.scene.objects)
    result = bpy.ops.kiln.build(
        "EXEC_DEFAULT", True, tool=tool, payload=json.dumps(args)
    )
    created = set(context.scene.objects) - before
    context.view_layer.update()
    if "FINISHED" in result and tool == "turntable":
        scene = context.scene
        return True, dict(
            object=args["target"],
            camera=scene.camera.name,
            rig=scene.camera.parent.name,
            start=scene.frame_start,
            end=scene.frame_end,
        )
    if "FINISHED" in result and tool == "keyframe_transform":
        return True, dict(
            object=args["target"],
            channel=args["channel"],
            frame=args["frame"],
            value=args["value"],
        )
    if "FINISHED" in result and tool == "product_studio":
        return True, dict(
            object=args["target"],
            stops=args.get("stops", 0),
            lights=sorted(
                o.name for o in studio_lights(mesh_target(context, args), context)
            ),
            backdrop=next(
                (
                    o.name
                    for o in context.scene.objects
                    if o.type == "MESH"
                    and o.get("kiln_studio_target")
                    == context.scene.objects[args["target"]]
                ),
                None,
            ),
        )
    if "FINISHED" in result and tool == "bottle_details":
        return True, bottle.receipt(mesh_target(context, args), args)
    if "FINISHED" in result and tool in interiors.TOOLS and "revise" in args:
        obj = context.view_layer.objects[args["revise"]]
    elif "FINISHED" in result and tool in (
        "set_material",
        "modify_mesh",
        "geometry_pattern",
        "surface_relief",
        "place_relative",
        "mount_part",
        "move_object",
    ):
        obj = mesh_target(context, args)
    elif "FINISHED" in result and tool == "add_label":
        obj = label_for(mesh_target(context, args), args)
        args = json.loads(obj.data["kiln_label_settings"])
    elif "FINISHED" in result and tool == "frame_camera":
        obj = context.scene.camera
    elif "FINISHED" in result and len(created) == 1:
        obj = created.pop()
    else:
        return False, "Unable to verify creation. Inspect the scene before continuing."
    info = {"object": obj.name, "type": obj.type, "location": list(obj.location)}
    if tool == "mount_part":
        info.update(
            parent=obj.parent.name,
            world_origin=list(obj.matrix_world.translation),
            side=args["side"],
            bounds_gap=args.get("gap", 0),
            note="Aligned bounds, actual surface contact not verified.",
        )
        try:
            info["assembly"] = layout_tools.assembly(obj.parent, context, obj)
        except (RuntimeError, ValueError, ReferenceError) as exc:
            info["assembly_warning"] = str(exc)
        return True, info
    if tool in ("move_object", "place_relative"):
        info.update(
            location=list(obj.matrix_world.translation),
            parent=obj.parent.name if obj.parent else None,
        )
    if tool in ("geometry_pattern", "surface_relief", "place_relative", "move_object"):
        evaluated = obj.evaluated_get(context.evaluated_depsgraph_get())
        info.update(
            vertices=len(evaluated.data.vertices),
            dimensions=list(evaluated.dimensions),
            modifiers=[m.name for m in obj.modifiers],
        )
        return True, info
    if tool == "modify_mesh":
        info.update(action=args["action"], **modeling.review(obj, context))
        return True, info
    if obj.type == "CURVE":
        info.update(radius=obj.data.bevel_depth, dimensions=list(obj.dimensions))
    elif obj.type == "MESH":
        info.update(
            dimensions=list(obj.dimensions),
            vertices=len(obj.data.vertices),
            selected=obj.select_get(),
            bevel=getattr(obj.modifiers[0], "width", 0) if obj.modifiers else 0,
        )
        if tool in interiors.TOOLS:
            info.update(
                updated="revise" in args,
                materials=[m.name for m in obj.data.materials],
                **interiors.describe(obj),
            )
            if (
                tool not in ("create_organic", "create_sweep")
                and abs(info["base_z"]) > 1e-5
            ):
                info["placement_note"] = (
                    "Base is offset from z=0. Check support or ground placement."
                )

        if tool == "set_material":
            info["surface"] = args.get("surface", "smooth")
        if tool == "add_label":
            info.update(
                text=args["text"],
                parent=obj.parent.name,
                slot=obj.data["kiln_label_slot"],
                updated=not bool(created),
                subtitle=args.get("subtitle"),
                emblem=args.get("emblem", "none"),
            )
        mat = obj.active_material
        if mat:
            if tool in ("create_vessel", "set_material"):
                shader = next(
                    n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"
                )
                info.update(
                    material=mat.name,
                    transmission=shader.inputs["Transmission Weight"].default_value,
                    ior=shader.inputs["IOR"].default_value,
                )
            info.update(
                color=list(mat.diffuse_color[:3]),
                metallic=mat.metallic,
                roughness=mat.roughness,
            )
    elif obj.type == "LIGHT":
        info.update(
            power=obj.data.energy,
            size=obj.data.size,
            size_y=obj.data.size_y if obj.data.shape == "RECTANGLE" else obj.data.size,
            color=list(obj.data.color),
        )
    else:
        camera = context.scene.camera
        info.update(
            lens_mm=obj.data.lens,
            active=camera == obj,
            render_camera=camera.name if camera else None,
        )
        points = (
            framing_bounds(context, args, mesh_target(context, args))
            if tool == "frame_camera"
            else selected_bounds(context)
        )
        if tool == "frame_camera":
            try:
                checks = layout_tools.part_checks(
                    context, obj, mesh_target(context, args), args.get("include", [])
                )
                if checks:
                    info["sampled_parts"] = checks
            except (ValueError, RuntimeError, ReferenceError) as exc:
                info["visibility_warning"] = str(exc)
        if points:
            projected = (world_to_camera_view(context.scene, obj, p) for p in points)
            info["selection_bounds_in_frame"] = all(
                0 <= x <= 1
                and 0 <= y <= 1
                and obj.data.clip_start <= z <= obj.data.clip_end
                for x, y, z in projected
            )
    return True, info
