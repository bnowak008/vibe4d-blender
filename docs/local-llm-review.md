# Kiln local LLM and Blender UX review

19 December 2026 · Working tree based on `1ed2643`, including local edits.

## First milestone

A fresh install should let someone connect to the model already running on their computer, ask “What is selected?”, change only that selection, see what changed, and undo it. Keep the existing OpenAI-compatible transport and Blender tool registry. The first blockers are in navigation, model selection, response handling and tool execution. Defer a new renderer, additional provider SDKs and more tools until this workflow passes.

## What I verified

| Check | Result | Scope |
| --- | --- | --- |
| Direct local HTTP, outside the network sandbox | `localhost:8080/v1/models` advertised only `Qwen3.8-Flash-Next-UD-IQ4_XS`. Ports 11434 and 1234 did not answer. | Snapshot of this machine. Server implementation unknown. |
| Two synthetic streaming requests to port 8080 | Exact text “4” in 0.83 s. A separate request produced a structured `list_objects` call in 1.30 s. Both contained reasoning deltas. | Direct HTTP with a minimal tool schema. No returned code or tools executed. Two samples, no throughput conclusions. |
| Headless Blender 5.2.1, isolated home | An unavailable endpoint led to NO_CONNECTION before setup. With a successful probe simulated, choosing local saved credentials but left the active factory in AUTH. A fresh request used `openai/gpt-4o-mini`. | Shader creation stubbed. The failed probe ran inside the network sandbox. Successful navigation test ran the timer callback directly. No visual or mouse testing. |
| Real Blender tool handlers on the factory scene | `scene_context` and `list_objects` returned True and a result dictionary with no status field. “Cancel render” included `render_async` but omitted `cancel_render`. | No scene edits or rendering. |
| Existing smoke scripts | 29/29 provider checks including mock HTTP, 25/25 history checks. | Local .tmp scripts, isolated homes and adjusted mock server port. These tests bypass the visible onboarding flow. |
| Client stream replay | Reproduced lost final text, silent empty replies, truncation reported as success and premature completion during tool execution. | Synthetic bytes through the actual client with tool scheduling intercepted. See fixtures below. |

No end-to-end chat through the interactive overlay was verified. The local server can supply the basic protocol. That leaves actual Blender task quality, long context, vision and other runtimes to test separately.

## P0 · Make the first session dependable

### 1. Fix the screen that appears stuck

`UIManager.__init__` creates its own ImprovedUIFactory. The bottom of `ui/advanced/ui_factory.py` creates a second instance. In `views/auth_view.py`, `_handle_use_local_server` updates that second instance. In my test the visible owner remained in AUTH while the other factory was already in MAIN. This also explains why looking for an exception may reveal nothing.

Use the view's existing navigation callback, as the key flow does. Remove the extra factory and route Settings refresh through its owner. Run probes in a worker, deliver results to the active view on the Blender thread and ignore outdated responses. Startup currently probes synchronously with a five-second timeout before checking whether any profile is saved. Always make setup, history and settings reachable. Replace the retry-only screen with a connection notice containing **Retry** and **Edit connection**.

Test by starting with no configuration and no server, entering a different URL, starting that server and completing setup without restarting Blender. Repeat with a reachable server on first launch. Assert the active manager's view and the layout it receives.

### 2. Keep local and cloud profiles separate

`SettingsView._handle_provider_type_toggle` changes the type on the effective config and immediately writes it. Replaying that transformation with a dummy OpenRouter key preserved both the cloud URL and key under the local type. Changing the URL can then carry the old key to another host. The separate OpenRouter key form also calls a validator that uses the currently active endpoint. These are routing risks. I observed no evidence of an actual key disclosure.

Store the active profile ID separately from endpoint, model, key and generation parameters. Migrate existing settings once, keeping ambiguous keys with their original host. Never transfer a key across hosts automatically. Edit a draft and test that draft before applying it. Bind OpenRouter key validation to OpenRouter explicitly. The auth view currently treats a save attempt as verification and ignores its Boolean return. Pin the chosen profile and credentials for the entire turn, including tool follow-ups.

Disable the unconditional `kiln_last_request.json` dump in `api/enhanced_openrouter_client.py`. It contains messages and can include scene data and generated code. Remove raw tool arguments and prompt excerpts from normal logs. Provide opt-in diagnostics with model, timings, byte counts, status and redacted errors.

Test with two fake servers and distinct sentinel keys. Assert each server receives only its own credentials, including after a switch during a turn. Check no prompt, image or key appears in default diagnostics.

### 3. Make the selected model match the server

`ui/properties.py` uses the cloud default from `llm/models.py`. The manager sends that scene value directly. `operators/model_selector.py` starts fetching and immediately opens a popup that can display the stale ID. Its global cache and busy flag allow an old fetch to win after switching endpoints. Refresh and manual entry exist as operators but lack visible controls in the picker.

Use the last valid ID for this endpoint. If exactly one model is available, select it visibly. With multiple models, ask once. With zero, explain how to load one and offer manual entry for servers without discovery. Preserve exact spelling. Keep the draft prompt until validation succeeds. Key discovery by profile and fetch generation. Explicit Test and Refresh must bypass the GET cache in `api/optimized_client.py`.

Distinguish connection refused, authentication required, wrong path, invalid response, no models loaded and ready. The current local validator can accept 404 and keyless 401 as success. Offer an optional short chat probe and a separate harmless tool capability probe. Display unknown capability until actually tested.

### 4. Give each turn exactly one outcome

`api/enhanced_openrouter_client.py` reads 4096 bytes at a time. The two complete local streams measured 3488 and 3088 bytes. A blocking read can withhold all visible progress until EOF. Use incremental reads such as read1 with a line-based fallback, a fresh parser per response, and explicit response closure. Test with a server that sends one small event and delays the next. Assert the UI receives the first before the delay ends.

The client appends to two text buffers and finalizes using the older one. The EOF fallback bypasses the waiting-for-tools check. Replace both paths with one accumulator and one owner for terminal events.

| Replay input | Observed | Required |
| --- | --- | --- |
| “hello” and stop in one delta | Progress “hello”, completion empty | Complete once with “hello” |
| “hello” followed by a separate stop | Correct | Preserve this case |
| Only DONE | No completion or error | Recoverable empty-response error |
| “abc” then length limit | Successful completion | Preserve partial text and show truncation |
| “Looking up” then tool call then EOF | Completes before tool returns | Wait for results and final assistant answer |

Also test split UTF-8, CRLF, malformed JSON, an in-stream error, missing finish, and a server returning ordinary JSON. An interrupted response should offer Retry without replaying already executed edits.

## P1 · Reliable Blender actions

- **Separate Ask and Edit.** Even “2+2?” advertises execute, scene_context and list_objects. The system prompt in `llm/token_optimizer.py` urges direct execution. Start with text-only Ask for models lacking tools, optionally enable read-only scene inspection, and offer Edit explicitly. Enforce the allowed actions at dispatch. Never execute prose or fenced code automatically.
- **Give tools a consistent lifecycle.** The client sets status to requested while `UIManager._do_api_progress_update` looks for started or completed. The response bridge derives success from a dictionary field absent on successful queries. Use the handler's Boolean and emit ordered started/result events keyed by turn and call ID. Coalesce text redraws only. Generate missing call IDs once before scheduling and reuse them in messages, history and UI. Reject malformed arguments with a structured error instead of executing with empty defaults.
- **Make Stop effective.** The shared cancellation flag resets on the next send. Queued Blender timers and continuations lack a turn check. Capture a turn ID, chat, scene and cancellation token. Check them before every side effect and UI update. Close the active response on Stop. Explain when an already-running Blender operation must finish. Require review for destructive or arbitrary generated Python and provide a tested undo path for supported edits. The current path runs generated code on the main thread.
- **Expose the actions users need.** `LLMRequestBuilder._select_tools_for_prompt` cannot select cancel_render, get_render_result, list_active_renders or api_introspect. Make the registry the source for schema, handler, permissions and availability. Include job controls whenever a render is active. Put Cancel directly on the render job. Prefer small, typed operations for selection, transforms and materials. Verify the actual scene change before reporting success.
- **Budget the full request.** Tool schemas are missing from the usage calculation and the current prompt is counted in history and again as user input. Continuations append raw results, including possible base64 PNGs from `engine/tools.py`, and drop sampling limits. Preserve the original request options. Reserve output capacity, measure serialized tools, trim whole historical turns and bound results on every round. Keep images in the UI unless a vision-capable model receives a supported image part. Stop repeated identical failed calls early.
- **Improve scene grounding.** Include active object, mode, selected names and types, units and a small relevant summary. Refresh after edits. Include these fields in any context cache key. Retain complete assistant/tool exchanges in order. Save a turn once, including partial or cancelled status, instead of rebuilding it separately in success and error handlers.
- **Fix reload.** Headless unregister logged a missing `_cleanup_websocket_connection` in `UIManager.cleanup`. Use the current client cleanup and detach pending timers. Defer GPU setup until drawing so normal headless registration can be tested. Verify enable, disable and re-enable twice.

## Interaction design

Keep the current overlay for this iteration. Use one shared layout calculation for Settings creation and resize. Prioritize this flow before changing fonts or colors.

| Surface | Recommended experience |
| --- | --- |
| First run | Local selected. Editable endpoint with presets for this machine, Ollama, LM Studio and custom. Optional key under Advanced. Test the values shown, select a model and open chat. |
| Chat header | Compact model picker, connection state and Ask/Edit selector. Show full model ID and destination in the picker. Keep Refresh, Enter ID and Settings visible. |
| Conversation | A single assistant answer with collapsible activity rows. Show “Reading selection”, “Changed Cube material” or a specific failure. Keep implementation details collapsed. Preserve scroll position when reading earlier messages. |
| Composer | Keep drafts through errors. Show connecting, waiting for model, receiving text, running tool or stopped. Offer Stop, Retry or Edit connection as appropriate. Display elapsed time while waiting. |
| Result | Summarize actual changes and affected objects. Offer Select affected, Undo when supported and expandable code. Show render previews and job progress separately. |

## Delivery and release checks

1. Commit deterministic fixtures for navigation, profile isolation, discovery and the five stream cases. Move useful smoke tests out of ignored .tmp, use disposable homes and dynamic ports, and exclude tests from the add-on package.
2. Ship P0 as a single usable path. Verify offline startup, local selection, immediate streaming, Stop, restart, provider switching and no unexpected outbound requests in local mode.
3. Introduce a small turn controller between the HTTP worker and Blender UI. Let the controller own state and history, the main thread own Blender operations, and the views render events. Extract this incrementally from manager.py and the client.
4. Exercise a disposable scene through the actual UI. Ask which object is selected, make only that cube red, undo, cancel a queued edit, start and cancel a render, and reopen the file. Assert object and material state, one final answer per turn and no late edits.
5. Repeat with the current server, a second local runtime and a text-only model. Check narrow and wide overlays, UI scaling, keyboard navigation and long IDs. Record first visible text latency, successful tasks, tool retries, cancellation failures and largest request size. Publish installation and troubleshooting notes based on these results.
