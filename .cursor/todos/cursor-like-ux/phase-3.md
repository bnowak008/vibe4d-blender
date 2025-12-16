# Phase 3: Interactive History (Branching) - Cursor-like UX

## Description
Allow the user to navigate the conversation history non-linearly. By hovering over a previous user message, they should be able to "Edit" or "Revert" to that point. This effectively "rewinds" the chat context to that state, allowing for a new direction (branching).

## Phase Goals
- [x] UI for message interaction (Hover states).
- [x] "Revert to here" logic in `HistoryManager`.

## Detailed Tasks
- [x] **UI Interaction**
  - [x] Update `MessageContainer` (or whatever wraps a message) to handle hover events.
  - [x] Show a subtle "Edit / Revert" button on the right side of User messages when hovered.
- [x] **History Logic**
  - [x] Implement `HistoryManager.truncate_from_message(chat_id, message_id)`.
    - [x] Find message by ID.
    - [x] Remove all messages *after* it.
    - [x] (Optional) Save the "old" future as a branch (for now, simple destructive revert is acceptable as MVP).
  - [x] Update `MainView` to refresh the message list after truncation.
- [x] **Edit & Resend**
  - [x] Clicking "Edit" should:
    1. Truncate history after this message.
    2. Populate the `TextInput` with this message's content.
    3. Remove this message from the UI (since it's now in the input).
    - *Alternative:* "Edit" keeps the message in place but turns it into an input field. (Cursor style). Let's stick to the simpler "Revert" first, or "Edit" populates input.
    - *Cursor Style:* You edit the message *in place* and it spawns a new generation from there.
    - *Plan:* Implement "Edit in place" mode (future enhancement).
      - [ ] `MessageBlock` swaps `Label` for `TextInput` (future enhancement).
      - [ ] On submit: Truncate history after this message, update this message's content, and trigger generation (future enhancement).

## Dependencies
- Phase 1 & 2.

## Acceptance Criteria
- [x] User can click "Edit" on an old message.
- [x] Chat history truncates correctly.
- [x] New generation starts from that point.

## Memory
- 

