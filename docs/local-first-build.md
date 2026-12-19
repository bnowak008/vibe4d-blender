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

### Agent permissions

In Agent, click [**Standard** above the input](preview/controls.png) to pick a permission level. Both composer controls save immediately for the active provider. They are available between requests. You can also choose a level in **Settings → Agent permissions**, then click **Save** or **Save and use**. Changing the local URL resets the draft to Standard.

| Permission | What happens |
| --- | --- |
| Restricted | Limits Agent to the dedicated scene tools listed below. Python and render controls are unavailable. |
| Standard (default) | Agent can also inspect materials and relationships, query Blender APIs, use render tools, and propose Python. Each script needs approval. |
| Unrestricted | The same tools are available. Python runs automatically through Kiln’s existing code checks. Use only with trusted endpoints and a backup. |

For [Python review](preview/review.png), inspect the script and use **Next** or **Back** for long scripts. **Run once** approves only the displayed call. **Decline** or Esc stops the remaining steps. Previous edits stay in the scene. Cancelling a render through Agent also needs confirmation. Ordinary scene edits run immediately in all three levels.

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
- **Apply a finish** with `set_material`. Choose glass, gold, steel, ceramic, plastic, paper or matte. Override color, roughness, metallic, transmission, IOR or coat. For procedural wear, choose grain, brushed, scratches, smudges or fingerprints. Adjust strength and texture scale. These procedural patterns use generated coordinates and vary roughness. Grain, brushed surfaces and scratches also use bump mapping. This replaces the active slot on an editable single-user mesh.
- **Print a label** with `add_label`. The band and lettering form one child mesh around the target’s local Z axis. Text faces local −Y by default. Adjust radius, height, center Z, arc, rotation and paper and ink colors. Add a subtitle, letter spacing, a star, diamond or seal emblem, double border and a custom metallic accent color. This is geometry using Blender’s default font. It does not import logo artwork or conform to arbitrary surfaces.
- **Frame a subject** with `frame_camera`. Kiln aims the named or current perspective camera at the mesh and its visible mesh children, changes the lens and makes it active. With no scene camera it creates one. Rigged, shifted and shared cameras are unsupported.
- **Light the selection** with `add_area_light`. Set the power, color and size. The default target is the center of the selected mesh bounds.
- **Frame the selection** with `add_camera`. Omit the location and aim point for automatic framing. Kiln checks the selected mesh bounding boxes against the camera frame and clipping range. This check cannot detect obstructions. Without selected meshes, the default target is the origin. The camera tool preserves the render camera. Select the new camera in Blender and press Ctrl+Numpad 0 to make it active.
- **Inspect and adjust** with `list_objects`, `get_object` and `edit_selected`. Lights and cameras preserve the selection. Each successful edit has a separate Blender Undo step.

### Inspect the result

Agent can use `review_mesh` to check dimensions, modifiers, material names, topology and camera bounds without sharing images. Open edges are expected on some surfaces, including paper labels. Dense meshes skip the edge and face analysis. Bounding boxes cannot detect occlusion.

For image-capable local models, open the model menu, choose **Generation Settings** and enable **Share 3D viewport for visual review**. This setting defaults to off and is tied to the configured server URL and model. It permits Agent to share images in all permission modes, including Restricted. The server must accept OpenAI-compatible image inputs. Disable it if the endpoint rejects images.

Kiln sends a PNG of the largest separate 3D area, including visible overlays and popups, to the selected endpoint. Close sensitive panels first. Camera review temporarily switches to the camera view, then restores the view. The image is limited to 1024 pixels on its longest side and is used in the next model request only. Kiln keeps metadata in chat history. The server may retain requests. Newly switched material or rendered views may still be loading when captured.

[Sample solid viewport shared with a local Qwen model](preview/juniper.png)

### Multi-step edits

For detailed work, ask Agent to keep a checklist. The `update_plan` tool publishes up to ten ordered steps and marks the completed prefix. The model reports progress. Kiln keeps the latest checklist in the conversation summary. Ask Agent to check its work against mesh measurements or a viewport image before it marks a step done.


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
python3 -m unittest discover -s tests
python3 build.py
KILN_ZIP=dist/kiln.zip sh tests/blender_smoke.sh
```

The Blender test uses a temporary home and factory scene. It drives timer callbacks directly and checks layout construction, discovery, streaming, tool dispatch, selection edits, history, cancellation, profile isolation and re-registration. To exercise a single loaded model on localhost port 8080, run the optional live check. This sends synthetic requests and factory scene context. Only list_objects is available to the model.

```sh
KILN_LOOPBACK=1 KILN_ZIP=dist/kiln.zip sh tests/blender_smoke.sh
```

For a manual smoke test, open a factory scene, connect, switch modes, resize the overlay, change Cube's scale with edit_selected and try Ctrl+Z. Check the model picker and draft recovery with the server stopped.
