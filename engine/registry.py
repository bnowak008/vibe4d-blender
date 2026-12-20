"""Agent tool definitions and routing policy. No Blender imports."""

from dataclasses import dataclass
import json
import re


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
BASE = triple(
    -100000, 100000, "Bottom center XYZ. Use z=0 on floor, never half the height."
)
TARGET = {"type": "string", "description": "Exact mesh object name"}
FINISHES = {
    "chrome": ((0.65, 0.66, 0.68), 1, 0.11),
    "brushed_metal": ((0.64, 0.66, 0.68), 1, 0.34),
    "aluminum": ((0.81, 0.83, 0.85), 1, 0.29),
    "copper": ((0.96, 0.49, 0.29), 1, 0.25),
    "brass": ((0.88, 0.54, 0.21), 1, 0.25),
    "anodized": ((0.155, 0.205, 0.26), 0.87, 0.32),
    "enamel": ((0.16, 0.36, 0.31), 0, 0.24),
    "rubber": ((0.035, 0.038, 0.043), 0, 0.72),
    "leather": ((0.21, 0.068, 0.026), 0, 0.52),
    "patina": ((0.54, 0.245, 0.094), 1, 0.36),
    "oak": ((0.56, 0.30, 0.113), 0, 0.4),
    "walnut": ((0.245, 0.087, 0.033), 0, 0.35),
    "marble": ((0.85, 0.82, 0.73), 0, 0.23),
    "linen": ((0.72, 0.63, 0.48), 0, 0.86),
    "plaster": ((0.72, 0.65, 0.55), 0, 0.87),
    "glass": ((1, 1, 1), 0, 0.055),
    "gold": ((1, 0.71, 0.29), 1, 0.22),
    "steel": ((0.56, 0.59, 0.62), 1, 0.28),
    "paper": ((0.96, 0.93, 0.85), 0, 0.75),
    "ceramic": ((0.92, 0.91, 0.88), 0, 0.18),
    "plastic": ((0.6, 0.6, 0.6), 0, 0.32),
    "matte": ((0.5, 0.5, 0.5), 0, 0.85),
}
FORM = {
    "roughness": number(0, 1),
    "metallic": number(0, 1),
    "revise": TARGET,
    "preset": {"type": "string", "enum": list(FINISHES)},
    "color": RGB,
    "rotation_degrees": number(-360, 360),
}


def sections(count):
    return {
        "type": "array",
        "minItems": 2,
        "maxItems": count,
        "items": {
            "type": "array",
            "minItems": 4,
            "maxItems": 4,
            "items": number(-1000, 1000),
        },
    }


SCHEMAS = [
    schema(
        "mount_part",
        "Align a mesh to another mesh's world bounds and parent it. Centers across face. Offset pair in world units: front/back XZ, top/bottom XY, left/right YZ. Keeps orientation. Use on flat faces.",
        {
            "target": TARGET,
            "host": TARGET,
            "side": {
                "type": "string",
                "enum": ["front", "back", "top", "bottom", "left", "right"],
            },
            "offset": {
                "type": "array",
                "minItems": 2,
                "maxItems": 2,
                "items": number(-10000, 10000),
            },
            "gap": number(0, 1000),
        },
        ["target", "host", "side"],
        False,
    ),
    schema(
        "reference_mesh",
        "Use only on explicit image conversion requests. Relief makes a colored raised plaque, not a full object. TripoSR requires its separate local bridge. Size is longest dimension. Bottom center at location.",
        {
            "mode": {"type": "string", "enum": ["relief", "triposr"]},
            "location": BASE,
            "size": number(0.001, 100),
            "relief": number(0.001, 0.4),
        },
        ["mode"],
    ),
    schema(
        "create_grille",
        "Solid panel with beveled through holes. Front -Y. Base center at location. Width X, height Z. Revise by exact name.",
        {
            **FORM,
            "location": BASE,
            "pattern": {"type": "string", "enum": ["round", "slot"]},
            "width": number(0.005, 20),
            "height": number(0.005, 20),
            "thickness": number(0.0001, 2),
            "openness": number(0.15, 0.9),
            "rows": {"type": "integer", "minimum": 1, "maximum": 20},
            "columns": {"type": "integer", "minimum": 1, "maximum": 20},
        },
    ),
    schema(
        "create_sweep",
        "Capped tapered tube, tusk, handle or tendril. Supply local path of [x,y,z,positive radius] sections. Aspect flattens cross section. For handles start and end at local z=0 with vertical ends, then mount_part on top. Avoid sharp bends. Revise by name.",
        {
            **FORM,
            "path": sections(48),
            "aspect": number(0.05, 4),
            "sides": {"type": "integer", "minimum": 6, "maximum": 64},
            "steps": {"type": "integer", "minimum": 1, "maximum": 16},
        },
    ),
    schema(
        "create_organic",
        "Blend overlapping metaballs into a smooth editable organic mesh. Supply local blobs [x,y,z,positive field radius]. Field radius exceeds visible radius. Keep centers close for fusion. Revise by name.",
        {
            **FORM,
            "blobs": sections(24),
            "threshold": number(0.35, 1.2),
            "resolution": {"type": "integer", "minimum": 10, "maximum": 32},
        },
    ),
    schema(
        "move_object",
        "Set the world location of a visible mesh by name. Keeps object parenting, children follow.",
        {
            "target": TARGET,
            "location": triple(-100000, 100000, "World XYZ of the object origin"),
        },
        ["target", "location"],
        False,
    ),
    schema(
        "create_grass",
        "One planted patch with many bent blades and shallow sod. Base at location, sod top at 0.13 times blade height. Revise by name. Blades are open ribbons.",
        {
            "location": BASE,
            "revise": TARGET,
            "width": number(0.05, 40),
            "depth": number(0.05, 40),
            "height": number(0.005, 1),
            "shape": {"type": "string", "enum": ["oval", "rectangle"]},
            "blades": {"type": "integer", "minimum": 50, "maximum": 30000},
            "seed": {"type": "integer", "minimum": 0, "maximum": 99999},
            "color": RGB,
        },
    ),
    schema(
        "create_rock",
        "Irregular stone, flat base at location. Vary seed per rock. Revise by name.",
        {
            "location": BASE,
            "revise": TARGET,
            "dimensions": triple(0.001, 100, "XYZ size"),
            "seed": {"type": "integer", "minimum": 0, "maximum": 99999},
            "color": RGB,
        },
    ),
    schema(
        "create_furniture",
        "Wood table, bench or chair. Base center at location, front -Y. Width X, depth Y, height to tabletop or seat. Optional linen cushion RGB for seating. Revise by exact name, retaining omitted settings.",
        {
            "location": BASE,
            "revise": TARGET,
            "kind": {"type": "string", "enum": ["table", "bench", "chair"]},
            "width": number(0.25, 4),
            "depth": number(0.22, 2),
            "height": number(0.2, 1.3),
            "wood": {"type": "string", "enum": ["oak", "walnut"]},
            "cushion": RGB,
            "rotation_degrees": number(-360, 360),
        },
    ),
    schema(
        "create_wall",
        "Solid plaster wall centered on bottom edge, along X. Optional rectangular or round-headed through opening. Sill 0 for door. Opening height includes arch. Offset from center. Revise by exact name.",
        {
            "location": BASE,
            "revise": TARGET,
            "width": number(0.4, 30),
            "height": number(0.4, 12),
            "thickness": number(0.03, 1),
            "opening": {"type": "string", "enum": ["none", "rectangle", "arch"]},
            "opening_width": number(0.15, 15),
            "opening_height": number(0.15, 10),
            "sill": number(0, 8),
            "offset": number(-15, 15),
            "color": RGB,
            "rotation_degrees": number(-360, 360),
        },
    ),
    schema(
        "create_plant",
        "Potted leafy plant with curved stems and folded blades. Base center at location. Height includes pot. Revise by exact name.",
        {
            "location": BASE,
            "revise": TARGET,
            "height": number(0.08, 4),
            "style": {"type": "string", "enum": ["broad", "grass"]},
            "leaves": {"type": "integer", "minimum": 4, "maximum": 60},
            "seed": {"type": "integer", "minimum": 0, "maximum": 99999},
            "pot_color": RGB,
            "leaf_color": RGB,
        },
    ),
    schema(
        "update_plan",
        "For multi-stage builds, publish the full ordered checklist. completed counts verified steps from the start. Repeat with updated count at milestones.",
        {
            "steps": {
                "type": "array",
                "items": {"type": "string", "maxLength": 90},
                "minItems": 1,
                "maxItems": 20,
            },
            "completed": {"type": "integer", "minimum": 0, "maximum": 20},
        },
        ["steps", "completed"],
        placement=False,
    ),
    schema(
        "geometry_pattern",
        "Editable Geometry Nodes copies around local origin. Replaces prior Kiln Pattern. Linear needs offset, radial needs radius and count >=3. Count includes original.",
        {
            "target": TARGET,
            "pattern": {"type": "string", "enum": ["linear", "radial"]},
            "count": {"type": "integer", "minimum": 2, "maximum": 128},
            "offset": triple(-1000, 1000, "Local XYZ spacing"),
            "radius": number(0.0001, 1000),
        },
        ["target", "pattern", "count"],
        False,
    ),
    schema(
        "surface_relief",
        "Editable Geometry Nodes noise displacement along normals. Replaces prior Kiln Relief. Local units. Use small strength and enough subdivisions for feature size.",
        {
            "target": TARGET,
            "strength": number(0.000001, 10),
            "feature_size": number(0.00001, 1000),
            "levels": {"type": "integer", "minimum": 0, "maximum": 5},
        },
        ["target", "strength", "feature_size"],
        False,
    ),
    schema(
        "place_relative",
        "Move target with children relative to reference using world bounds. Ancestor references use only their own mesh. Center other axes, align bases for horizontal placement. Front is -Y. Gap defaults to zero.",
        {
            "target": TARGET,
            "reference": TARGET,
            "relation": {
                "type": "string",
                "enum": ["left", "right", "front", "behind", "above", "below"],
            },
            "gap": number(0, 10000),
        },
        ["target", "reference", "relation"],
        False,
    ),
    schema(
        "inspect_layout",
        "Check evaluated world bounds gaps and triangle surface intersections for two meshes (no children). Does not prove contact or containment.",
        {"target": TARGET, "reference": TARGET},
        ["target", "reference"],
        False,
    ),
    schema(
        "review_mesh",
        "Inspect evaluated topology, materials, dimensions, camera fit and sampled intersections among direct mesh children and host. Open edges can be intentional.",
        {"target": TARGET},
        ["target"],
        placement=False,
    ),
    schema(
        "modify_mesh",
        "Edit a named mesh. Extrude base face along normal by distance (default highest face). Inset uses width and optional signed distance. Solidify uses width. Mirror uses local axis through origin. Array uses local offset. Bevel uses width and segments. Boolean takes only cutter and operation for its settings, hides cutter in renders and displays it as wire. Other actions add modifiers.",
        {
            "target": TARGET,
            "action": {
                "type": "string",
                "enum": [
                    "extrude",
                    "inset",
                    "solidify",
                    "mirror",
                    "array",
                    "bevel",
                    "subdivide",
                    "boolean",
                ],
            },
            "axis": {"type": "string", "enum": ["X", "Y", "Z"]},
            "face": {"type": "integer", "minimum": 0, "maximum": 10000000},
            "distance": number(-10000, 10000),
            "width": number(0.000001, 1000),
            "segments": {"type": "integer", "minimum": 1, "maximum": 12},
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
        "create_loft",
        "Closed twisted or ribbed solid. Sections [X radius,Y radius,Z] bottom to top. Twist in degrees, depth is fractional rib amplitude.",
        {
            "sections": {
                "type": "array",
                "minItems": 2,
                "maxItems": 32,
                "items": triple(-1000, 1000, "Positive X,Y radii and increasing Z"),
            },
            "twist": number(-360, 360),
            "ribs": {"type": "integer", "minimum": 0, "maximum": 32},
            "depth": number(0, 0.24),
            "color": RGB,
            "roughness": number(0, 1),
            "metallic": number(0, 1),
        },
        ["sections"],
    ),
    schema(
        "create_lathe",
        "Revolve [radius,z] pairs with increasing z and positive radii around Z. Ends automatically capped. Optional flutes for ribbed caps, knobs or columns.",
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
        "Frame a named mesh and its children. Omit camera to reuse the active shot. If no active camera exists, a new one can take the requested name. Sets active. Direction points from subject toward camera.",
        {
            "target": TARGET,
            "camera": {"type": "string"},
            "include": {
                "type": "array",
                "minItems": 1,
                "maxItems": 16,
                "items": TARGET,
                "description": "Additional meshes to frame together, excluding background and floor.",
            },
            "lens_mm": number(10, 300),
            "composition": {
                "type": "string",
                "enum": ["auto", "front"],
                "description": "Auto seeks less overlap among included subjects. Explicit direction wins.",
            },
            "direction": triple(-10000, 10000, "Default [0,-1,0.12]"),
            "margin": number(1, 3),
        },
        ["target"],
        placement=False,
    ),
    schema(
        "product_studio",
        "Stage a finished product on a seamless floor with four scale-matched softboxes. Front faces -Y. For an existing Kiln studio pass stops only with target to retune its lights. Absolute stops from baseline, -1 halves power, 0 resets.",
        {"target": TARGET, "color": RGB, "stops": number(-4, 4)},
        ["target"],
        placement=False,
    ),
    schema(
        "bottle_details",
        "Add or revise a drink and/or one leaning gold crown on an upright create_vessel bottle. fill_fraction is by volume (0.5 half empty), beer by default. Cap touches base plane and wall. Reuses Kiln parts only. Returns local level_z and contact bounds in Blender units.",
        {
            "target": TARGET,
            "droplets": {
                "type": "integer",
                "minimum": 1,
                "maximum": 600,
                "description": "Condensation beads on exposed glass. Add after labels.",
            },
            "seed": {
                "type": "integer",
                "minimum": 0,
                "maximum": 100000,
                "description": "Only used with droplets. Omit for cap and liquid.",
            },
            "fill_fraction": number(0.05, 0.98),
            "drink": {"type": "string", "enum": ["beer", "water", "wine"]},
            "cap": {"type": "string", "enum": ["left", "right"]},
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
        "Add an aimed area light. Set size (width) and size_y (height) for a rectangular softbox. Use narrow vertical strips beside glass for reflections.",
        {
            "aim_at": AIM,
            "color": RGB,
            "power": number(0, 1000000),
            "size": number(0.001, 10000),
            "size_y": number(0.001, 10000),
        },
    ),
    schema(
        "add_camera",
        "Add an aimed camera. Omit location and aim_at to frame selected meshes automatically. Always preserves the selection and render camera.",
        {"aim_at": AIM, "lens_mm": number(1, 1000)},
    ),
]
TEXT = {"type": "string", "maxLength": 120}
NAMES = {"type": "array", "items": TEXT, "minItems": 1, "maxItems": 64}
PATH = {
    "type": "string",
    "maxLength": 1024,
    "description": "New file, absolute or relative to saved blend folder",
}
SCHEMAS.extend(
    [
        schema(
            "keyframe_transform",
            "Key a local XYZ transform on one object. Euler rotation values in degrees. Only the named channel changes.",
            {
                "target": TEXT,
                "frame": {"type": "integer", "minimum": 1, "maximum": 100000},
                "channel": {
                    "type": "string",
                    "enum": ["location", "rotation_euler", "scale"],
                },
                "value": triple(-100000, 100000, "XYZ values"),
                "interpolation": {
                    "type": "string",
                    "enum": ["LINEAR", "BEZIER", "CONSTANT"],
                },
            },
            ["target", "channel", "frame", "value"],
            False,
        ),
        schema(
            "turntable",
            "Create a new active orbit camera for a mesh and children. Linear seamless 360 degree loop, sets timeline and moves to start. Use once.",
            {
                "target": TARGET,
                "frames": {"type": "integer", "minimum": 8, "maximum": 3600},
                "start": {"type": "integer", "minimum": 1, "maximum": 100000},
                "lens_mm": number(15, 200),
                "elevation": number(-0.6, 2),
            },
            ["target"],
            False,
        ),
        schema(
            "manage_object",
            "Edit one exact object. Duplicate optionally at world location. Parent keeps world transform. Collection moves to named collection. Ground uses evaluated bounds.",
            {
                "target": TEXT,
                "action": {
                    "type": "string",
                    "enum": [
                        "rename",
                        "duplicate",
                        "parent",
                        "unparent",
                        "collection",
                        "ground",
                        "smooth",
                        "flat",
                        "apply_modifier",
                        "center_origin",
                    ],
                },
                "name": TEXT,
                "location": triple(-100000, 100000, "Duplicate world position"),
                "parent": TEXT,
                "collection": TEXT,
                "modifier": TEXT,
            },
            ["target", "action"],
            False,
        ),
        schema(
            "delete_objects",
            "Remove named objects after review. Never use for routine cleanup without user direction.",
            {"objects": NAMES},
            ["objects"],
            False,
        ),
        schema(
            "join_objects",
            "Join named meshes into the first after review. Other objects are consumed.",
            {"objects": NAMES},
            ["objects"],
            False,
        ),
        schema(
            "world_preset",
            "Assign a new world background to this scene.",
            {
                "preset": {"type": "string", "enum": ["studio", "sky", "dark"]},
                "strength": number(0, 20),
                "color": RGB,
            },
            ["preset"],
            False,
        ),
        schema(
            "render_settings",
            "Configure resolution and engine without starting a render. samples applies to Cycles.",
            {
                "engine": {
                    "type": "string",
                    "enum": ["CYCLES", "BLENDER_EEVEE", "BLENDER_WORKBENCH"],
                },
                "width": {"type": "integer", "minimum": 16, "maximum": 4096},
                "height": {"type": "integer", "minimum": 16, "maximum": 4096},
                "samples": {"type": "integer", "minimum": 1, "maximum": 512},
            },
            [],
            False,
        ),
        schema(
            "render_still",
            "Render the current camera after approval. Optional new PNG. Omit path for Render Result only. Blender stays interactive. Agent waits for completion.",
            {"path": PATH},
            [],
            False,
        ),
        schema(
            "export_model",
            "Export named meshes/curves including visible mesh and curve children. New .glb, .gltf or geometry-only .obj file. Requires review.",
            {"path": PATH, "objects": NAMES},
            ["path", "objects"],
            False,
        ),
    ]
)
TOOLS = {item["function"]["name"]: item["function"]["parameters"] for item in SCHEMAS}

QUERY_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "edit_selected",
            "description": "Prefer this undoable tool for one selected object. Set absolute local location, scale or a new RGB material on the active mesh slot. Returns verified values.",
            "parameters": {
                "type": "object",
                "properties": {
                    "target": {
                        "type": "string",
                        "description": "Exact selected object name",
                    },
                    "action": {
                        "type": "string",
                        "enum": ["location", "scale", "color"],
                    },
                    "value": {
                        "type": "array",
                        "items": {"type": "number"},
                        "minItems": 3,
                        "maxItems": 3,
                        "description": "XYZ or linear RGB (0 to 1)",
                    },
                },
                "required": ["target", "action", "value"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "scene_context",
            "description": "Get comprehensive scene overview including object counts by type, materials, collections, camera settings, render configuration, and world environment.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "viewport",
            "description": "Inspect the largest 3D viewport. Call alone. Image follows in a user message.",
            "parameters": {
                "type": "object",
                "properties": {
                    "view": {
                        "type": "string",
                        "enum": ["current", "camera"],
                        "description": "Use camera after framing a product.",
                    },
                    "shading_mode": {
                        "type": "string",
                        "description": "Shading mode: WIREFRAME, SOLID, MATERIAL, or RENDERED",
                        "enum": ["WIREFRAME", "SOLID", "MATERIAL", "RENDERED"],
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "see_render",
            "description": "Render the current scene and return rendered image data.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_objects",
            "description": "List scene objects with optional filters for type, selection, visibility, or collection.",
            "parameters": {
                "type": "object",
                "properties": {
                    "type_filter": {
                        "type": "string",
                        "description": "Filter by object type: MESH, LIGHT, CAMERA, EMPTY, CURVE, ARMATURE, etc.",
                    },
                    "selected_only": {
                        "type": "boolean",
                        "description": "Only return selected objects",
                    },
                    "visible_only": {
                        "type": "boolean",
                        "description": "Only return visible objects",
                    },
                    "collection": {
                        "type": "string",
                        "description": "Filter by collection name",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Maximum number of objects to return (default 50, max 200)",
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_object",
            "description": "Get detailed information about a specific object including transform, modifiers, constraints, and type-specific data.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {
                        "type": "string",
                        "description": "Name of the object to get details for",
                    }
                },
                "required": ["name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_materials",
            "description": "List all materials in the scene with basic info (name, use_nodes, users, blend_method).",
            "parameters": {
                "type": "object",
                "properties": {
                    "in_use_only": {
                        "type": "boolean",
                        "description": "Only return materials that are used by objects",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Maximum number of materials to return (default 50, max 200)",
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_material",
            "description": "Get detailed material information including node tree, properties, and which objects use it.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {
                        "type": "string",
                        "description": "Name of the material to get details for",
                    }
                },
                "required": ["name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "scene_hierarchy",
            "description": "Get the scene hierarchy showing collections and object parent-child relationships.",
            "parameters": {
                "type": "object",
                "properties": {
                    "include_hidden": {
                        "type": "boolean",
                        "description": "Include hidden collections and objects",
                    },
                    "root_object": {
                        "type": "string",
                        "description": "Focus on hierarchy starting from this object",
                    },
                    "root_collection": {
                        "type": "string",
                        "description": "Focus on hierarchy starting from this collection",
                    },
                    "max_depth": {
                        "type": "integer",
                        "description": "Maximum nesting depth to include (default 10)",
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "find_related",
            "description": "Find objects related by material, collection, parent, modifier, or constraint.",
            "parameters": {
                "type": "object",
                "properties": {
                    "material": {
                        "type": "string",
                        "description": "Find objects using this material",
                    },
                    "collection": {
                        "type": "string",
                        "description": "Find objects in this collection",
                    },
                    "parent": {
                        "type": "string",
                        "description": "Find children of this object",
                    },
                    "modifier_type": {
                        "type": "string",
                        "description": "Find objects with this modifier type (e.g., SUBSURF, MIRROR)",
                    },
                    "constraint_target": {
                        "type": "string",
                        "description": "Find objects with constraints targeting this object",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Maximum results to return (default 50)",
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "api_introspect",
            "description": "Introspect Blender API to discover valid attributes, operator parameters, enum values, and node inputs BEFORE writing code. Use this to avoid errors from incorrect API usage.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query_type": {
                        "type": "string",
                        "description": "Type of query: 'object_attrs' (get object attributes), 'operator_params' (get operator parameters), 'enum_values' (get valid enum values), 'node_inputs' (get shader node inputs)",
                        "enum": [
                            "object_attrs",
                            "operator_params",
                            "enum_values",
                            "node_inputs",
                        ],
                    },
                    "target": {
                        "type": "string",
                        "description": "Target to introspect. For object_attrs: object name or empty for common attrs. For operator_params: 'module.operator' (e.g., 'mesh.primitive_cube_add'). For enum_values: 'module.operator' or empty for common enums. For node_inputs: material name or empty for common nodes.",
                    },
                },
                "required": ["query_type"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "render_async",
            "description": "Start a non-blocking background render of the scene. Returns immediately with a render_id - poll with get_render_result. Prefer this over blocking renders for anything but tiny previews.",
            "parameters": {
                "type": "object",
                "properties": {
                    "scene_name": {
                        "type": "string",
                        "description": "Scene to render. Leave empty for the active scene.",
                    },
                    "camera_name": {
                        "type": "string",
                        "description": "Camera to render from. Leave empty for the scene's active camera.",
                    },
                    "output_path": {
                        "type": "string",
                        "description": "Optional file path for the rendered image. Leave empty for an auto-generated path.",
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_render_result",
            "description": "Check the status/result of a render started with render_async. Returns status 'rendering' while in progress, or the finished result (image path, dimensions, duration).",
            "parameters": {
                "type": "object",
                "properties": {
                    "render_id": {
                        "type": "string",
                        "description": "The render_id returned by render_async.",
                    }
                },
                "required": ["render_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "cancel_render",
            "description": "Cancel an in-progress async render started with render_async.",
            "parameters": {
                "type": "object",
                "properties": {
                    "render_id": {
                        "type": "string",
                        "description": "The render_id returned by render_async.",
                    }
                },
                "required": ["render_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_active_renders",
            "description": "List all currently active async render operations with their ids and status.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
]

PYTHON_REQUEST = {
    "type": "function",
    "function": {
        "name": "request_python",
        "description": (
            "Only for an operation missing from the built-in tools. First complete supported "
            "steps. Call alone to request Python for the next round. This runs no code."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "reason": {
                    "type": "string",
                    "description": "Which operation is missing and why?",
                }
            },
            "required": ["reason"],
            "additionalProperties": False,
        },
    },
}

PYTHON_EXECUTE = {
    "type": "function",
    "function": {
        "name": "execute",
        "description": (
            "Run Blender Python only for the unsupported operation. bpy is available. "
            "Use data APIs or a 3D viewport context override. Each call has fresh variables. "
            "Find material nodes by type. Use RNA properties instead of dir(), vars() or globals()."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "code": {
                    "type": "string",
                    "description": "Complete Blender Python script",
                }
            },
            "required": ["code"],
        },
    },
}


LABELS = {
    "update_plan": ("Updating plan", "Plan updated", "Plan update failed"),
    "modify_mesh": ("Editing geometry", "Mesh edited", "Mesh edit failed"),
    "review_mesh": ("Inspecting geometry", "Mesh reviewed", "Review failed"),
    "create_curve": ("Drawing curve", "Curve created", "Curve failed"),
    "create_lathe": ("Revolving profile", "Profile revolved", "Revolve failed"),
    "frame_camera": ("Framing subject", "Camera framed", "Framing failed"),
    "set_material": ("Applying finish", "Finish applied", "Material failed"),
    "add_label": ("Printing label", "Label added", "Label failed"),
    "product_studio": ("Lighting product", "Studio built", "Studio failed"),
    "bottle_details": (
        "Fitting bottle parts",
        "Bottle updated",
        "Bottle update failed",
    ),
    "create_vessel": (
        "Creating glass vessel",
        "Vessel created",
        "Vessel creation failed",
    ),
    "create_primitive": ("Creating mesh", "Mesh created", "Mesh creation failed"),
    "add_area_light": ("Adding light", "Light added", "Light creation failed"),
    "add_camera": ("Adding camera", "Camera added", "Camera creation failed"),
    "edit_selected": (
        "Updating selection",
        "Edit verified",
        "Edit could not be verified",
    ),
    "scene_context": ("Reading scene", "Scene inspected", "Scene inspection failed"),
    "list_objects": ("Listing objects", "Objects listed", "Object lookup failed"),
    "get_object": ("Reading object", "Object inspected", "Object lookup failed"),
    "list_materials": (
        "Listing materials",
        "Materials listed",
        "Material lookup failed",
    ),
    "render_async": ("Starting render", "Render started", "Render failed"),
    "cancel_render": ("Cancelling render", "Render cancelled", "Cancellation failed"),
    "request_python": ("Checking tool coverage", "Python requested", "Request failed"),
    "execute": (
        "Python requested",
        "Code executed successfully",
        "Code execution failed",
    ),
    "query": ("Querying scene data", "Scene data retrieved", "Scene query failed"),
    "web_search_preview": (
        "Searching the web",
        "Found search results",
        "Web search failed",
    ),
    "custom_props": (
        "Reading object properties",
        "Properties retrieved",
        "Property reading failed",
    ),
    "render_settings": (
        "Configuring render",
        "Render settings updated",
        "Render settings failed",
    ),
    "render_still": ("Rendering still", "Still rendered", "Render failed"),
    "export_model": ("Exporting model", "Model exported", "Export failed"),
    "load_tools": ("Loading tools", "Tools available", "Tools unavailable"),
    "manage_object": ("Editing object", "Object edited", "Object edit failed"),
    "delete_objects": ("Deleting objects", "Objects deleted", "Delete failed"),
    "join_objects": ("Joining meshes", "Meshes joined", "Join failed"),
    "world_preset": ("Setting world", "World updated", "World setup failed"),
    "scene_graph": (
        "Analyzing scene hierarchy",
        "Scene hierarchy analyzed",
        "Scene analysis failed",
    ),
    "nodes_graph": (
        "Analyzing material nodes",
        "Material nodes analyzed",
        "Nodes analysis failed",
    ),
    "viewport": (
        "Capturing viewport image",
        "Viewport captured",
        "Viewport capture failed",
    ),
    "see_viewport": (
        "Capturing viewport image",
        "Viewport captured",
        "Viewport capture failed",
    ),
    "add_viewport_render": (
        "Capturing viewport image",
        "Viewport captured",
        "Viewport capture failed",
    ),
    "see_render": ("Rendering scene", "Render completed", "Render failed"),
}

GROUPS = {
    "industrial": ("create_grille", "mount_part"),
    "organic": ("create_sweep", "create_organic"),
    "landscape": ("create_grass", "create_rock"),
    "layout": ("place_relative", "inspect_layout"),
    "procedural": ("geometry_pattern", "surface_relief"),
    "interiors": ("create_furniture", "create_wall", "create_plant"),
    "animation": ("turntable", "keyframe_transform"),
    "modeling": ("create_loft", "modify_mesh", "create_curve", "create_lathe"),
    "product": ("create_vessel", "bottle_details", "add_label", "product_studio"),
    "materials": ("set_material", "get_material", "list_materials"),
    "studio": ("add_area_light", "add_camera", "frame_camera", "world_preset"),
    "scene": (
        "manage_object",
        "scene_context",
        "delete_objects",
        "join_objects",
        "scene_hierarchy",
        "find_related",
    ),
    "output": ("render_settings", "render_still", "export_model"),
    "jobs": ("list_active_renders", "get_render_result", "cancel_render"),
    "api": ("api_introspect",),
}
TERMS = {
    "industrial": (
        "attach",
        "mount",
        "knob",
        "button",
        "grille",
        "vent",
        "perforat",
        "speaker",
        "machine",
        "industrial",
        "hard surface",
        "hard-surface",
        "radiator",
        "panel",
        "fan",
    ),
    "organic": (
        "organic",
        "metaball",
        "blob",
        "creature",
        "sculpt",
        "animal",
        "taper",
        "horn",
        "tail",
        "tentacle",
        "tendril",
        "sweep",
        "handle",
        "branch",
        "tusk",
    ),
    "landscape": (
        "rock",
        "stone",
        "pebble",
        "boulder",
        "grass",
        "garden",
        "meadow",
        "lawn",
        "landscape",
    ),
    "layout": (
        "layout",
        "relative",
        "overlap",
        "colli",
        "beside",
        "next to",
        "behind",
        "above",
        "below",
        "in front",
        "arrange",
        "on top",
        "intersect",
        "clearance",
        "room",
    ),
    "procedural": (
        "procedural",
        "geometry nodes",
        "relief",
        "pattern",
        "array",
        "displace",
        "emboss",
        "repeated",
        "scatter",
    ),
    "interiors": (
        "interior",
        "furniture",
        "bench",
        "chair",
        "desk",
        "dining",
        "wall",
        "door",
        "window",
        "archway",
        "alcove",
        "plant",
        "foliage",
        "potted",
        "room",
        "tabletop",
    ),
    "animation": (
        "animat",
        "keyfram",
        "turntable",
        "orbit",
        "spin",
        "timeline",
        "rotating",
    ),
    "modeling": (
        "loft",
        "twist",
        "fluted",
        "spiral",
        "extrud",
        "inset",
        "solidify",
        "mirror",
        "recess",
        "array",
        "curve",
        "tube",
        "bevel",
        "subdiv",
        "boolean",
        "lathe",
        "spin",
        "revolve",
        "flute",
        "cap",
        "modifier",
        "cable",
        "handle",
        "cutout",
        "ribbed",
    ),
    "product": (
        "bottle",
        "condensation",
        "droplet",
        "beer",
        "liquid",
        "leaning cap",
        "product",
        "vessel",
        "jar",
        "vase",
        "label",
        "longneck",
    ),
    "materials": (
        "chrome",
        "aluminum",
        "brass",
        "rubber",
        "patina",
        "leather",
        "anodiz",
        "enamel",
        "copper",
        "material",
        "finish",
        "textur",
        "surface",
        "shader",
        "metal",
        "gold",
        "silver",
        "glass",
        "wood",
        "oak",
        "walnut",
        "marble",
        "linen",
        "plaster",
        "brushed",
        "roughness",
        "paint",
        "node",
        "scratch",
    ),
    "studio": (
        "light",
        "camera",
        "frame",
        "studio",
        "world",
        "sky",
        "backdrop",
        "product",
        "render",
        "realistic",
    ),
    "scene": (
        "scene",
        "rename",
        "duplicate",
        "copy",
        "parent",
        "hierarchy",
        "collection",
        "ground",
        "origin",
        "delete",
        "remove",
        "join",
        "smooth",
        "flat",
        "apply",
        "related",
    ),
    "output": (
        "render",
        "export",
        "glb",
        "gltf",
        ".obj",
        "resolution",
        "cycles",
        "eevee",
        "png",
    ),
    "jobs": ("job", "cancel", "render status"),
    "api": ("introspect", "python", "bpy", "api", "operator"),
}
REVIEWS = {
    "reference_mesh": "Convert attached image to mesh?",
    "cancel_render": "Cancel render?",
    "delete_objects": "Delete objects?",
    "join_objects": "Join meshes?",
    "render_still": "Render still?",
    "export_model": "Export model?",
}
RESTRICTED_EXCLUSIONS = {
    "delete_objects",
    "join_objects",
    "render_settings",
    "render_still",
    "export_model",
}


@dataclass(frozen=True)
class ToolSpec:
    schema: dict
    handler: str
    group: str
    restricted: bool
    labels: tuple
    review: str = ""

    @property
    def name(self):
        return self.schema["function"]["name"]

    @property
    def cost(self):
        return len(json.dumps(self.schema)) // 4


def spec(item):
    name = item["function"]["name"]
    group = next((key for key, names in GROUPS.items() if name in names), "core")
    handler = (
        "build"
        if name in TOOLS
        else "_edit_selected" if name == "edit_selected" else "_" + name + "_tool"
    )
    if name in {"request_python", "load_tools"}:
        handler = "turn"
    if name in {"execute", "request_python", "viewport", "render_async", "see_render"}:
        group = "special"
    if name == "reference_mesh":
        group = "special"
    title = name.replace("_", " ").capitalize()
    restricted = (name in TOOLS and name not in RESTRICTED_EXCLUSIONS) or name in {
        "edit_selected",
        "list_objects",
        "get_object",
        "load_tools",
    }
    return ToolSpec(
        item,
        handler,
        group,
        restricted,
        LABELS.get(name, (title + "…", title + " complete", title + " failed")),
        REVIEWS.get(name, ""),
    )


LOAD = schema(
    "load_tools",
    "Load missing native tools for the next round before requesting Python.",
    {"group": {"type": "string", "enum": list(GROUPS)}},
    ["group"],
    False,
)
REGISTRY = {
    item["function"]["name"]: spec(item)
    for item in [*SCHEMAS, *QUERY_TOOLS, LOAD, PYTHON_REQUEST, PYTHON_EXECUTE]
}
RESTRICTED = {name for name, item in REGISTRY.items() if item.restricted}
LABELS.update({name: item.labels for name, item in REGISTRY.items()})


def group_tools(group, restricted):
    names = GROUPS[group]
    if group == "industrial":
        names += ("product_studio",)
    return [
        REGISTRY[name].schema for name in names if not restricted or name in RESTRICTED
    ]


def agent_tools(prompt, restricted, vision, active_render=False):
    text = prompt.lower().replace("render camera", "camera")
    selected = [
        s.schema
        for s in REGISTRY.values()
        if s.group == "core" and s.name != "load_tools"
    ]
    remaining = []
    for group, terms in TERMS.items():
        items = group_tools(group, restricted)
        if not items:
            continue
        if (
            (active_render and group == "jobs")
            or (group == "interiors" and re.search(r"\btables?\b", text))
            or any(t in text for t in terms)
        ):
            selected.extend(item for item in items if item not in selected)
        else:
            remaining.append(group)
    if remaining:
        selected.append(
            schema(
                "load_tools",
                "Load native tools for the next round before requesting Python.",
                {"group": {"type": "string", "enum": remaining}},
                ["group"],
                False,
            )
        )
    if vision:
        selected.append(REGISTRY["viewport"].schema)
    return selected
