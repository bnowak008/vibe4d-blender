# Comprehensive Cleanup & Optimization Todo

## Description
This todo documents a thorough analysis of the Kiln Blender addon codebase conducted on January 28, 2026. It identifies critical bugs, dead code, performance issues, and architectural improvements needed to reach production quality.

**Analysis Summary:**
- 5 completely unused modules (3,800+ lines of dead code)
- 4 critical bugs that will cause runtime failures
- Multiple files with unavailable library imports
- Significant code duplication patterns
- Large modules requiring refactoring

**Implementation Guidelines:**
- Complete Phase 1 (Critical) before any other work - these are blocking issues
- Phase 2 can be done in parallel by different developers
- Mark items complete with checkbox when done - NEVER REMOVE COMPLETED TASKS
- Run tests after each major change

## Phase Overview
- [ ] **Phase 1: Critical Fixes** - Import errors, runtime bugs, syntax errors
- [ ] **Phase 2: Dead Code Removal** - Unused modules and files (3,800+ lines)
- [ ] **Phase 3: Code Quality** - Bug fixes, security, formatting
- [ ] **Phase 4: Architecture** - Refactoring large modules, reducing duplication

---

## Phase 1: Critical Fixes (BLOCKING)

### 1.1 Files with Unavailable Library Imports

These files import libraries that are NOT bundled with Blender's Python and will cause import errors.

- [ ] **Remove `utils/performance_autotuner.py`** (1,197 lines)
  - Imports `numpy` (line 25), `sklearn` (lines 26-27)
  - These libraries are NOT available in Blender
  - File is COMPLETELY UNUSED (no imports found in codebase)
  - **Action:** Delete file entirely

- [ ] **Remove `utils/async_storage.py`** (769 lines)
  - Imports `aiofiles` (line 9) - not bundled with Blender
  - File is COMPLETELY UNUSED (no imports found in codebase)
  - **Action:** Delete file entirely

- [ ] **Review `utils/error_recovery.py`** (820 lines)
  - Imports `psutil` (lines 277, 700) - handled with try/except
  - Missing `import asyncio` but uses `asyncio.Task` (line 106)
  - File appears UNUSED (no imports found)
  - **Action:** Delete if unused, or fix asyncio import if needed

### 1.2 Critical Bugs

- [ ] **Fix `utils/async_compat.py` - Invalid API usage**
  - Lines 156, 159: `asyncio.get_event_loop().time()` doesn't exist
  - `asyncio.AbstractEventLoop` has no `time()` method
  - **Fix:** Use `time.time()` instead (add `import time`)

- [ ] **Fix `utils/async_storage.py` - defaultdict bug** (if not deleted)
  - Line 88: `defaultdict(asyncio.Lock)` is incorrect
  - **Fix:** Use `defaultdict(lambda: asyncio.Lock())`

- [ ] **Fix `utils/async_storage.py` - Syntax error** (if not deleted)
  - Line 623: Trailing space before colon `if data_path.exists() :`
  - **Fix:** Remove trailing space

- [ ] **Fix `api/streaming_parser.py` - Missing import**
  - Line 360: Uses `time.time()` but `time` module not imported
  - **Fix:** Add `import time` at top of file

---

## Phase 2: Dead Code Removal

### 2.1 Completely Unused Modules

These files have NO imports anywhere in the codebase and can be safely deleted.

- [ ] **Delete `utils/performance_autotuner.py`** (1,197 lines)
  - Contains: `PerformanceAutotuner`, `AdvancedProfiler`, `PerformanceRecommendationEngine`
  - Imports sklearn which isn't available anyway
  - **Status:** Zero imports found in codebase

- [ ] **Delete `utils/async_storage.py`** (769 lines)
  - Contains: `AsyncStorage` class with async file operations
  - Imports aiofiles which isn't available anyway
  - **Status:** Zero imports found in codebase

- [ ] **Delete `utils/history_optimizer.py`** (616 lines)
  - Contains: `HistoryOptimizer`, `MessageCompressor`, `HistoryPruner`, `HistoryArchiver`
  - **Status:** Zero imports found in codebase

- [ ] **Delete `engine/snapshot_optimizer.py`** (234 lines)
  - Contains: `SmartSnapshotOptimizer` class
  - Not imported in `engine/__init__.py` or anywhere else
  - **Status:** Zero imports found in codebase

- [ ] **Review `utils/error_recovery.py`** (820 lines)
  - **Status:** Zero imports found in codebase
  - **Action:** Verify unused then delete

**Total dead code to remove: ~3,636 lines**

### 2.2 Legacy/Obsolete Files

- [ ] **Remove or migrate `api/client.py`** (267 lines)
  - Legacy the upstream vendor API client (`(URL removed in de-brand)`)
  - Only used in `no_connection_view.py` for license verification
  - Project has migrated to OpenRouter
  - **Action:** Update `no_connection_view.py` to use different connectivity check, then delete

- [ ] **Remove or deprecate `api/websocket_client.py`** (968 lines)
  - Legacy WebSocket client for the upstream vendor
  - Replaced by `enhanced_openrouter_client.py`
  - Only `StreamingResponse` class imported by enhanced client
  - **Action:** Extract `StreamingResponse` to enhanced client, then delete file

- [ ] **Remove empty `auth/` directory**
  - `auth/__init__.py` contains only stub functions
  - Not imported from main `__init__.py`
  - **Action:** Delete entire `auth/` directory

- [ ] **Rename `operators/auth.py`**
  - File contains Discord/Website opener operators, NOT auth
  - Misleading name
  - **Action:** Rename to `operators/links.py` or `operators/external.py`

### 2.3 Unused Imports/Code

- [ ] **`engine/tools.py` - Remove unused imports**
  - Line 16: `GPUTexture` - not used
  - Line 18: `array` - not used
  - Line 22: `Vector, Matrix, Euler, Quaternion, Color` from mathutils - not used

- [ ] **`engine/executor.py` - Remove unused imports**
  - Line 12: `contextmanager` - not used

- [ ] **`api/streaming_parser.py` - Unused class**
  - Lines 341-380: `SSEEventBatcher` class defined but never used
  - **Action:** Remove or document intended usage

---

## Phase 3: Code Quality Fixes

### 3.1 Bug Fixes

- [ ] **Fix `engine/executor.py` - Potential undefined variable**
  - Line 222: `original_stdout` may be undefined if exception occurs before assignment
  - **Fix:** Initialize `original_stdout = None` before try block, check before restoring

- [ ] **Fix `utils/error_utils.py` - Unimplemented function**
  - Line 12: `format_error_message()` returns only `user_message`, ignoring all other parameters
  - **Action:** Implement properly or simplify signature

- [ ] **Fix `utils/storage.py` - Incorrect type hint**
  - Line 157: `List[Dict[str, any]]` should be `List[Dict[str, Any]]` (capital A)

### 3.2 Debug Code Cleanup

- [ ] **Remove debug code from `api/enhanced_openrouter_client.py`**
  - Lines 216-225: Writes request JSON to temp file
  - **Action:** Remove or guard with debug flag

### 3.3 Code Formatting

- [ ] **Run formatter on codebase**
  - Multiple files have inconsistent spacing (e.g., `self .method`, `Dict ,Any`)
  - Affected files:
    - `api/client.py`
    - `api/websocket_client.py`
    - `llm/request_builder.py`
    - `engine/executor.py`
    - `engine/tools.py`
    - `engine/render_manager.py`
  - **Action:** Run `black` or `ruff format` on codebase (exclude `packages/`)

### 3.4 Security Review

- [ ] **Review `engine/executor.py` security model**
  - Uses `exec()` with custom import restrictions
  - Document the security model and its limitations
  - Consider additional safeguards for `__builtins__` manipulation

### 3.5 Logging Standardization

- [ ] **Unify logger usage**
  - Some files use `logging.getLogger(__name__)`
  - Others use `from ..utils.logger import logger`
  - **Action:** Standardize on `from ..utils.logger import logger` throughout

---

## Phase 4: Architecture Improvements

### 4.1 Large Module Refactoring

- [ ] **Refactor `ui/advanced/manager.py`** (3,240 lines)
  - Single class with 100+ methods
  - **Suggested extraction:**
    - `api_handler.py` - API request/response handling (lines 442-1210)
    - `conversation_tracker.py` - History management (lines 1270-1436)
    - `tool_call_handler.py` - Tool execution (lines 2694-2909)
    - `render_progress_manager.py` - Render progress UI (lines 3052-3237)
    - `event_handler.py` - Mouse/keyboard events (lines 2218-2418)

- [ ] **Refactor `ui/advanced/components/markdown_message.py`** (2,464 lines)
  - **Suggested extraction:**
    - `markdown_parser.py` - Parsing logic
    - `markdown_renderer.py` - GPU rendering logic

### 4.2 Code Duplication Reduction

- [ ] **Extract conversation serialization helpers**
  - Duplicated in `manager.py` at lines 950-1003, 1064-1209, 1336-1436
  - **Action:** Create `_serialize_tool_calls()` and `_serialize_tool_responses()` methods

- [ ] **Extract unsent text save/restore logic**
  - Duplicated in:
    - `manager.py:3027-3050`
    - `ui_factory.py:797-814`
    - `views/main_view.py:1179-1213`
  - **Action:** Create utility function

- [ ] **Standardize component cleanup pattern**
  - Multiple cleanup methods with similar `hasattr()` checks
  - **Action:** Create standardized cleanup interface/mixin

### 4.3 Performance Optimizations

- [ ] **Optimize `engine/executor.py` snapshot/rollback**
  - Lines 260-496: Creates deep copies of all objects, expensive on large scenes
  - **Action:** Consider incremental snapshots or lazy evaluation

- [ ] **Review excessive redraws in `manager.py`**
  - Lines 793-795: `tag_redraw()` called frequently during streaming
  - **Action:** Implement debouncing/throttling for UI updates

- [ ] **Review GPU texture management**
  - Multiple texture pool implementations (`gpu_resource_manager.py`, `performance/__init__.py`)
  - Potential memory leaks noted in code comments
  - **Action:** Consolidate and ensure proper cleanup

### 4.4 Threading Safety Review

- [ ] **Review threading usage in UI code**
  - `thread_safe_ui.py`: Uses `threading.Lock` which may conflict with Blender
  - `views/settings_view.py:937`: Creates thread for API validation
  - `views/auth_view.py:397`: Creates thread for verification
  - `components/url_image.py:290`: Creates thread for image downloads
  - **Action:** Ensure all Blender API calls happen on main thread via `bpy.app.timers`

---

## Files Summary

### Files to DELETE (3,600+ lines)
| File | Lines | Reason |
|------|-------|--------|
| `utils/performance_autotuner.py` | 1,197 | Unused, imports unavailable sklearn/numpy |
| `utils/async_storage.py` | 769 | Unused, imports unavailable aiofiles |
| `utils/history_optimizer.py` | 616 | Unused |
| `utils/error_recovery.py` | 820 | Unused |
| `engine/snapshot_optimizer.py` | 234 | Unused |
| `auth/__init__.py` | 11 | Empty/useless module |

### Files to MIGRATE then DELETE
| File | Lines | Migration Target |
|------|-------|------------------|
| `api/client.py` | 267 | Remove upstream API dependency |
| `api/websocket_client.py` | 968 | Extract StreamingResponse only |

### Files Requiring FIXES
| File | Issue |
|------|-------|
| `utils/async_compat.py` | Invalid `asyncio.get_event_loop().time()` |
| `api/streaming_parser.py` | Missing `import time` |
| `engine/executor.py` | Potential undefined variable |
| `utils/error_utils.py` | Unimplemented function |
| `utils/storage.py` | Type hint error |
| `api/enhanced_openrouter_client.py` | Debug code to remove |

### Files Requiring REFACTORING
| File | Lines | Issue |
|------|-------|-------|
| `ui/advanced/manager.py` | 3,240 | Too many responsibilities |
| `ui/advanced/components/markdown_message.py` | 2,464 | Complex parsing/rendering |

---

## Memory

- **Analysis Date:** January 28, 2026
- **Analysis Method:** Comprehensive automated analysis with manual verification
- **Key Finding:** ~3,600 lines of completely dead code, multiple critical bugs
- **Previous Todo Status:** `code-cleanup.md` was 60% outdated - files listed didn't exist
- **Risk Assessment:** Phase 1 is critical (blocking issues), Phase 2 is low-risk (removing unused code)
- **Dependencies:** Complete Phase 1 before Phase 2; Phases 3-4 can be parallelized
