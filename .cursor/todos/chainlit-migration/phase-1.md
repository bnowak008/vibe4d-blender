# Phase 1: Architecture & Communication Bridge - Chainlit Migration

## Description
Establish a robust communication channel between the Blender process and the external Chainlit application. This is the foundation for the migration. We need a way for Chainlit to send commands (Python code, tool calls) to Blender and for Blender to return results (text, images, JSON).

## Phase Goals
- [x] Define the Inter-Process Communication (IPC) strategy (WebSocket recommended).
- [x] Create a Blender Operator/Modal that runs the IPC server/client loop without freezing the UI.
- [x] Create the Chainlit application skeleton.
- [x] Verify bidirectional communication: Chainlit -> Blender (Command), Blender -> Chainlit (Result).

## Detailed Tasks
- [x] **Dependency Management**
  - [x] Verify if `chainlit` can be installed in the user's environment or bundled.
  - [x] Determine how to run the Chainlit server (subprocess from Blender vs. manual start).
  - [x] Add `chainlit` to requirements/build process if needed (or document external install).

- [x] **Blender-side IPC Implementation**
  - [x] Create `api/bridge.py` (or similar) to handle incoming requests.
  - [x] Implement a WebSocket server (or client connecting to Chainlit) inside Blender.
    - *Note: Running a server inside Blender can be tricky with the main loop. `asyncio` loop integration with Blender is required.*
  - [x] Implement a message dispatcher (Route: `ping` -> `pong`, `exec` -> `run_code`).

- [x] **Chainlit-side IPC Implementation**
  - [x] Initialize standard Chainlit app (`app.py`).
  - [x] Create a client module in Chainlit to connect to Blender.
  - [x] Implement connection health checks (Show "Blender Disconnected" if link is down).

- [x] **Proof of Concept**
  - [x] Create a "Hello Blender" command in Chainlit.
  - [x] Blender receives command, prints to console, and returns "Hello from Blender {version}".
  - [x] Chainlit displays the response.

## Dependencies
- Existing `packages/websocket/` might be useful, or standard `asyncio` in Python 3.10+.
- Blender 4.4+ Python environment.

## Acceptance Criteria
- [x] Chainlit app starts successfully.
- [x] Blender addon starts successfully and establishes connection.
- [x] Can send a string from Chainlit to Blender and get a response back.
- [x] Non-blocking: Blender UI remains responsive while connected.

## Memory
- Implemented HTTP-based bridge server (can be upgraded to WebSocket later)
- Bridge server runs in background thread, uses bpy.app.timers for main-thread operations
- Chainlit app created in `chainlit_app/` directory with basic client
- Operators created: `vibe4d.start_bridge` and `vibe4d.stop_bridge`
- Commands implemented: ping, hello, exec, tool_call

