"""Local quality budgets and bounded, replayable project memory. No Blender imports."""

import json

# Preview budget, initial inspection angles, samples per preview, maximum edge.
PROFILES = {
    "Draft": (0, (), 0, 0),
    "Standard": (2, (0,), 16, 640),
    "High": (4, (0, 55), 24, 640),
    "Ultra": (6, (0, 60, -60), 40, 640),
}


def profile(cfg):
    name = cfg.get("quality")
    return name if name in PROFILES else "Standard"


def guidance(name):
    return {
        "Draft": "Block out the main shapes quickly. Preserve proportions, defer microdetail and avoid automatic previews.",
        "Standard": "Build complete editable components, materials and check dimensions.",
        "High": "Check the silhouette and physical scale first, then add secondary geometry, edge treatment and scale-appropriate material variation. Measure critical placements and inspect for defects.",
        "Ultra": "Plan the parts and physical dimensions. Build silhouette, secondary forms, seams, small functional details and physically plausible material layers in stages. Verify scale, geometry, contact, visibility and every user constraint. Correct measured defects before finishing.",
    }[name]


def project_memory(messages):
    """Rebuild from saved receipts so trimming a chat also trims its project state."""
    requests = []
    assets = {}
    issues = {}
    plan = None
    views = []
    for msg in messages:
        content = msg.get("content")
        if msg.get("role") == "user" and isinstance(content, str):
            if content.strip(" .!?").lower() not in {
                "continue",
                "resume",
                "keep going",
                "yes",
                "ok",
                "okay",
                "go on",
            }:
                requests.append(content[:240])
        if msg.get("role") != "tool":
            continue
        try:
            result = json.loads(content)
        except (ValueError, TypeError):
            continue
        if not isinstance(result, dict):
            continue
        tool = result.get("tool")
        if not isinstance(tool, str):
            continue
        data = result.get("data")
        if not result.get("success"):
            issues[tool] = str(data)[:90]
            continue
        issues.pop(tool, None)
        if not isinstance(data, dict):
            continue
        if (
            tool == "update_plan"
            and isinstance(data.get("steps"), list)
            and type(data.get("completed")) == int
        ):
            plan = [str(s)[:72] for s in data["steps"][data["completed"] :][:5]]
        if tool == "render_still" and data.get("visual_review"):
            views.append(data.get("angle", 0))
        obj = data.get("object")
        if isinstance(obj, str):
            prior = assets.pop(obj, {})
            prior.update(
                {
                    k: data[k]
                    for k in (
                        "material",
                        "dimensions",
                        "cap",
                        "liquid",
                        "fill_fraction",
                        "parent",
                        "bounds_in_frame",
                        "degenerate_faces",
                    )
                    if k in data
                }
            )
            assets[obj] = prior
    if not requests:
        return {}
    state = dict(
        goal=requests[0],
        changes=requests[1:][-3:],
        remaining=plan,
        issues=dict(list(issues.items())[-2:]),
        views=views[-3:],
    )
    state["assets"] = {}
    for key, value in reversed(list(assets.items())[-12:]):
        if len(json.dumps(state)) + len(json.dumps(value)) + len(key) > 1900:
            break
        state["assets"][key] = value
    return {k: v for k, v in state.items() if v}
