# Kiln local-first preview

These Blender screenshots use sample conversations and a simulated model list.

| [Chat](preview/chat.png) | [Agent](preview/agent.png) | [Settings](preview/settings.png) | [History](preview/history.png) |
| --- | --- | --- | --- |
| ![Ask about a selection](preview/chat.png) | ![Choose a scene edit](preview/agent.png) | ![Configure a local server](preview/settings.png) | ![Search conversations](preview/history.png) |

## Connect

Open Kiln in the Blender 3D View. A fresh profile opens Settings. If you already have a profile, use the gear button.

1. Choose **Local server**. Pick a preset or enter the full OpenAI-compatible base URL, including the API prefix. For this workspace the default is `http://localhost:8080/v1`.
2. Choose **Test connection** to fetch models using the displayed values. The test leaves the saved configuration unchanged.
3. Choose **Save**, then go back to chat. If only one model is available, Kiln selects it automatically.
4. Click the model name to search, refresh, enter an exact ID or change **Generation Settings**. Use manual entry if your server can stream chat completions but does not offer model discovery. A manual ID overrides automatic selection until you pick a discovered model.

The Ollama preset uses port 11434 and LM Studio uses 1234. Adjust these to your server. OpenRouter is optional. Choose **OpenRouter**, enter the key and select **Save and use**. Kiln checks the model list before saving. Switching tabs alone does not change the active provider. Changing a local URL clears the previous endpoint's saved key and model when applied. Kiln remembers one local configuration and one OpenRouter configuration.

## Local response time

Switch **Thinking** off above the local chat input for a faster reply. This saves the same preference as **Generation Settings → Fast response (disable thinking)**. Switching Thinking on restores the server’s default behavior. The header shows **Local · Fast**. This option asks the local server to skip extended reasoning using `chat_template_kwargs.enable_thinking=false`. By default, Kiln lets the server choose whether to reason. Turn it off if the endpoint rejects the option or the results are worse on complex tasks. The setting applies to all modes for this local profile and resets when the server URL changes.

The status above the composer shows connection, model reasoning, tool preparation and response activity. When a local server streams reasoning text, an expandable **Model reasoning** card shows the latest lines. Click **Expand** to read more. Kiln keeps up to 64,000 characters per round in the open view and excludes them from saved history and subsequent requests. Fast response can suppress that text. A tool runs only once the model finishes sending its arguments and any required approval is granted. **No data** means Kiln hasn't received a new progress update for at least ten seconds. The server may still be computing.

For timing diagnostics, look for `Model phase` in the Blender console. Elapsed time starts when Kiln accepts the prompt. Compare time to the first text or tool call separately from time to complete the whole task. The scripted smoke tests check behavior and do not measure inference speed.

## Work with a scene

Select **Ask**, **Plan** or **Agent** in the composer. A new session starts in **Ask**. Selecting a starter fills the composer for editing and never sends it automatically. Press Enter to send or Shift+Enter to insert a line break.

| Mode | Example | Behavior |
| --- | --- | --- |
| Ask | What object is active and how large is it? | Sends a scene snapshot and recent conversation. No tools. |
| Plan | Plan a three-point lighting setup for this object. | Requests a numbered plan. No tools or automatic execution. |
| Agent | Add a brass sphere, an area light and a camera framing the sphere. | Uses Blender tools and the selected provider’s execution permissions. Requires a tool-capable model. |

Open **History** to search conversation titles and messages. Drafts are retained per chat for the current session.

### Paste a reference

Select a model and server that accept images. Click the input, press **Ctrl+V** with an image on the clipboard or choose **+ Image** for PNG, JPEG or WebP. Check the thumbnail, type what to match, then send. **× Image** removes the attachment before sending. Clipboard text takes priority if the source supplies both formats. On Linux, if Blender cannot read clipboard images, Kiln tries a system clipboard helper. Use the file picker if unavailable.

Kiln sends a single reference to the selected endpoint with this turn, including tool follow-ups. This is independent of viewport sharing and camera review. The longer edge is limited to 1280 pixels. Kiln keeps the text in history and discards the attachment after sending. Attach it again for a future turn or after reverting. Changing chats or models may require reattaching.

### Convert a reference to a mesh

Attach an image in Agent and ask “Turn this image into a raised colored relief, 0.4 m wide along its longest edge.” Review the conversion before it runs. Blender maps brightness to height, adds a backing and stores colors on the vertices. This is useful for plaques and stamps. Shadows also become height differences. The relief grid is limited to 160 samples along the long side. The chat endpoint still receives the attachment.

For experimental single-view reconstruction, use the separate [bridge script](../extras/triposr_bridge.py) from this repository. It is outside the add-on zip. Use a dedicated environment with [TripoSR](https://github.com/VAST-AI-Research/TripoSR/blob/main/run.py), its dependencies and trusted local weights installed. Supply a directory containing config.yaml and model.ckpt. From the Kiln repository root, run the following in that environment.

```sh
PYTHONPATH=/path/to/TripoSR python3 extras/triposr_bridge.py /path/to/local/weights --device cuda:0
```

Use `--device cpu` for CPU inference. Once the service reports ready, launch Blender with `KILN_TRIPOSR=1 blender`. Attach a centered cutout of one object and request “Reconstruct the attached object with TripoSR at 0.3 m.” On approval, Kiln sends the PNG to the local service at `127.0.0.1:8766/mesh` and imports validated triangles and optional vertex colors. Use only a trusted local service on this port. Stop the bridge with Ctrl+C when finished.

The bridge composites transparency onto gray and does no automatic background removal. Inspect hidden sides, scale, orientation and topology before using the result. Kiln centers the bounds in X and Y, places the base at the requested location and fits the longest dimension to the requested size. The Blender tests simulate the bridge response. They do not test neural reconstruction quality.

### Copy and revert

**Copy** copies your prompt text. To try a different approach, choose **Revert** on a user message and review the confirmation. Kiln restores the Blender state immediately before that prompt, removes that message and later messages from this chat, and replaces your draft with the prompt. Edit and resend when ready.

Blender undo is file-wide. Later manual edits and edits from other chats also roll back. Other chat transcripts and exported files stay intact. Save a separate copy first if you need those edits. Checkpoints require Object Mode and Global Undo at submission. They expire when Blender discards the undo step or you reopen a file. Kiln keeps the conversation if the checkpoint has expired. Recording checkpoints uses undo steps and starts a new undo branch after a manual undo.

### Agent permissions

In Agent, click [**Standard** above the input](preview/controls.png) to pick a permission level. Both composer controls save immediately for the active provider. They are available between requests. You can also choose a level in **Settings → Agent permissions**, then click **Save** or **Save and use**. Changing the local URL resets the draft to Standard.

| Permission | What happens |
| --- | --- |
| Restricted | Limits Agent to the dedicated scene tools listed below. Python and render controls are unavailable. |
| Standard (default) | Agent can also inspect materials and relationships, query Blender APIs, use render tools, and propose Python. Each script needs approval. |
| Unrestricted | The same tools are available. Python runs automatically through Kiln’s existing code checks. Use only with trusted endpoints and a backup. |

For [Python review](preview/review.png), inspect the script and use **Next** or **Back** for long scripts. **Run once** approves only the displayed call. **Decline** or Esc stops the remaining steps. Previous edits stay in the scene. Cancelling a render through Agent also needs confirmation. Ordinary supported edits run immediately. Joining or removing objects, rendering a still and exporting files require review.

For ordinary requests, Kiln offers built-in operations first. If an operation is missing, the model can request Python in a separate round with a reason. Kiln then makes one script available for the next round and returns to built-in operations afterward. This adds a model round trip when the fallback is needed. In Standard the review includes the reason. Explicit Python requests can go directly to the script step. Choose Restricted to rule out generated Python entirely.

Kiln selects additional tools based on the prompt. It flags models that report no tool support. Some local servers omit this information, so Kiln lets you try Agent when support is unknown.

### Build a studio scene

Open **Agent** in Object Mode and try this prompt with a tool-capable model.

> Create a brass sphere at (3, 0, 1), metallic 1 and roughness 0.35. Add a soft 800 W area light and a 50 mm camera framing it. Keep the render camera. Summarize briefly.

[Agent controls](preview/agent.png) · [Local Qwen session in Blender](preview/studio.png)

- **Create a mesh** with `create_primitive`. Choose a cube, sphere, cylinder, cone or plane. Set dimensions, world position and optional material properties such as linear RGB color, metallic and roughness. Solid shapes support a bevel modifier. The new object becomes the sole selection.
- **Create a hollow glass object** with `create_vessel`. Position specifies the base center. The default bottle is 0.23 Blender units high and 0.066 across. The tool creates the open glass body and material. Labels, caps and liquid require separate work. [Glass body from a local Qwen test](preview/vessel.png).
- **Draw tubing and trim** with `create_curve`. Choose an editable Bézier or polyline path with two to 64 local XYZ points, a radius and optional color.
- **Edit geometry** with `modify_mesh`. Extrusion changes a base mesh face along its normal, defaulting to the face with the highest center in local Z. Array, bevel, subdivision and Boolean operations create modifiers. Arrays use a constant local offset. A Boolean changes its cutter to wire display and excludes it from renders. Undo restores both objects.
- **Revolve a profile** with `create_lathe`. Supply two to 64 bottom-to-top [radius, height] pairs. Radii must be positive except at the endpoints, which may reach zero. The solid has closed ends and optional fluting for ridged knobs and caps.
- **Apply a finish** with `set_material`. Choose glass, gold, steel, ceramic, plastic, paper, matte, oak, walnut, marble, linen or plaster. Override color, roughness, metallic, transmission, IOR or coat. For procedural wear, choose grain, brushed, scratches, smudges or fingerprints. Adjust strength and texture scale. These procedural patterns use generated coordinates and vary roughness. Grain, brushed surfaces and scratches also use bump mapping. This replaces the active slot on an editable single-user mesh.
- **Print a label** with `add_label`. The band and lettering form one child mesh around the target’s local Z axis. Text faces local −Y by default. Adjust radius, height, center Z, arc, rotation and paper and ink colors. Add a subtitle, letter spacing, a star, diamond or seal emblem, double border and a custom metallic accent color. Repeating the same body, neck or back slot updates its generated artwork in place. Use separate slots for distinct labels. This is geometry using Blender’s default font. It does not import logo artwork or conform to arbitrary surfaces.
- **Frame a subject** with `frame_camera`. Kiln aims the named or current perspective camera at the mesh and its visible mesh children, changes the lens and makes it active. With no scene camera it creates one. Rigged, shifted and shared cameras are unsupported.
- **Light the selection** with `add_area_light`. Set the power, color and size. The default target is the center of the selected mesh bounds.
- **Frame the selection** with `add_camera`. Omit the location and aim point for automatic framing. Kiln checks the selected mesh bounding boxes against the camera frame and clipping range. This check cannot detect obstructions. Without selected meshes, the default target is the origin. The camera tool preserves the render camera. Select the new camera in Blender and press Ctrl+Numpad 0 to make it active.
- **Inspect and adjust** with `list_objects`, `get_object` and `edit_selected`. Lights and cameras preserve the selection. Each successful edit has a separate Blender Undo step.

### Industrial and organic parts

Try this prompt in Restricted Agent with High detail.

> Make a compact retro portable speaker. Round the teal enamel case edges. Mount a contrasting metal grille on the front, two knobs on top and a curved brown leather carry handle. Frame and light the entire assembly.

- Use `create_grille` for real openings through a panel facing negative Y. Ask for rows, columns, round holes or slots, thickness and openness.
- Use `mount_part` to parent a part to a host and align its bounds with a side. Offsets use X/Z on front and back, X/Y on top and bottom, and Y/Z on left and right. Alignment preserves orientation. Check the fit on curved or concave surfaces.
- Use `create_sweep` for handles, horns and tendrils with local [x, y, z, radius] samples. Keep bends gradual to avoid self-intersection. Use `create_organic` for smooth masses made from overlapping spheres with the same four values.
- Name generated parts and ask for revisions by exact name. For example, “Revise FrontGrille to use six rows of round holes.” Check placement again after changing dimensions.
- Use `modify_mesh` to inset a face, mirror about the local origin, give a sheet thickness or bevel edges with up to 12 segments. For finishes, ask for enamel, anodized metal, leather, rubber or patinated copper. These use shader nodes for color, roughness and fine surface detail.

### Check an assembly

After mounting a part, Kiln automatically samples its geometry against its host and nearby siblings. Ask Agent to run `review_mesh` on the host to check the assembly again. It checks up to twelve visible direct mesh children, limits total geometry work and reports unchecked pairs. Inspect nested assemblies separately. For a specific pair use `inspect_layout`.

When framing a perspective shot, Kiln casts camera rays toward samples on up to eight included meshes or Kiln grilles and sweeps from the same project. If all samples miss, check for hidden parts. A handle above the case may need a support. Viewport rays can disagree with a render through glass or with different render visibility. For a flush fit, pass the grille or sweep as the target to `inspect_layout` and the housing as its reference. Kiln suggests the world origin for front or top alignment.

A possible intersection includes a sampled point and its distance to the nearest surface in Blender units. This can catch one piece hidden entirely inside another. Check whether the overlap is intentional. Thin overlaps, open surfaces and exact duplicates can mislead these tests. Zero warnings do not establish physical contact. Use `move_object` with world coordinates to reposition a mounted part without removing its object parent.

### Interiors and plants

Try these two requests in the same Agent chat.

> Create a walnut bench called Birch with an olive linen cushion, width 1.4. Add a potted plant called Fern on the floor to its right and a plaster wall with an arched door behind. Frame Birch and Fern together.

> Widen Birch to 1.8. Keep its cushion and reframe both subjects.

The three native generators use bottom-center placement. Set Z to the floor or tabletop height. Dimensions use Blender units. Each object is an editable mesh. Each revision is one undo step.

- `create_furniture` makes tables, benches and chairs. Height measures the seat or tabletop. The chair back extends higher. Width follows local X and the front faces local −Y.
- `create_wall` supports one rectangular or semicircular-topped opening. Set the sill to zero for a door or raise it for a window. The opening height includes the arch. Set opening to none to fill it.
- `create_plant` builds a pot, soil and broad leaves or grass blades. The seed controls repeatable variation.
- Reuse the same tool with `revise` set to the object name. Omitted parameters and unchanged material slots are retained. Use a separate move operation for location changes. Direct mesh edits, shared mesh data, shape keys or modifiers can prevent regeneration.
- `frame_camera` takes a target plus up to 16 more names in `include`. Exclude background walls and floors when framing a group of furnishings.

### Geometry Nodes and layout

Try “Make a ring of eight brass studs with a radial Geometry Nodes pattern. Place the ring above a plinth with a 2 mm gap, check for intersection and frame both from a clear angle.”

- `geometry_pattern` creates linear copies using local XYZ spacing or a ring around the mesh origin in local XY. The count is the total number of copies. `surface_relief` subdivides and displaces vertices along normals with procedural noise. Both leave the source mesh editable. Repeating a tool replaces its generated node group when its modifier is last in the stack. Preserve custom node changes separately before revising.
- `place_relative` uses world bounds including visible mesh children. When the reference is an ancestor, Kiln uses its own mesh and excludes its children. Horizontal placement aligns bases. Front is negative Y. `inspect_layout` compares two evaluated meshes individually. Overlapping bounds alone do not establish contact. Triangle tests can miss containment and coplanar faces.
- `frame_camera` with `composition=auto` samples 15 front-facing views and favors less overlap of the subjects’ projected bounds. Use `include` for the other subjects. An explicit direction takes priority. Check a render to judge actual visibility.

### Organize a scene

Kiln groups new Agent objects under a per-chat collection named after the first asset. Categories include Models, Vegetation, Landscape, Lighting, Cameras, Studio and Controls. Numbered names such as Grass0 and Grass29 share a family folder. Existing objects keep their names and parent relationships. Multi-linked objects and assets shared between scenes are skipped. Blender may suffix duplicate collection names.

Select existing objects in Object Mode and use **F3 → Kiln: Organize Selected Assets** to tidy the Outliner. Use Blender Undo to reverse that operation. Automatic organization leaves new objects in custom collections created by scripts. Ask Agent to move an unselected mesh by name with `move_object`. It requires a visible, unlocked root without constraints or animation.

Use `create_grass` for a seeded oval or rectangular sod patch with up to 30,000 curved ribbon blades in one mesh. The ribbons intentionally have open edges. Use `create_rock` for a flat-based, irregular stone with specified dimensions. Both support `revise` by object name. Vary the seeds for distinct silhouettes.


Agent can rename, duplicate, parent, unparent, move to a collection, ground an object using evaluated bounds, center a mesh origin, set smooth or flat shading and apply a named modifier. Duplicating copies a single object with its own data. Parenting keeps the world transform for ordinary unrigged objects. Shading, applying modifiers and centering origins require a single-user mesh.

In Standard or Unrestricted mode, Agent can also propose joining plain meshes or removing named objects. Both operations require review. Joining consumes all but the first mesh. These scene edits use Blender Undo.

### Render and export

Choose **Standard** and try this in a saved project with a bottle named Ash.

> Set Cycles to 480 by 600 with 32 samples. Use a dark studio world and two area lights. Frame Ash with the current camera. Render ash.png and export Ash with its label as ash.glb.

[Sample Cycles render](preview/ash-render.png) · [Live render preview in chat](preview/render-chat.png) · [Export approval](preview/export-review.png)

Set the aspect ratio before framing. The camera fits the evaluated corners on both axes. Kiln can configure Cycles, Eevee or Workbench and assign studio, sky or dark world backgrounds. Setting a world creates a new world for the scene.

- **Render still** asks for approval even without a file. It renders the active scene camera into Render Result. Optionally specify a new PNG path. Chat uses Blender’s interactive render job. Agent waits while the panel stays responsive. Stopping Agent discards pending publication. To interrupt rendering itself, use Blender’s render cancel control. Kiln temporarily disables compositing and the sequencer to avoid extra file outputs. The live panel shows a local thumbnail. The thumbnail stays local unless you enable camera review and approve sharing.
- **Export model** asks for approval showing the path and object list. Choose visible meshes or curves. Visible renderable mesh and curve descendants are included. GLB and embedded glTF are single-file exports. OBJ exports geometry without material sidecars. Blender-specific shaders may look different in other viewers. Kiln restores the previous selection.
- **Paths** may be absolute or relative to the saved blend file. Use an existing directory and a new filename. Publishing requires a filesystem supporting hard links. Kiln refuses to overwrite files. Blender Undo does not delete an exported file. Review is required even with Unrestricted permissions.

### Local model request size

Kiln sends common tools first and enables extra groups for matching prompts. Agent can call `load_tools` to load a missing group on the next round, subject to the current permissions. Active Kiln render jobs expose job controls in Standard and Unrestricted modes even for short prompts like “stop”. Ask and Plan remain tool-free.

With a local Standard profile and visual review off, the request log estimates 1,113 tool tokens for “Add a sphere” compared with about 3,400 when all native schemas were always present. More complex prompts can still require the full set. The estimate uses serialized character count divided by four. Actual token counts and response times depend on the model and server.

### Inspect the result

Agent can use `review_mesh` to check dimensions, modifiers, material names, topology and camera bounds without sharing images. Open edges are expected on some surfaces, including paper labels. Dense meshes skip the edge and face analysis. Bounding boxes cannot detect occlusion.

For image-capable local models, open the model menu, choose **Generation Settings** and enable **Share 3D viewport for visual review**. This setting defaults to off and is tied to the configured server URL and model. It permits Agent to share images in all permission modes, including Restricted. The server must accept OpenAI-compatible image inputs. Disable it if the endpoint rejects images.

Kiln sends a PNG of the largest separate 3D area, including visible overlays and popups, to the selected endpoint. Close sensitive panels first. Camera review temporarily switches to the camera view, then restores the view. The image is limited to 1024 pixels on its longest side and is used in the next model request only. Kiln keeps metadata in chat history. The server may retain requests. Newly switched material or rendered views may still be loading when captured.

[Sample solid viewport shared with a local Qwen model](preview/juniper.png)

### Automatic camera review

For a local vision model, select **Generation Settings → Refine with camera previews**. This option starts off, is separate from viewport sharing, and applies to the selected endpoint and model in Standard or Unrestricted Agent mode.

1. Ask Agent to finish the scene and frame the subject last. For example, “Frame Lager from the front, check that its cap leans to the right in the camera image, and correct it if needed.”
2. Check the camera, frame, resolution and destination model on the review card. Approve to render and send a PNG. Declining stops the turn and leaves completed edits intact.
3. Choose **Detail** above the input. The setting is saved per provider and guides modeling even when camera sharing is disabled.

| Detail | Initial inspection | Total preview limit | Cycles samples per automatic shot |
| --- | --- | --- | --- |
| Draft | Blockout without automatic review | 0 | — |
| Standard | Main camera | 2 | 16 |
| High | Main camera and +55° | 4 | 24 |
| Ultra | Main camera and ±60° | 6 | 40 |

High and Ultra use temporary orbit cameras and send the approved initial views together. Use a model and server that accept multiple images. Standard is a better fit for limited context or single-image servers. A reference image adds another input. Each preview is at most 640 pixels on its longest side. An explicit request such as “do not render” disables automatic review for that turn.

After a correction batch Kiln can request a fresh main view. The model can finish early. At the automatic review limit, editing ends and planned file outputs still require approval. Kiln measures brightness across the preview and within up to four projected mesh boxes. It flags potential loss of highlight detail, dark shadows and low contrast for the vision model to assess. Boxes include background and occluders. Check the image before judging exposure.

For a studio made with this build, ask Agent to adjust `product_studio` for the same target with `stops` between −4 and +4. This sets the four original softboxes relative to their baseline. −1 halves power, +1 doubles it and 0 restores the initial power. Existing unrelated lights, world and camera exposure are untouched. Shared or animated light data prevents adjustment. Try “Inspect the product preview, reduce studio power one stop from baseline if highlights are blown, then recheck.”

Improved main frames can add **Kiln • Best framing** to Blender Undo History. The measurement prioritizes fewer clipped object bounds and then a projected span near 85% for the same camera, frame and subjects. This measures composition only. During refinement, Kiln rejects camera corrections that clip additional bounds and removes attempted modifiers that introduce zero-area faces on meshes within the inspection budget. Restoring an entire earlier scene remains a manual decision. Undo History affects other edits too.

Kiln includes projected bounding boxes for up to twelve framed meshes and descendants. The coordinates run from 0 to 1 inside the frame, measured from the lower left. Bounds can extend beyond the image and do not prove visibility. The model can misread small details, so check the chat thumbnail before accepting the result. Kiln keeps camera images out of saved chat. The selected server may retain the request.

### Procedural shapes, materials and animation

- Ask for a ribbed or twisted solid. `create_loft` connects elliptical cross sections in increasing Z order. Each section supplies X radius, Y radius and height. Choose up to 32 ribs, fractional rib depth up to 0.24 and twist up to one turn in either direction. The result is an editable mesh.
- For a cold bottle, add the label first, then ask for condensation. `bottle_details` scatters up to 600 seeded water beads on a Kiln longneck, skipping label heights. Repeat with a different count or seed to replace the beads. A seal emblem adds a foil rosette and rules. The paper, foil and crown use procedural surface detail.
- `keyframe_transform` keys one local XYZ channel on a named object at a specified frame. Euler angles use degrees. Choose constant, linear or Bézier interpolation. Shared actions, locked channels, drivers and NLA tracks are excluded.
- `turntable` creates an orbit rig and a new active camera around the subject and its children. It sets the timeline range and moves to the first frame. For a three-second loop at 24 fps, request 72 frames. The last key is one frame beyond the playback range to avoid a repeated frame. Use a floor with space around the subject. A studio backdrop may obstruct a rear camera angle. Play the timeline to review the motion. Rendering an animation to video is a separate Blender operation.

### Multi-step edits

The live header shows tool outcomes and preview counts alongside any model-reported checklist. A malformed checklist no longer blocks independent tool calls. Scene-edit failures still stop the remaining batch. A compact project record is rebuilt from the retained conversation when history space permits. It includes the original goal, recent requests, outstanding steps, recorded failures and recently touched object names and measurements. It can be stale after manual edits. The actual scene takes precedence. Revert also trims the source records.


For detailed work, ask Agent to keep a checklist. The `update_plan` tool publishes up to ten ordered steps and marks the completed prefix. The model reports progress. Kiln repairs a known local-server issue where the completion count is folded into the steps array. If the checklist is invalid, Kiln skips the rest of that batch and lets the model resume without checklist updates. Kiln pins the current step and count below the model menu, restores them when you reopen a chat, and keeps the latest checklist in the conversation summary. Short panels show the checklist in chat only. Ask Agent to check its work against mesh measurements or a viewport image before it marks a step done.


Type **continue** in the same chat to send a new request with previous work. Kiln keeps the saved transcript and uses the provider history budget to send the initial goal, latest substantive request, recent answers and compact tool outcomes. Long content can be shortened and older exchanges omitted. Interrupted turns count even without a final answer. Starting a new chat separates the history. During a long request, Kiln summarizes older tool results and keeps the latest three rounds intact when the transcript grows beyond 12,000 characters.

See [a two-step edit with a local Qwen model](preview/local-agent.png) in a factory Blender scene. The test enabled only edit_selected.

When an Agent tool fails, Kiln skips the remaining calls in that batch. The model receives the failure and can submit corrected steps. Earlier edits stay in the scene. Kiln stops before repeating a failed call with the same arguments. After 48 tool rounds, Kiln pauses if the model requests another action. Choose **Continue** to run the pending batch with the current conversation and tool results. Python approval still applies. Use Stop or Esc to discard the pending batch. This repeats every 48 rounds, up to 250 requested calls including skipped calls. The pending task lives in memory and cannot be resumed after closing the chat.

[Reasoning display](preview/reasoning.png) · [Failure details and Continue](preview/pause.png). These examples use scripted replies and a shortened pause interval.

Click a failed tool card to inspect the error. For Python exceptions, look for the exception type and script line. Kiln attempts to remove newly created objects and restore saved transforms. Edits to existing geometry, shaders and render settings may persist. Check the scene before repeating an operation.

For selection edits, the chat shows the object name and the values read back from Blender. Scale and location are local to the object’s parent. For mesh transforms, the model also receives the world Z range of the evaluated bounding box. This range can extend beyond the mesh, especially for rotated objects.

Use Agent with trusted endpoints and a backup of your work. The dedicated edit_selected tool supports location, scale and color in Object Mode. Color assigns a new material to the active slot on a single-user mesh. These edits use Blender's undoable operator mechanism. Arbitrary Python can make changes that undo cannot recover. Stop discards queued steps. It cannot interrupt a Blender operation already running or guarantee that a server immediately stops computing.

**Privacy**. The selected provider receives your prompt, recent chat, scene metadata and relevant tool results. Local endpoints can be remote URLs. Check the destination before sending. Chat history and settings, including keys, are stored locally as plaintext. Avoid sharing the config directory.

## Troubleshooting

- **No models**. Load a model in the server, verify the URL and refresh from the model menu.
- **Key rejected**. Check the selected provider. A key saved for one endpoint is not automatically transferred to another.
- **Missing model endpoint**. Confirm the API prefix or enter the model ID manually.
- **Output limit reached**. Increase the output limit in Generation Settings, including room for reasoning, or ask for a smaller task.
- **Tool error**. Inspect the scene before retrying. Kiln does not automatically resubmit an entire failed turn.

## Verification

Run from the repository root with Blender available on PATH.

```sh
sh tests/verify.sh
```

The Blender test uses a temporary home and factory scene. It renders a tiny CPU sample, exports temporary GLB, glTF and OBJ files and checks approval and undo behavior. It drives timer callbacks directly and checks layout construction, discovery, streaming, tool dispatch, selection edits, history, cancellation, profile isolation and re-registration. To exercise a single loaded model on localhost port 8080, run the optional live check. This sends synthetic requests and factory scene context. Only list_objects is available to the model.

```sh
KILN_LOOPBACK=1 KILN_ZIP=dist/kiln.zip sh tests/blender_smoke.sh
```

For a manual smoke test, open a factory scene, connect, switch modes, resize the overlay, change Cube's scale with edit_selected and try Ctrl+Z. Check the model picker and draft recovery with the server stopped.

### Reproduce the studio render

After building the zip, run `sh tests/studio.sh`. This uses a fixed sequence of native operations in an isolated scene without an LLM. It renders the [reference speaker](preview/speaker-studio.png) twice with Cycles on CPU, checks that lowering studio power lowers median brightness, and prints the temporary output folder. The grille and knobs use the `brushed_metal` preset.

### Local generation benchmarks

Build the archive, then run `sh tests/local_benchmark.sh bottle garden` against a tool-capable server at `http://localhost:8080/v1`. The runner uses the first discovered model or `KILN_MODEL`, with `KILN_QUALITY` defaulting to High. Each prompt runs in an isolated factory scene with Restricted permissions and a default 24-round benchmark limit. To test the normal Agent budget use `KILN_ROUNDS=48 sh tests/local_benchmark.sh speaker`. The results record the chosen limit. The harness renders a separate 480-pixel CPU still afterward where possible. It tests native generation separately from interactive preview approvals.

Results go to the printed temporary directory. Read the JSON for time to first mesh, model completion, skipped calls, failures and scene checks. A completed turn can still miss requirements. Inspect the PNG manually and record human ratings separately. Use `sh tests/local_benchmark.sh speaker` for the portable speaker. It checks for a grille and handle, tests whether camera rays reach the grille, and samples contact with another mesh for swept handles. Contact with one mesh does not prove that both ends are supported. The benchmark disables interactive visual review. Compare the [early Qwen render](preview/speaker.png) with a [24-round studio run](preview/speaker-agent.png). The latter reached its round limit. Its front grille was visible, but the handle failed the contact check. Inspect the highlight brightness, material contrast and handle clearance by eye.

Additional prompts are mug, perfume, chair, keyboard, fan, camera, engine, study and creature. These use general scene checks. Bottle and garden also check specific generated parts.

| Earlier garden run | With procedural grass and rocks | Half-empty bottle |
| --- | --- | --- |
| ![Green disk and rounded primitives](preview/garden-baseline.png) | ![Grass blades and irregular rocks](preview/garden-procedural.png) | ![Half-empty bottle and leaning crown](preview/benchmark-bottle.png) |

These are separate Qwen runs. Lighting, scale and composition also vary. The garden example still has bright highlights and the bottle render uses a simple studio setup.

## Check a half-empty bottle in Agent

Try “Make a realistic clear beer bottle half empty, with one gold crown leaning against it. Keep the liquid line visible. Stage it and render a 480 × 600 Cycles preview.” Review the destination before approving the render. Solid viewport shading hides the liquid behind opaque glass. Use the preview or Rendered shading to judge the result.

[Live local-model render](preview/half-empty-live.png) from Qwen3.8-Flash-Next-UD-IQ4_XS with 32 Cycles samples.

- `create_vessel` creates the hollow glass. On an upright unmodified Kiln bottle, `bottle_details` fits a drink by interior volume and a crimped crown against the wall and base plane. Set `fill_fraction` to 0.5 for half volume. Specify `cap` as left or right. Omit either part to leave it unchanged. Revisions replace the generated mesh and material for each requested part. Separate legacy parts are left alone.
- Add labels after filling. Omit body label dimensions for a low label at half fill. Use `product_studio` once for a seamless floor and four rectangular lights. It leaves existing lights in place. Set the render dimensions before `frame_camera`.
- A completed checklist records what the model reported. Check the tool receipts for actual changes. If Agent prints a recognized tool log, Kiln suppresses it and retries once per turn. Printed text cannot authorize edits. A second detected log stops the turn with an error.
