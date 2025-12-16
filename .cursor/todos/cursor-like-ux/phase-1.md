# Phase 1: Foundation & Rendering System - Cursor-like UX

## Description
This phase establishes the architectural foundation for the new UI. We need to move away from treating chat messages as simple text strings (with occasional markdown) and towards a structured "Block" system. This will allow us to render "Thinking" process, "Tool Calls" (Actions), and "Results" as distinct, interactive components within the chat stream.

## Phase Goals
- [x] Decouple message rendering from `MainView` logic.
- [x] Create a `Block` rendering system (Text, Code, Tool, Thinking).
- [x] Update the Theme system to support the new UI elements.

## Detailed Tasks
- [x] **Analyze & Plan Component Hierarchy**
  - [x] Review `ui/advanced/components/` to see what can be reused (ScrollView, Label).
  - [x] Design the interface for `MessageBlock` base class.
- [x] **Refactor `MainView._add_message_to_ui`**
  - [x] Create `ui/advanced/message_renderer.py`.
  - [x] Move message parsing logic (detecting text vs tool calls) into this renderer.
  - [x] Instead of creating one big `MarkdownMessage`, split the message into a list of `BlockComponent`s.
- [x] **Create Base Block Components**
  - [x] `BlockContainer` (vertical stack of blocks).
  - [x] `TextBlock` (standard markdown text).
  - [x] `CodeBlock` (existing, but maybe wrapped).
  - [x] `CollapsibleBlock` (header + content, for future Thinking/Tools).
- [x] **Update Theme System**
  - [x] Add semantic colors: `ThinkingBackground`, `ThinkingText`, `ActionBackground`, `ActionBorder`.
  - [x] Update `ui/advanced/theme.py` and `unified_styles.py`.

## Dependencies
- Existing `ui` framework.

## Acceptance Criteria
- [x] Chat still works (messages appear).
- [x] Codebase is ready for "Thinking" and "Tool" components (classes exist, even if empty).
- [x] `MainView` code is cleaner and delegates rendering to `MessageRenderer`.

## Memory
- 

