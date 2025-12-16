# Chainlit UI Migration Todo List

## Description
This task involves migrating the Vibe4D Blender addon's user interface from a custom GPU-based implementation to a web-based UI using [Chainlit](https://docs.chainlit.io).

The goal is to leverage Chainlit's robust conversational UI features (markdown support, history, element rendering) while maintaining deep integration with Blender.

**Architecture Strategy:**
Since Chainlit runs as a standalone process/server, we need a communication bridge:
1.  **Blender Side**: An HTTP/WebSocket server (or client) running inside Blender to expose `bpy` functionality and handle tool execution.
2.  **Chainlit Side**: The main application interface that communicates with the Blender instance to send user prompts and receive context/tool outputs.

This migration will replace the existing `ui/advanced/` system.

- **CRITICAL: Mark items complete with checkbox when completed. NEVER REMOVE COMPLETED TASKS.**
- **CRITICAL: Update this todo regularly as tasks and subtasks are completed to insure the projects current state is accurately reflected in this file.**

## Phase Overview
- [ ] **Phase 1: Architecture & Communication Bridge** - Establish bidirectional communication between Blender and a standalone Chainlit process.
- [ ] **Phase 2: LLM & Chat Logic Port** - Migrate LLM interaction and basic chat functionality to the Chainlit backend.
- [ ] **Phase 3: Tools & Context Integration** - Ensure all existing AI tools (execute, viewport, inspection) function correctly through the bridge.
- [ ] **Phase 4: UI Features, Cleanup & Polish** - Port remaining UI features (settings, history) and remove the legacy GPU UI.

## Phase 1: Architecture & Communication Bridge
- [x] Design communication protocol (likely WebSocket or REST)
- [x] Implement Blender-side server/listener
- [x] Implement Chainlit-side client/connector
- [x] Verify basic command execution (Hello World from Chainlit to Blender)

## Phase 2: LLM & Chat Logic Port
- [x] Set up Chainlit application structure
- [x] Migrate OpenRouter client integration to Chainlit
- [x] Implement streaming response handling in Chainlit
- [x] Connect Chainlit user input to Blender context gathering

## Phase 3: Tools & Context Integration
- [x] Port `scene_context`, `list_objects`, etc. to return data serializable for Chainlit
- [x] Implement `execute` tool handling via the bridge
- [x] Implement `viewport` tool (sending images to Chainlit UI)
- [x] Verify async render callbacks integration

## Phase 4: UI Features, Cleanup & Polish
- [x] Port Settings (API keys, Model selection) to Chainlit (using Chainlit Chat Settings)
- [x] Port Custom Instructions management
- [x] Implement startup mechanism (Launch Chainlit from Blender button)
- [x] Remove `ui/advanced/` (Legacy GPU UI) code
- [x] Update documentation and build scripts (packaging Chainlit dependency)

## Memory
- Decided to use Chainlit to offload UI complexity and gain modern chat features.
- Architecture requires IPC since Blender Python is embedded and Chainlit is a standalone framework.

