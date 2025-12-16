# Phase 4: UI Features, Cleanup & Polish - Chainlit Migration

## Description
Complete the migration by moving auxiliary UI features to Chainlit and removing the legacy GPU-based UI code from the addon.

## Phase Goals
- [x] Implement Settings interface in Chainlit.
- [x] Implement Custom Instructions management.
- [x] Polish the UI theme to match Vibe4D branding.
- [x] Clean up the codebase (Remove `ui/advanced`).

## Detailed Tasks
- [x] **Settings Migration**
  - [x] Use `cl.ChatSettings` to expose:
    - [x] Model selection (GPT-4, Claude 3.5, etc.)
    - [x] System Prompt overrides
    - [x] Creativity/Temperature controls
  - [x] Persist settings in `~/.config/blender/vibe4d/` (or let Chainlit handle it if suitable).

- [x] **Custom Instructions**
  - [x] Add a way to edit/view custom instructions in Chainlit (e.g. via a specific command or settings panel).

- [x] **Addon Cleanup**
  - [x] Remove `ui/advanced/` directory (The custom GPU UI).
  - [x] Remove `operators/viewport_button.py` (or repurpose it to launch Chainlit).
  - [x] Update `__init__.py` to unregister old UI classes.
  - [x] Keep `operators/execution.py` and `engine/` as they are core logic.

- [x] **Launch Experience**
  - [x] Create a "Open AI Assistant" operator in Blender.
  - [x] Logic:
    1.  Check if Chainlit server is running.
    2.  If not, start it (subprocess).
    3.  Open default web browser to `localhost:8000`.

- [x] **Documentation**
  - [x] Update README with new architecture.
  - [x] Document how to install dependencies (Chainlit).

## Dependencies
- All previous phases.

## Acceptance Criteria
- [x] No traces of the old GPU UI in the viewport.
- [x] "Open Vibe4D" button launches the browser.
- [x] Settings can be changed in the web UI and affect the LLM.
- [x] Codebase is cleaner and lighter without the custom UI engine.

## Memory
- 

