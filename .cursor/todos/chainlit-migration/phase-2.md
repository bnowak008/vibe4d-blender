# Phase 2: LLM & Chat Logic Port - Chainlit Migration

## Description
Migrate the core conversational logic from the Blender addon to the Chainlit application. Chainlit will become the orchestrator of the LLM interaction, managing session history, prompt construction, and API calls.

## Phase Goals
- [x] Port OpenRouter integration to Chainlit.
- [x] Implement the main Chat Loop in Chainlit (`@cl.on_message`).
- [x] Migrate System Prompt and Context gathering logic.

## Detailed Tasks
- [x] **OpenRouter Integration**
  - [x] Port `api/openrouter_client.py` logic to Chainlit (or use standard OpenAI client if compatible).
  - [x] Ensure API Key handling works (env var or UI setting in Chainlit).
  - [x] Implement streaming response support in Chainlit UI.

- [x] **Context Gathering**
  - [x] Define a `get_context` message type in the IPC bridge.
  - [x] Update Blender side to gather `scene_context` upon request.
  - [x] Chainlit requests context *before* sending user message to LLM.
  - [x] Inject Blender context into the System Prompt.

- [x] **Chat Logic Implementation**
  - [x] Implement `@cl.on_chat_start`: Initialize session, check Blender connection.
  - [x] Implement `@cl.on_message`:
    1.  Get user input.
    2.  Fetch Blender context (optional/periodic).
    3.  Call LLM with history + context.
    4.  Stream response to UI.
  - [x] Handle disconnected state gracefully.

## Dependencies
- Phase 1 (Communication Bridge) must be working.

## Acceptance Criteria
- [x] Can chat with the AI in Chainlit.
- [x] AI knows about the current Blender scene (e.g., "What objects are in the scene?").
- [x] Responses stream in real-time.
- [x] Chat history is preserved within the session.

## Memory
- Chainlit has built-in history management, so we might retire `utils/history_manager.py` or adapt it for persistent storage across sessions if needed.

