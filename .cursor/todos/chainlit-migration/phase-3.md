# Phase 3: Tools & Context Integration - Chainlit Migration

## Description
Enable the AI to actually *manipulate* Blender and *see* the viewport. This involves exposing the existing toolset via the IPC bridge and handling special data types like images.

## Phase Goals
- [x] Expose all `engine/tools.py` functionality via IPC.
- [x] Implement Tool Calling handling in Chainlit (OpenAI Function Calling).
- [x] Handle binary data transfer (Viewport screenshots).
- [x] Ensure `exec()` safety and feedback loops.

## Detailed Tasks
- [x] **Tool Definition Porting**
  - [x] Port tool definitions (JSON schemas) from `llm/request_builder.py` to Chainlit tool config.
  - [x] Ensure tool descriptions match exactly to maintain performance.

- [x] **Generic Tool Executor**
  - [x] Create a `run_tool` IPC message type.
  - [x] Blender side: Map `run_tool(name, args)` to `engine.tools.ToolsManager`.
  - [x] Handle async tools (renders) if possible, or block for simple ones.

- [x] **Specific Tool Handling**
  - [x] **`execute`**: Pass code string, return stdout/stderr.
  - [x] **`viewport`**:
    - [x] Blender captures image to memory/temp file.
    - [x] Encodes as base64 or serves via local HTTP.
    - [x] Chainlit receives image and displays it using `cl.Image`.
  - [x] **`render_async`**: Setup a callback mechanism where Blender pushes a "Render Complete" message to Chainlit when done.

- [x] **Tool Call Loop**
  - [x] Update Chainlit `@cl.on_message` to handle `tool_calls` from LLM.
  - [x] Execute tool (via IPC to Blender).
  - [x] Send tool output back to LLM.
  - [x] Stream final response.

## Dependencies
- Phase 2 (LLM loop) must be working.

## Acceptance Criteria
- [x] AI can execute Python code in Blender.
- [x] AI can "see" the viewport (Chainlit displays the screenshot).
- [x] AI can render the scene and show the result.
- [x] Complex multi-step instructions work (e.g. "Create a cube and move it up").

## Memory
- Handling images might require efficient encoding if the screenshot is large.

## Implementation Summary
- All tools from `engine/tools.py` are exposed via the IPC bridge (`tool_call` command)
- Chainlit app implements full OpenAI Function Calling with tool call loop
- Image handling: `viewport` and `see_render` tools return base64 data URIs which are decoded and displayed using `cl.Image` in Chainlit
- Tool definitions match exactly between `llm/request_builder.py` and `chainlit_app/app.py`
- The tool call loop supports multiple iterations (up to 10) for multi-step tool usage
- All context tools (`scene_context`, `list_objects`, `get_object`, `list_materials`, `get_material`, `scene_hierarchy`, `find_related`) work via IPC
- Execute tool properly handles code execution with safety checks via `CodeExecutor`

