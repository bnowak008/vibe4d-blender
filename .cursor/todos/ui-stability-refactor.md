# UI Stability & Refactoring Todo List

## Description
This file tracks the comprehensive refactoring of the Vibe4D UI system to ensure stability, correct scrolling behavior, and proper component architecture. The goal is to eliminate layout glitches, fix the import crash, and implement a robust scrolling mechanism that doesn't rely on mutating component state during render.

**CRITICAL:** Mark items complete with checkbox `[x]` when completed. NEVER REMOVE COMPLETED TASKS.

## Phase 1: Critical Fixes
- [x] **Fix Import Error in MainView**
  - [x] Correct the relative import in `ui/advanced/views/main_view.py` line 1293.
  - [x] Change `from .components.button import Button` to `from ..components.button import Button`.
  - [x] Verify `Container` import (line 1294) is also correct (likely needs `..components.container`).
- [x] **Fix Layout Manager / ScrollView Conflict**
  - [x] Verify `MainView._update_all_layouts` does not fight with `ScrollView` internal layout.
  - [x] Ensure `message_scrollview.children` have their "logical" positions (relative to scroll content top/bottom) preserved, distinct from their "screen" positions.

## Phase 2: Scroll Architecture Refactor
- [x] **Implement Matrix-Based Scrolling**
  - [x] Remove state mutation (changing `child.bounds`) inside `ScrollView.render()`.
  - [x] Use `gpu.matrix.translate()` (or equivalent in the renderer abstraction) to apply scroll offsets.
  - [x] This ensures children render at the correct screen location without physically moving their logical bounds, preventing layout thrashing and "stuck" text.
- [x] **Update Event Handling for Matrix Scrolling**
  - [x] Ensure `ScrollView.handle_event` correctly transforms mouse coordinates *back* into content space before passing to children.
  - [x] Mouse (Screen) -> Mouse (Content) = Mouse (Screen) - Bounds.xy + Scroll.xy.

## Phase 3: Component & Layout Robustness
- [x] **Refactor MarkdownMessageComponent Layout**
  - [x] Ensure `MarkdownMessageComponent` does not cache absolute screen positions that persist across scroll updates.
  - [x] Verify `_store_text_position` uses relative coordinates or is updated on every render frame if necessary (or optimized to use relative).
- [x] **Standardize BlockContainer Behavior**
  - [x] Ensure `BlockContainer` propagates size/position changes to children reliably.
  - [x] Check if `_position_blocks` needs to be called explicitly during layout updates vs render.
- [x] **Bubble Positioning & Sizing**
  - [x] Implement consistent max-width for chat bubbles (e.g., 85% of viewport).
  - [x] Fix padding inconsistencies between User and Assistant messages.
  - [x] Ensure "Thinking" blocks align correctly with the assistant message group.

## Phase 4: Visual Polish (Cursor-like UX)
- [ ] **Styling Updates**
  - [ ] Refine borders and corner radii to match Cursor's aesthetic.
  - [ ] Improve typography spacing in Markdown components.
- [ ] **Interaction Polish**
  - [ ] Test hover states on buttons inside scrolled content (requires correct event coordinate transform).
  - [ ] Test selection of text inside scrolled content.

## Memory
- **Issue**: Modifying `child.bounds` inside `render()` caused visual disconnects because complex components (like `BlockContainer`) only update their internal children's positions when `set_position` is explicitly called, but calling `set_position` inside `render` can trigger layout cycles or be reverted too quickly/incorrectly.
- **Decision**: Moving to matrix-based translation for scrolling is standard practice in game/GPU UIs and avoids modifying the logical state of the UI graph for purely visual offsets.
- **Import Error**: Relative imports in Python are strictly based on the current file's location. `views` is a sibling of `components` (inside `advanced`), so `..components` is required.

