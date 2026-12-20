"""Scripted Cycles reference. Run via tests/studio.sh in a disposable profile."""

import os, bpy
from pathlib import Path

assert (
    bpy.app.background
    and not bpy.data.filepath
    and os.environ.get("KILN_ISOLATED_TEST") == "1"
)
output = Path(os.environ["KILN_RESULTS"])
import kiln

kiln.register()
from kiln.engine.tools import tools_manager
from kiln.engine.still_job import exposure, projected_bounds

c = bpy.context
for obj in list(c.scene.objects):
    bpy.data.objects.remove(obj, do_unlink=True)


def call(t, **kw):
    ok, r = tools_manager.handle_tool_call(t, kw, c)
    assert ok, (t, r)
    return r


call(
    "create_primitive",
    shape="cube",
    name="Shell",
    dimensions=[0.4, 0.14, 0.24],
    location=[0, 0, 0.12],
    bevel=0.024,
)
call("set_material", target="Shell", preset="enamel", color=[0.018, 0.205, 0.19])


def mount(target, side, x=0, y=0, host="Shell"):
    print(call("mount_part", host=host, target=target, side=side, offset=[x, y]))


call(
    "create_primitive",
    shape="cube",
    name="Fabric",
    dimensions=[0.324, 0.006, 0.171],
    bevel=0.0028,
)
call("set_material", target="Fabric", preset="rubber", color=[0.009, 0.011, 0.01])
mount("Fabric", "front")
call(
    "create_grille",
    name="Screen",
    width=0.32,
    height=0.166,
    thickness=0.003,
    pattern="slot",
    rows=16,
    columns=5,
    preset="brushed_metal",
    color=[0.9, 0.61, 0.25],
)
mount("Screen", "front", host="Fabric")
for x in [-0.062, 0.062]:
    name = "Knob" + str(x)
    call(
        "create_lathe",
        name=name,
        profile=[
            [0.021, 0],
            [0.023, 0.002],
            [0.023, 0.019],
            [0.022, 0.021],
            [0.02, 0.022],
        ],
        flutes=32,
    )
    call("set_material", target=name, preset="brushed_metal", color=[0.9, 0.61, 0.25])
    mount(name, "top", x, -0.027)
call(
    "create_sweep",
    name="Belt",
    path=[
        [-0.136, 0, 0, 0.012],
        [-0.136, 0, 0.058, 0.012],
        [-0.113, 0, 0.091, 0.012],
        [-0.06, 0, 0.099, 0.012],
        [0.06, 0, 0.099, 0.012],
        [0.113, 0, 0.091, 0.012],
        [0.136, 0, 0.058, 0.012],
        [0.136, 0, 0, 0.012],
    ],
    preset="leather",
    color=[0.185, 0.053, 0.013],
    steps=10,
)
mount("Belt", "top", 0, 0.015)
call("product_studio", target="Shell", color=[0.24, 0.225, 0.205])
shot = call("frame_camera", target="Shell", direction=[0.52, -1, 0.29], margin=1.12)
for part in ("Screen", "Belt"):
    assert shot["sampled_parts"][part]["visible_rays"] > 0, shot
assert "above_host_gap" not in shot["sampled_parts"]["Belt"], shot
report = call("review_mesh", target="Shell")["assembly"]
assert not report["unchecked"] and not report["possible_intersections"], report
s = c.scene
s.render.engine = "CYCLES"
s.cycles.device = "CPU"
s.cycles.samples = 20
s.render.resolution_x = 640
s.render.resolution_y = 540
s.render.resolution_percentage = 100
medians = []
for stops in [0, -1]:
    call("product_studio", target="Shell", stops=stops)
    s.render.filepath = str(output / f"studio{stops}.png")
    bpy.ops.render.render(write_still=True)
    img = bpy.data.images.load(s.render.filepath)
    meter = exposure(img, projected_bounds(c, "Shell"))
    print("METER", stops, meter)
    medians.append(meter["luma_p10_p50_p90"][1])
    bpy.data.images.remove(img)
assert medians[0] > medians[1] > 0, medians
kiln.unregister()
