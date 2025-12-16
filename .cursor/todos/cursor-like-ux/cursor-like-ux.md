# Cursor-like UI/UX Overhaul Todo List

## Description
This project aims to transform the Vibe4D addon's UI/UX to resemble the polished, transparent, and interactive experience of Cursor.
The goal is to make the AI's "brain" visible (thoughts and actions), allow for non-linear chat history (branching/reverting), and clean up the settings interface.

**Key Objectives:**
1.  **Transparent AI Process:** deeply integrate "Thoughts" (reasoning) and "Actions" (tool calls) into the chat stream as distinct, interactive UI elements.
2.  **Interactive History:** Allow users to click on previous messages to "revert" the state to that point, enabling conversation branching.
3.  **Modern Settings:** Redesign the settings panel to be clean, organized, and visually consistent with the new UI.
4.  **Visual Polish:** Adopt a sleek, modern aesthetic similar to Cursor/VS Code's modern AI interfaces.

**CRITICAL:** Mark items complete with checkbox `[x]` when completed. NEVER REMOVE COMPLETED TASKS.
**CRITICAL:** Update this todo regularly as tasks and subtasks are completed to ensure the project's current state is accurately reflected.

## Phase Overview
- [x] **Phase 1: Foundation & Rendering System** - Refactor `MainView` to support complex, component-based message rendering (blocks vs. just text).
- [x] **Phase 2: Thoughts & Actions Visibility** - Implement the UI for "Thinking" blocks and "Tool/Action" blocks. Update API client to expose these.
- [x] **Phase 3: Interactive History (Branching)** - Implement "Revert to here" functionality and history state management.
- [x] **Phase 4: Settings Panel Redesign** - Complete overhaul of the settings UI.
- [x] **Phase 5: Polish & UX Refinements** - Animations, syntax highlighting improvements, and final polish.

## Phase 1: Foundation & Rendering System
- [x] **Refactor Message Rendering Pipeline**
  - [x] Create a `MessageRenderer` class to handle different message types (User, Assistant, Tool, System).
  - [x] Deprecate the simple "text-only" rendering for tool outputs.
  - [x] Implement a flexible "Block" system for chat content (Text Block, Code Block, Tool Block, Thinking Block).
- [x] **Theme System Updates**
  - [x] Add specific theme colors for "Thinking" state (subtle gray/blue), "Action" state (purple/amber), and "Error" state.
  - [x] Ensure theme consistency with Blender's active theme while aiming for the "Cursor" look.

## Phase 2: Thoughts & Actions Visibility
- [ ] **Implement "Thinking" Block**
  - [ ] Create `ThinkingComponent` (collapsible, shows "Thinking..." header).
  - [ ] Parse `<thinking>` tags or `reasoning` fields from LLM response in `OpenRouterClient`.
  - [ ] Stream "thinking" content into the UI in real-time.
- [ ] **Implement "Action" (Tool) Block**
  - [ ] Create `ToolCallComponent` (shows tool name, collapsible args/code).
  - [ ] Display `execute` tool calls as code blocks with a "Running..." status.
  - [ ] Show tool outputs (success/error) directly attached to the tool call block.
  - [ ] Stop hiding/simplifying tool calls in `MainView`; expose the raw action.

## Phase 3: Interactive History (Branching)
- [ ] **Message State Management**
  - [ ] Add "Hover" state to message blocks.
  - [ ] Add "Revert/Edit" button to user messages.
- [ ] **Branching Logic**
  - [ ] Implement `history_manager.truncate_history(chat_id, message_index)` to delete all messages after a specific point.
  - [ ] Ensure "unsent text" is handled correctly when reverting.
  - [ ] (Optional) Store "branches" if we want to support switching back (advanced). For now, simple truncation is fine.
- [ ] **UI Integration**
  - [ ] "Revert to this state" action in the UI.
  - [ ] Visual indication that history has been truncated/reverted.

## Phase 4: Settings Panel Redesign
- [ ] **Settings Architecture**
  - [ ] Create `SettingsLayoutManager` to handle sections (General, API, System).
  - [ ] Move settings logic out of the massive `SettingsView` class into smaller components.
- [ ] **New UI Components**
  - [ ] `SettingsSection` (collapsible group).
  - [ ] `ToggleSwitch` (modern iOS/Cursor style).
  - [ ] `ModernTextInput` (cleaner borders, better focus state).
- [ ] **Implementation**
  - [ ] Rebuild `SettingsView` using the new components.
  - [ ] Group "API Keys", "Model Selection", and "Instructions" logically.
  - [ ] Add "About/Links" as a footer section.

## Phase 5: Polish & UX Refinements
- [x] **Animations**
  - [x] Smooth expand/collapse for Thinking/Action blocks.
  - [x] Smooth scroll when new messages arrive.
- [x] **Syntax Highlighting**
  - [x] Improve code block rendering (if possible within GPU limitations).
- [x] **Onboarding**
  - [x] "Welcome" empty state that looks more inviting (like Cursor's empty state).
  - [x] Tooltips for new UI elements.

## Memory
- Architecture decision: Moving away from "Chat = List of Strings" to "Chat = List of UI Blocks".
- Challenge: Blender's GPU drawing is immediate mode; ensuring performant scrolling with complex blocks will require efficient layout caching.

