"""Undoable scene construction with a fixed set of Blender operations."""

import json
import math

from . import modeling

import bmesh
import bpy
from mathutils import Vector, Matrix
from bpy_extras.object_utils import world_to_camera_view


def number(low, high):
    return {"type": "number", "minimum": low, "maximum": high}


def triple(low, high, description):
    return {
        "type": "array",
        "items": number(low, high),
        "minItems": 3,
        "maxItems": 3,
        "description": description,
    }


def schema(name, description, properties, required=(), placement=True):
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": {
                    **(
                        {
                            "name": {
                                "type": "string",
                                "description": "Optional new object name",
                            },
                            "location": triple(-100000, 100000, "World XYZ"),
                        }
                        if placement
                        else {}
                    ),
                    **properties,
                },
                "required": list(required),
                "additionalProperties": False,
            },
        },
    }


RGB = triple(0, 1, "Linear RGB")
AIM = triple(
    -100000, 100000, "World XYZ to face. Defaults to selection center or origin."
)
TARGET = {"type": "string", "description": "Exact mesh object name"}
FINISHES = {
    "glass": ((1, 1, 1), 0, 0.055),
    "gold": ((1, 0.71, 0.29), 1, 0.22),
    "steel": ((0.56, 0.59, 0.62), 1, 0.28),
    "paper": ((0.96, 0.93, 0.85), 0, 0.75),
    "ceramic": ((0.92, 0.91, 0.88), 0, 0.18),
    "plastic": ((0.6, 0.6, 0.6), 0, 0.32),
    "matte": ((0.5, 0.5, 0.5), 0, 0.85),
}
SCHEMAS = [
    schema(
        "update_plan",
        "For multi-stage builds, publish the full ordered checklist. completed counts verified steps from the start. Repeat with updated count at milestones.",
        {
            "steps": {
                "type": "array",
                "items": {"type": "string", "maxLength": 90},
                "minItems": 1,
                "maxItems": 10,
            },
            "completed": {"type": "integer", "minimum": 0, "maximum": 10},
        },
        ["steps", "completed"],
        placement=False,
    ),
    schema(
        "review_mesh",
        "Inspect evaluated topology, materials, dimensions and camera fit. Open edges can be intentional.",
        {"target": TARGET},
        ["target"],
        placement=False,
    ),
    schema(
        "modify_mesh",
        "Edit a named mesh. Extrude base face along normal by distance (default highest face). Array uses local offset. Boolean sets cutter to wire display and hides it in renders. Other actions add modifiers.",
        {
            "target": TARGET,
            "action": {
                "type": "string",
                "enum": ["extrude", "array", "bevel", "subdivide", "boolean"],
            },
            "face": {"type": "integer", "minimum": 0, "maximum": 10000000},
            "distance": number(-10000, 10000),
            "width": number(0.000001, 1000),
            "offset": triple(-10000, 10000, "Array step XYZ"),
            "count": {"type": "integer", "minimum": 2, "maximum": 64},
            "levels": {"type": "integer", "minimum": 1, "maximum": 3},
            "cutter": TARGET,
            "operation": {
                "type": "string",
                "enum": ["UNION", "DIFFERENCE", "INTERSECT"],
            },
        },
        ["target", "action"],
        placement=False,
    ),
    schema(
        "create_curve",
        "Editable tube along local XYZ points for handles, cables and trim.",
        {
            "points": {
                "type": "array",
                "items": triple(-10000, 10000, "XYZ"),
                "minItems": 2,
                "maxItems": 64,
            },
            "style": {"type": "string", "enum": ["POLY", "BEZIER"]},
            "color": RGB,
            "radius": number(0.00001, 1000),
        },
        ["points", "radius"],
    ),
    schema(
        "create_lathe",
        "Revolve a bottom-to-top [radius,z] profile around Z, cap both ends. Optional flutes for ribbed caps, knobs or columns.",
        {
            "profile": {
                "type": "array",
                "minItems": 2,
                "maxItems": 64,
                "items": {
                    "type": "array",
                    "minItems": 2,
                    "maxItems": 2,
                    "items": number(-10000, 10000),
                },
            },
            "flutes": {"type": "integer", "minimum": 0, "maximum": 64},
            "color": RGB,
            "metallic": number(0, 1),
            "roughness": number(0, 1),
        },
        ["profile"],
    ),
    schema(
        "set_material",
        "Replace the active material slot of one named mesh with a new Principled finish. Other slots and shared materials stay intact.",
        {
            "target": TARGET,
            "preset": {"type": "string", "enum": list(FINISHES)},
            "color": RGB,
            "metallic": number(0, 1),
            "roughness": number(0, 1),
            "transmission": number(0, 1),
            "ior": number(1, 3),
            "coat": number(0, 1),
            "surface": {
                "type": "string",
                "enum": [
                    "smooth",
                    "grain",
                    "brushed",
                    "scratches",
                    "fingerprints",
                    "smudges",
                ],
            },
            "strength": number(0, 1),
            "texture_scale": number(0.1, 500),
        },
        ["target", "preset"],
        placement=False,
    ),
    schema(
        "add_label",
        "Create or revise a curved label on a cylindrical mesh. Same slot replaces its artwork in place, retaining unspecified settings. Local -Y front, local dimensions. Use center_z to move it.",
        {
            "target": TARGET,
            "slot": {
                "type": "string",
                "enum": ["body", "neck", "back"],
                "description": "Default body. Set radius and center_z explicitly for neck.",
            },
            "text": {"type": "string", "maxLength": 120},
            "height": number(0.0001, 1000),
            "radius": number(0.0001, 1000),
            "center_z": number(-10000, 10000),
            "arc_degrees": number(20, 360),
            "rotation_degrees": number(-360, 360),
            "paper_color": RGB,
            "ink_color": RGB,
            "subtitle": {"type": "string", "maxLength": 64},
            "tracking": number(0.85, 1.6),
            "emblem": {"type": "string", "enum": ["none", "star", "diamond", "seal"]},
            "border": {"type": "string", "enum": ["none", "double"]},
            "accent_color": RGB,
        },
        ["target", "text"],
        placement=False,
    ),
    schema(
        "frame_camera",
        "Frame a named mesh and its children. Reuse the render camera (or named camera), creating only if absent. Sets active. Direction points from subject toward camera.",
        {
            "target": TARGET,
            "camera": {"type": "string"},
            "lens_mm": number(10, 300),
            "direction": triple(-10000, 10000, "Default [0,-1,0.12]"),
            "margin": number(1, 3),
        },
        ["target"],
        placement=False,
    ),
    schema(
        "create_vessel",
        "Create and select a smooth hollow glass vessel with open mouth, rounded lip, thick base and transmissive material. Location is base center. Defaults to a 0.23 high, 0.066 diameter longneck bottle in Blender units. No label, cap or liquid.",
        {
            "style": {"type": "string", "enum": ["bottle", "jar", "vase"]},
            "height": number(0.001, 1000),
            "diameter": number(0.001, 1000),
            "color": RGB,
            "roughness": number(0, 1),
        },
    ),
    schema(
        "create_primitive",
        "Create and select one mesh at location (default origin). Optional new Principled material. Returns its actual name.",
        {
            "shape": {
                "type": "string",
                "enum": ["cube", "sphere", "cylinder", "cone", "plane"],
            },
            "dimensions": triple(
                0, 10000, "Positive XYZ sizes, default [2,2,2]. Plane ignores Z."
            ),
            "bevel": number(0, 1000),
            "color": RGB,
            "roughness": number(0, 1),
            "metallic": number(0, 1),
        },
        ["shape"],
    ),
    schema(
        "add_area_light",
        "Add a square area light aimed at a point. Defaults to a key light above the selection. Keeps selection.",
        {
            "aim_at": AIM,
            "color": RGB,
            "power": number(0, 1000000),
            "size": number(0.001, 10000),
        },
    ),
    schema(
        "add_camera",
        "Add an aimed camera. Omit location and aim_at to frame selected meshes automatically. Always preserves the selection and render camera.",
        {"aim_at": AIM, "lens_mm": number(1, 1000)},
    ),
]
TOOLS = {s["function"]["name"]: s["function"]["parameters"] for s in SCHEMAS}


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
            raise ValueError(f"{key} has an invalid item count")
        for item in value:
            validate_value(key, item, spec["items"])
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
    neck, shoulder, throat = {
        "bottle": (0.37, 0.54, 0.81),
        "jar": (0.86, 0.8, 0.91),
        "vase": (0.53, 0.35, 0.86),
    }[style]
    # Coordinates are fractions of body radius and overall height.
    profile = [
        (0.22, 0.024),
        (0.55, 0.016),
        (0.79, 0.002),
        (0.85, 0),
        (0.89, 0),
        (0.935, 0.003),
        (0.97, 0.01),
        (0.992, 0.022),
        (1, 0.038),
        (1, 0.055),
        (0.996, 0.07),
        (0.996, shoulder),
    ]
    for i in range(1, 25):
        t = i / 24
        blend = t * t * (3 - 2 * t)
        profile.append(
            (0.996 + (neck - 0.996) * blend, shoulder + (throat - shoulder) * t)
        )
    inner = [(r - 0.065, z) for r, z in reversed(profile[10:])]
    profile.extend(
        [
            (neck, 0.926),
            (neck + 0.012, 0.932),
            (neck + 0.037, 0.938),
            (neck + 0.04, 0.944),
            (neck + 0.011, 0.953),
            (neck + 0.01, 0.965),
            (neck + 0.07, 0.975),
            (neck + 0.079, 0.982),
            (neck + 0.079, 0.99),
            (neck + 0.061, 0.997),
            (neck + 0.036, 1),
            (neck - 0.031, 1),
            (neck - 0.056, 0.997),
            (neck - 0.065, 0.991),
            (neck - 0.065, 0.926),
        ]
    )
    # Trace the inside in reverse, down to a raised interior floor.
    profile.extend(inner)
    profile.extend(
        [
            (0.925, 0.055),
            (0.908, 0.043),
            (0.872, 0.035),
            (0.79, 0.032),
            (0.55, 0.044),
            (0.22, 0.052),
        ]
    )
    segments = 96
    circle = [
        (math.cos(math.tau * i / segments), math.sin(math.tau * i / segments))
        for i in range(segments)
    ]
    verts = [(0, 0, height * 0.025)]
    faces = []
    for r, z in profile:
        ring = len(verts)
        verts.extend((x * r * radius, y * r * radius, z * height) for x, y in circle)
        for i in range(segments):
            a, b = ring + i, ring + (i + 1) % segments
            faces.append((0, b, a) if ring == 1 else (a - segments, b - segments, b, a))
    center = len(verts)
    verts.append((0, 0, height * 0.053))
    for i in range(segments):
        faces.append((ring + i, ring + (i + 1) % segments, center))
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


def frame_camera(context, args, target):
    camera = context.scene.camera
    if "camera" in args:
        camera = context.view_layer.objects.get(args["camera"])
        if not camera or camera.type != "CAMERA":
            raise ValueError("Unknown camera")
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
        aim(temp, args, context, subject_bounds(context, target))
        if camera:
            camera.matrix_world = Matrix.LocRotScale(
                temp.location, temp.rotation_euler, None
            )
            camera.data.lens = data.lens
            camera.data.clip_start = data.clip_start
            camera.data.clip_end = data.clip_end
        else:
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
        # Fit a sphere enclosing all selected bounds to the narrower camera angle.
        radius = max(((p - target).length for p in points), default=1.0)
        frame = obj.data.view_frame(scene=context.scene)
        angle = math.atan(min(abs(frame[0].x), abs(frame[0].y)) / abs(frame[0].z))
        distance = args.get("margin", 1.15) * max(radius, 0.01) / math.sin(angle)
        obj.location = (
            target
            + Vector(
                args.get("direction", (0, -1, 0.12) if "target" in args else (4, -6, 3))
            ).normalized()
            * distance
        )
        obj.data.clip_start = min(0.1, distance / 100)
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
        data = obj = mat = ink = accent = None
        try:
            args = json.loads(self.payload)
            validate(self.tool, args, context)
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
            if self.tool == "create_curve":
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
            elif self.tool in ("create_primitive", "create_lathe") or glass:
                collection = bpy.data.meshes
                data = collection.new(name)
                if glass:
                    vessel_geometry(data, args)
                elif self.tool == "create_lathe":
                    lathe_geometry(data, args)
                else:
                    mesh_geometry(data, args)
                obj = bpy.data.objects.new(name, data)
                obj.location = args.get("location", (0, 0, 0))
                if args.get("bevel"):
                    modifier = obj.modifiers.new("Kiln Bevel", "BEVEL")
                    modifier.width = args["bevel"]
                    modifier.segments = 3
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
        validate(tool, args, context)
        if tool == "update_plan":
            if args["completed"] > len(args["steps"]):
                raise ValueError("Completed count exceeds plan length")
            return True, args
        if tool == "review_mesh":
            return True, modeling.review(mesh_target(context, args), context)
    except ValueError as exc:
        return False, str(exc)
    before = set(context.scene.objects)
    result = bpy.ops.kiln.build(
        "EXEC_DEFAULT", True, tool=tool, payload=json.dumps(args)
    )
    created = set(context.scene.objects) - before
    context.view_layer.update()
    if "FINISHED" in result and tool in ("set_material", "modify_mesh"):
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
            power=obj.data.energy, size=obj.data.size, color=list(obj.data.color)
        )
    else:
        camera = context.scene.camera
        info.update(
            lens_mm=obj.data.lens,
            active=camera == obj,
            render_camera=camera.name if camera else None,
        )
        points = (
            subject_bounds(context, mesh_target(context, args))
            if tool == "frame_camera"
            else selected_bounds(context)
        )
        if points:
            projected = (world_to_camera_view(context.scene, obj, p) for p in points)
            info["selection_bounds_in_frame"] = all(
                0 <= x <= 1
                and 0 <= y <= 1
                and obj.data.clip_start <= z <= obj.data.clip_end
                for x, y, z in projected
            )
    return True, info
