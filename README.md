# Kiln for Blender

Kiln is a chat panel for building and inspecting Blender scenes with a local language model. Use **Ask** for questions, **Plan** for a proposed workflow and **Agent** for scene edits.

| Agent checklist | Model created by local Qwen |
| --- | --- |
| ![The restored project checklist](docs/preview/project-plan.png) | ![The resulting bottle in solid viewport shading](docs/preview/agent-bottle.png) |

## Install

1. From the repository root, run `python3 build.py`.
2. In Blender Preferences, choose **Add-ons → Install from Disk** and select `dist/kiln.zip`. Enable Kiln and open it in the 3D View.
3. Choose **Local server**, enter your OpenAI-compatible API base URL, test the connection and save. Choose a tool-capable model for Agent.

For a first test, start with an empty scene in Object Mode. Choose **Agent → Restricted** and try this prompt.

> Make an empty green glass bottle with a cream JUNIPER label, gold star and brushed gold ribbed cap. Frame it with the existing camera. Keep a checklist and review the geometry.

Restricted allows native edits and disables generated Python. Standard asks for approval before running generated Python. Use a backup for important work.

For a finished model, choose **Standard** and request a still render or GLB, embedded glTF or geometry-only OBJ export. Kiln asks you to review each output and refuses to overwrite existing files. See [render and export](docs/local-first-build.md#render-and-export).

## Quality and asset organization

In Agent, use **Detail** above the input to choose Draft, Standard, High or Ultra. This is separate from permissions. For local vision models, High and Ultra can compare multiple approved camera angles before correcting the scene.

New creations are grouped into Blender collections per chat. To sort an existing group of objects, select them in Object Mode and press **F3 → Kiln: Organize Selected Assets**. Grass patches now contain thousands of blades in one mesh. See the [quality controls, limits and benchmark guide](docs/local-first-build.md#automatic-camera-review).

Agent can now build vented panels, mount parts to a housing, sweep tapered handles and blend organic forms. Try the [portable speaker example](docs/local-first-build.md#industrial-and-organic-parts) for a native modeling workflow with layered materials.

Mounted parts keep their parents when moved. Kiln checks for overlaps and reports possible intersections. Approved camera reviews can flag bright, dark and low-contrast regions, and Agent can adjust the four studio lights together. See the [scripted studio test](docs/local-first-build.md#reproduce-the-studio-render) for a reproducible example.

## References and revisions

With a vision-capable model selected, paste a reference image into the prompt with **Ctrl+V** or choose **+ Image**. Add a description and send. For example, ask Agent to match the silhouette, liquid level and cap position. Kiln sends the image to the selected endpoint for that turn. Reattach it for another turn.

Ask Agent to turn an attached image into a colored relief. An experimental [local TripoSR bridge](docs/local-first-build.md#convert-a-reference-to-a-mesh) also supports single-view reconstruction with a separate installation. Both conversions require approval.

Use **Copy** below your message to reuse the prompt. **Revert** restores the Blender checkpoint before that prompt and puts its text back in the composer. It also undoes subsequent manual edits and edits from other chats. Checkpoints depend on Global Undo and only work during the current file session.

## Visual review and privacy

Scene metadata, prompts, relevant chat history and tool outcomes go to the selected endpoint. The local provider can point to a remote server. Kiln stores history and settings, including keys, locally in plaintext.

For a local vision model in Standard or Unrestricted Agent mode, enable **Generation Settings → Refine with camera previews** to review up to six approved camera images per request depending on detail level. Kiln can inspect the initial render, correct visible issues and recheck the result. See [camera review and animation](docs/local-first-build.md#automatic-camera-review).

For viewport sharing, open the model menu and choose **Generation Settings → Share 3D viewport for visual review**. This is off by default. Visible overlays and popups can be included. Text-only models can check geometry and camera bounds.

See the [setup, tools and troubleshooting guide](docs/local-first-build.md) for capabilities and limits.

## Verify a build

Run `sh tests/verify.sh` with Python 3 and Blender on PATH. This runs the unit tests, builds the ZIP and exercises the packaged add-on in a temporary Blender home with simulated model responses. No model server is needed. Run `pytest tests/` for the Python tests alone.

The build also produces a versioned ZIP and `dist/BUILD_INFO.json` with the commit, working tree status, UTC timestamp and archive checksum. A dirty build includes local edits.
