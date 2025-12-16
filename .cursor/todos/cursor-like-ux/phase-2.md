# Phase 2: Thoughts & Actions Visibility - Cursor-like UX

## Description
This is the core "Cursor-like" feature. We want to expose the "Brain" of the AI. Instead of hiding the raw tool calls or "thinking" process, we render them as beautiful, collapsible UI blocks. This builds trust and gives the user insight into what the AI is doing.

## Phase Goals
- [x] Implement "Thinking" blocks.
- [x] Implement "Action" (Tool Call) blocks.
- [x] Streaming support for thoughts and actions.

## Detailed Tasks
- [x] **Thinking Block**
  - [x] Create `ThinkingComponent` in `ui/advanced/components/`.
    - [x] Default state: Collapsed (or Expanded if streaming).
    - [x] Header: "Thinking..." with a spinner/icon.
    - [x] Content: The raw thinking text.
  - [x] Update `OpenRouterClient` to parse `<thinking>...</thinking>` tags (if model uses them) or `reasoning` field.
  - [x] Ensure "thinking" updates stream into the UI in real-time.
- [x] **Action Block (Tool Calls)**
  - [x] Create `ToolCallComponent` in `ui/advanced/components/`.
    - [x] Header: "Used tool: [Tool Name]" (e.g., "Executed Python Code").
    - [x] Content: The arguments (e.g., the code snippet).
    - [x] Result: The output from the tool.
  - [x] Update `MainView` / `MessageRenderer` to use `ToolCallComponent` for `role="tool"` or `tool_calls` messages.
  - [x] **Crucial:** Remove the logic in `MainView._convert_tool_message_to_block_format` that hides/simplifies tool output. We want the raw output (formatted nicely).
- [x] **Streaming Updates**
  - [x] Ensure that when a tool is *called* (but not finished), the UI shows a "Running..." state.
  - [x] When finished, update the block to "Completed" (green) or "Failed" (red).

## Dependencies
- Phase 1 (Block Rendering System).

## Acceptance Criteria
- [x] "Thinking" process is visible and collapsible.
- [x] Tool calls are visible as blocks, showing code/args.
- [x] Tool results are attached to the call, not floating as separate text.
- [x] Streaming feels responsive.

## Memory
- 

