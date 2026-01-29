# Phase 4 Implementation Guide

## Message Revert Functionality (Phase 4.1)

### Current Infrastructure
- ✅ `history_manager.truncate_from_message(context, message_id)` - Removes all messages after target
- ✅ `history_manager.count_messages_after()` - Shows count of messages to be removed (NEW)
- ✅ `history_manager.get_message_by_id()` - Retrieves message by ID
- ✅ All messages have unique `message_id` attributes

### Implementation Steps Needed
1. **Add right-click handler to MessageComponent** (`ui/advanced/components/message.py`):
   - Detect right-click or long-press on user messages
   - Show context menu with "Revert to here" option

2. **Create RevertConfirmationDialog** (`ui/advanced/components/`):
   - Show number of messages that will be removed
   - Warn about losing AI responses
   - Confirm/Cancel buttons

3. **Add revert handler in UIManager** (`ui/advanced/manager.py`):
   ```python
   def _handle_message_revert(self, message_id):
       """Revert to a specific message in chat history."""
       context = bpy.context
       count = history_manager.count_messages_after(context, message_id)
       # Show confirmation dialog
       # On confirm:
       # - Call history_manager.truncate_from_message(context, message_id)
       # - Clear message_scrollview children
       # - Clear generation state
       # - Refresh UI
   ```

4. **Cancel generation on revert**:
   - Stop any in-progress API calls
   - Reset `_is_generating = False`
   - Clear `_current_ai_component`
   - Reset throttling counters

### MessageComponent Enhancement Needed
File: `ui/advanced/components/message.py`
- Add `on_right_click` callback
- Add `message_id` attribute to track which message to revert to
- Add hover indicator showing message has revert option

### Data Flow
1. User right-clicks message
2. Context menu appears with "Revert" option
3. Dialog shows "This will remove 5 messages"
4. User confirms
5. `truncate_from_message()` removes messages
6. UI refreshes
7. Generation stopped if in progress

### Similar Patterns in Codebase
- Tool status blocks use `.add_markdown_message_to_scrollview()`
- Generation stop uses `_handle_api_complete()` reset pattern
- Scrollview children clearing: `message_scrollview.children.clear()`
