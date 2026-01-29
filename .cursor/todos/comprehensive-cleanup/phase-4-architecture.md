# Phase 4: Architecture Improvements

**Status:** Not Started
**Priority:** Low-Medium
**Estimated Effort:** 2-5 days
**Prerequisites:** Phases 1-3 Complete

## Overview
Refactor large modules, reduce code duplication, and improve performance. This is longer-term work that improves maintainability.

---

## 4.1 Large Module Refactoring

### Task 4.1.1: Refactor `ui/advanced/manager.py` (3,240 lines)

**Current Problems:**
- Single `UIManager` class with 100+ methods
- Multiple responsibilities mixed together
- Difficult to maintain and test

**Suggested Extraction Plan:**

#### Step 1: Extract API Handler
- [ ] Create `/home/bnowak/repos/vibe4d-blender/ui/advanced/api_handler.py`
- [ ] Move API request/response handling (approx lines 442-1210)
- [ ] Classes/methods to extract:
  - `_start_api_request()`
  - `_handle_api_message()`
  - `_handle_api_complete()`
  - `_handle_api_error()`
  - `_process_tool_response()`
- [ ] Update imports in `manager.py`
- [ ] Test API calls

#### Step 2: Extract Conversation Tracker
- [ ] Create `/home/bnowak/repos/vibe4d-blender/ui/advanced/conversation_tracker.py`
- [ ] Move history management (approx lines 1270-1436)
- [ ] Classes/methods to extract:
  - `_save_conversation_to_history()`
  - `_serialize_tool_calls()`
  - `_serialize_tool_responses()`
- [ ] Update imports in `manager.py`
- [ ] Test history saving

#### Step 3: Extract Tool Call Handler
- [ ] Create `/home/bnowak/repos/vibe4d-blender/ui/advanced/tool_call_handler.py`
- [ ] Move tool execution (approx lines 2694-2909)
- [ ] Classes/methods to extract:
  - `_handle_tool_call()`
  - `_handle_tool_call_result()`
  - Tool call UI components
- [ ] Update imports
- [ ] Test tool calls

#### Step 4: Extract Render Progress Manager
- [ ] Create `/home/bnowak/repos/vibe4d-blender/ui/advanced/render_progress.py`
- [ ] Move render progress UI (approx lines 3052-3237)
- [ ] Update imports
- [ ] Test render progress display

#### Step 5: Extract Event Handler
- [ ] Create `/home/bnowak/repos/vibe4d-blender/ui/advanced/event_handler.py`
- [ ] Move mouse/keyboard event handling (approx lines 2218-2418)
- [ ] Update imports
- [ ] Test UI interactions

**Target:** Reduce `manager.py` from 3,240 lines to ~1,500 lines

---

### Task 4.1.2: Refactor `ui/advanced/components/markdown_message.py` (2,464 lines)

**Suggested Extraction:**

#### Step 1: Extract Markdown Parser
- [ ] Create `/home/bnowak/repos/vibe4d-blender/ui/advanced/components/markdown_parser.py`
- [ ] Move parsing logic
- [ ] Keep rendering in original file
- [ ] Test markdown rendering

#### Step 2: Extract Font Management (if not already separate)
- [ ] Review existing font handling
- [ ] Consolidate font loading/caching

---

## 4.2 Code Duplication Reduction

### Task 4.2.1: Extract conversation serialization helpers
- [ ] Identify duplicated code in `manager.py`:
  - Lines 950-1003
  - Lines 1064-1209
  - Lines 1336-1436
- [ ] Create helper methods:
  - `_serialize_tool_calls(tool_calls: List) -> List[Dict]`
  - `_serialize_tool_responses(responses: List) -> List[Dict]`
- [ ] Replace duplicated code with helper calls
- [ ] Test conversation saving

---

### Task 4.2.2: Extract unsent text save/restore utility
- [ ] Identify duplicated code:
  - `manager.py:3027-3050`
  - `ui_factory.py:797-814`
  - `views/main_view.py:1179-1213`
- [ ] Create utility function in appropriate location:
  ```python
  def save_unsent_text(context, text: str) -> None: ...
  def restore_unsent_text(context) -> str: ...
  ```
- [ ] Replace duplicated code
- [ ] Test text persistence

---

### Task 4.2.3: Standardize component cleanup pattern
- [ ] Review cleanup methods across components
- [ ] Create cleanup interface or mixin:
  ```python
  class CleanupMixin:
      def cleanup(self) -> None:
          """Override to clean up resources."""
          pass
      
      def safe_cleanup(self) -> None:
          """Safely cleanup with error handling."""
          try:
              self.cleanup()
          except Exception as e:
              logger.warning(f"Cleanup failed: {e}")
  ```
- [ ] Apply to all components
- [ ] Test component lifecycle

---

## 4.3 Performance Optimizations

### Task 4.3.1: Optimize executor snapshot/rollback
- [ ] Review `/home/bnowak/repos/vibe4d-blender/engine/executor.py`
- [ ] Lines 260-496: Currently copies all objects
- [ ] Consider optimizations:
  - Incremental snapshots (only track changed objects)
  - Lazy evaluation (don't copy until rollback needed)
  - Exclude unchanged objects
- [ ] Benchmark before/after on large scenes
- [ ] Test rollback still works correctly

---

### Task 4.3.2: Implement UI update throttling
- [ ] Review `/home/bnowak/repos/vibe4d-blender/ui/advanced/manager.py`
- [ ] Lines 793-795: `tag_redraw()` called frequently
- [ ] Implement debouncing:
  ```python
  def _throttled_redraw(self, min_interval=0.016):  # 60fps max
      current_time = time.time()
      if current_time - self._last_redraw > min_interval:
          self._tag_redraw()
          self._last_redraw = current_time
  ```
- [ ] Test UI responsiveness
- [ ] Verify no visual glitches

---

### Task 4.3.3: Consolidate GPU texture management
- [ ] Review texture pool implementations:
  - `gpu_resource_manager.py`
  - `performance/__init__.py` (if exists)
- [ ] Consolidate into single implementation
- [ ] Ensure proper cleanup (fix potential memory leaks)
- [ ] Test GPU resource usage

---

## 4.4 Threading Safety Review

### Task 4.4.1: Audit threading usage
- [ ] List all files using `threading.Thread`:
  - `thread_safe_ui.py`
  - `views/settings_view.py:937`
  - `views/auth_view.py:397`
  - `components/url_image.py:290`
- [ ] For each usage, verify:
  - No Blender API calls in thread
  - Results passed back via `bpy.app.timers`
  - Proper thread cleanup

### Task 4.4.2: Document threading patterns
- [ ] Create threading guidelines document
- [ ] Document safe patterns for async work in Blender
- [ ] Add to project documentation

---

## Verification Checklist

After completing all tasks:
- [ ] `manager.py` reduced to ~1,500 lines
- [ ] No duplicated code blocks >10 lines
- [ ] Performance benchmarks show improvement
- [ ] All tests pass
- [ ] Documentation updated

---

## Memory

- **Started:** [DATE]
- **Completed:** [DATE]
- **Lines refactored:** [COUNT]
- **Performance improvement:** [METRICS]
- **Notes:** [Any issues encountered]
