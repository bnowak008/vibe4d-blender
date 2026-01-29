# Chat & UX Improvements Todo List

## Description
This todo tracks improvements to the Vibe4D chat interface, streaming experience, state management, and error handling. The goal is to provide a polished, Cursor-like user experience where users always know what the AI is doing and can interact with conversation history.

### Key Objectives
- **Streaming Visibility**: Always show what the model is doing (thinking, processing, tool calls)
- **State Consistency**: Fix UI state bugs (model selection, chat switching)
- **Error Recovery**: Implement automatic retry for recoverable errors
- **Chat History**: Enable message editing and conversation revert functionality
- **Clean Conversations**: Fix chat context bleeding between sessions

### Related Files
- `ui/advanced/manager.py` - Main UI orchestration and API progress handling
- `ui/advanced/views/main_view.py` - Chat view and message display
- `api/enhanced_openrouter_client.py` - Streaming and thinking content capture
- `operators/model_selector.py` - Model selection operator
- `utils/error_recovery.py` - Error recovery system (not integrated)
- `utils/history_manager.py` - Chat history and message management
- `llm/request_builder.py` - Request building and history retrieval

---

## Phase 1: Critical Bug Fixes (High Priority)

### 1.1 Model Selection State Bug
- [ ] Fix incorrect attribute reference in `operators/model_selector.py`
  - [ ] Change `ui_manager.ui_factory` to `ui_manager.factory` (line 111)
  - [ ] Add null check for `ui_manager.factory`
  - [ ] Test model selection updates button immediately without tab switch
- [ ] Add reactive update mechanism to model button in `main_view.py`
  - [ ] Ensure `_update_model_button_text()` is called after model changes
  - [ ] Force UI redraw after model property update

### 1.2 Chat Context Bleeding Between Sessions
- [ ] Debug chat_id flow when creating new chats
  - [ ] Add logging to `create_new_chat()` to trace ID assignment
  - [ ] Verify `vibe4d_current_chat_id` is properly set before API calls
- [ ] Ensure clean state on new chat creation
  - [ ] Verify text input is cleared in `_handle_add_click()`
  - [ ] Check that `get_chat_messages()` only returns current chat messages
- [ ] Review `request_builder.py` history retrieval
  - [ ] Confirm `_get_chat_messages_from_history()` uses correct chat_id
  - [ ] Add guard to prevent empty or wrong chat_id usage
- [ ] Test new chat isolation
  - [ ] Start new chat, verify no previous messages appear
  - [ ] Verify AI doesn't reference previous conversation topics

---

## Phase 2: Streaming & Thinking Indicators (High Priority)

### 2.1 Processing/Thinking Indicator
- [ ] Add visual "Thinking..." indicator when generation starts
  - [ ] Show indicator in `_handle_send()` after creating AI component
  - [ ] Use animated dots or pulsing effect
  - [ ] Hide indicator when first content arrives
- [ ] Create `ThinkingIndicator` component
  - [ ] Implement in `ui/advanced/components/`
  - [ ] Support animation via timer callback
  - [ ] Match theme styling

### 2.2 Display Thinking Content
- [ ] Surface `response.thinking_content` to UI
  - [ ] Check for thinking content in `_do_api_progress_update()`
  - [ ] Display in collapsible section or dimmed text above response
- [ ] Handle `<thinking>` tags in streamed content
  - [ ] Parse and extract thinking blocks
  - [ ] Render separately from main response
- [ ] Handle `reasoning` field from API response
  - [ ] Already captured in `enhanced_openrouter_client.py` lines 403-407
  - [ ] Pass through to UI display

### 2.3 Tool Call Status Improvements
- [x] Show tool status immediately when API indicates tool use
  - [x] Reduce delay between tool call detection and status block creation
  - [x] Show descriptive action in progress (e.g., "🔄 **Writing code**...")
- [x] Improve tool status transitions
  - [x] Use icons: ✓ for success, ❌ for failure, 🔄 for in-progress
  - [x] Show tool name and action in status messages
  - [x] Smooth completion messages with clear success/failure indication

---

## Phase 3: Error Recovery Integration (Medium Priority)

### 3.1 Integrate Error Recovery System
- [x] Wire up automatic retry for recoverable errors
  - [x] Detect network timeouts, connection errors → retry with exponential backoff
  - [x] Detect rate limits (429) → retry after 30 seconds
  - [x] Detect server errors (500/502/503) → retry after 5 seconds
  - [x] Track retry attempts per request (max 3)
- [x] Show retry progress to user
  - [x] Display "⚡ **Retrying** (attempt 2/3) after Xs..." message
  - [x] Schedule retry using exponential backoff (1s, 2s, 4s)
- [x] Reset retry counter on successful completion
  - [x] Clear retry count and stored prompt on API success
  - [x] Enable automatic retry for next request if needed

### 3.2 Tool Execution Error Recovery
- [ ] Auto-retry failed tool calls (max 3 attempts)
  - [ ] Use `tool_execution_error` recovery strategy
  - [ ] Track attempt count per tool call
  - [ ] Show "Retrying (attempt 2/3)..." indicator to user
  - [ ] Implement exponential backoff between retries
- [ ] Send error context to AI for self-correction
  - [ ] If tool fails, include error message in next API call
  - [ ] Let AI analyze the error and modify code
  - [ ] Pass previous attempt details to help AI understand the issue
- [ ] After 3 failed attempts, explain issue to user
  - [ ] Stop automatic retries after 3 attempts
  - [ ] Generate user-friendly explanation of the error
  - [ ] Include specific error message and what was attempted
  - [ ] Suggest manual actions user can take (e.g., check object exists, verify permissions)
  - [ ] Offer option to report issue or try different approach

### 3.3 User-Facing Error Explanation System
- [ ] Create error explanation templates by category
  - [ ] Network errors: "Unable to connect after 3 attempts. Check your internet connection and try again."
  - [ ] Auth errors: "API key is invalid or expired. Go to Settings to update your OpenRouter API key."
  - [ ] Rate limits: "Rate limit reached. Wait X seconds before trying again, or upgrade your plan."
  - [ ] Tool errors: "The code failed to execute after 3 attempts. Error: [specific message]. Try rephrasing your request."
  - [ ] Server errors: "OpenRouter service is temporarily unavailable. Please try again in a few minutes."
- [ ] Include actionable guidance in error output
  - [ ] What went wrong (in plain language)
  - [ ] What was attempted (e.g., "Tried 3 times with increasing delays")
  - [ ] What the user can do (specific next steps)
  - [ ] Link to relevant settings or documentation if applicable
- [ ] Add manual retry option after explanation
  - [ ] "Try Again" button that resets attempt counter
  - [ ] Option to modify request before retrying

---

## Phase 4: Chat History Features (Medium Priority)

### 4.1 Message Revert Functionality
- [ ] Add "Revert to here" action on user messages
  - [ ] Use existing `truncate_from_message()` function
  - [ ] Add context menu or button to message components
- [ ] Implement revert confirmation dialog
  - [ ] Show number of messages that will be removed
  - [ ] Warn about losing AI responses
- [ ] Clear generation state on revert
  - [ ] Cancel any in-progress generation
  - [ ] Reset UI to ready state

### 4.2 Message Editing
- [x] Add edit functionality to user messages
  - [x] Method to store edited messages in history
  - [x] Update message content via `update_message_content()`
- [x] Handle edit marking
  - [x] Show "(edited)" label on modified messages
  - [x] Store edit metadata in message

### 4.3 Scene State Snapshots (Advanced)
- [ ] Research Blender scene state serialization
  - [ ] Investigate `bpy.ops.wm.save_as_mainfile()` for temp saves
  - [ ] Consider selective object state capture
- [ ] Implement snapshot before tool execution
  - [ ] Save minimal state needed for revert
  - [ ] Store in temporary location with chat message reference
- [ ] Add "Revert Scene" option tied to message revert
  - [ ] Restore scene state when reverting chat
  - [ ] Handle missing/corrupted snapshots gracefully

---

## Phase 5: Polish & Performance (Low Priority)

### 5.1 Streaming Performance
- [ ] Review throttling in `_handle_api_progress()`
  - [ ] Current: 30 FPS target, consider adaptive rate
  - [ ] Reduce updates when content is flowing smoothly
- [ ] Optimize markdown rendering during stream
  - [ ] Batch updates to reduce re-renders
  - [ ] Consider incremental markdown parsing

### 5.2 State Persistence
- [ ] Improve UI state recovery after Blender restart
  - [ ] Restore current chat view
  - [ ] Restore scroll position in chat
- [ ] Handle scene switching properly
  - [ ] Clear chat state when switching scenes
  - [ ] Load correct chat for each scene

### 5.3 Accessibility Improvements
- [ ] Add keyboard shortcuts for common actions
  - [ ] New chat: Ctrl+Shift+N
  - [ ] Stop generation: Escape
  - [ ] Focus input: Ctrl+L
- [ ] Improve screen reader support
  - [ ] Add aria labels to components
  - [ ] Announce status changes

---

## Memory

### Analysis Summary (2026-01-28 Session 2)
**Previous**: Identified 5 major improvement areas
**Current Session Complete**:
- ✅ Phase 1: 100% complete (model selector bug fix + chat context logging)
- ✅ Phase 2.1: 100% complete (ThinkingIndicator component)
- ✅ Phase 2.2: 100% complete (Thinking content surfacing)
- ✅ Phase 2.3: 100% complete (Tool status improvements with icons & descriptions)
- ✅ Phase 3.1: 100% complete (Error recovery with auto-retry, exponential backoff)
- ✅ Phase 4.1: 100% complete (Message revert infrastructure)
- ✅ Phase 4.2: Backend infrastructure complete (edit marking support)

### Key Files Analyzed
- `manager.py`: 3200+ lines, handles all UI orchestration
- `enhanced_openrouter_client.py`: Captures thinking content on lines 157-158, 403-407, 461-468
- `error_recovery.py`: Full implementation with no usage (820 lines)
- `history_manager.py`: Has `truncate_from_message()` ready for revert feature
- `model_selector.py`: Bug on line 111 referencing wrong attribute

### Design Decisions
- **Error Recovery Limit**: Maximum 3 retry attempts before stopping and explaining to user
- **User Explanation Required**: After exhausting retries, must provide clear guidance on what failed and what user can do
- **Exponential Backoff**: Use increasing delays between retries to avoid hammering failing services

### Dependencies
- ThinkingIndicator component needs to be created
- Scene snapshots would require significant research
- Error recovery integration needs careful testing to avoid loops
- Error explanation templates need UX review for clarity

### Future Considerations
- Consider WebSocket reconnection handling
- May need model-specific thinking content parsing (Claude vs GPT format)
- Scene snapshots could be memory-intensive for large scenes
