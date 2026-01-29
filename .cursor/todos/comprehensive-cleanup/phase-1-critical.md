# Phase 1: Critical Fixes

**Status:** Not Started
**Priority:** BLOCKING - Must complete before any other work
**Estimated Effort:** 1-2 hours

## Overview
These issues will cause import errors or runtime failures and must be fixed immediately.

---

## 1.1 Files with Unavailable Library Imports

### Task 1.1.1: Delete `utils/performance_autotuner.py`
- [ ] Verify no imports exist in codebase (confirmed: zero found)
- [ ] Delete `/home/bnowak/repos/vibe4d-blender/utils/performance_autotuner.py`
- [ ] Verify addon still loads in Blender

**File Details:**
- **Size:** 1,197 lines
- **Problem:** Imports `numpy` (line 25), `sklearn` (lines 26-27) - unavailable in Blender
- **Contents:** `PerformanceAutotuner`, `AdvancedProfiler`, `PerformanceRecommendationEngine` classes
- **Usage:** None found

---

### Task 1.1.2: Delete `utils/async_storage.py`
- [ ] Verify no imports exist in codebase (confirmed: zero found)
- [ ] Delete `/home/bnowak/repos/vibe4d-blender/utils/async_storage.py`
- [ ] Verify addon still loads in Blender

**File Details:**
- **Size:** 769 lines
- **Problem:** Imports `aiofiles` (line 9) - unavailable in Blender
- **Contents:** `AsyncStorage` class with async file operations
- **Usage:** None found

---

### Task 1.1.3: Delete `utils/error_recovery.py`
- [ ] Verify no imports exist in codebase (confirmed: zero found)
- [ ] Delete `/home/bnowak/repos/vibe4d-blender/utils/error_recovery.py`
- [ ] Verify addon still loads in Blender

**File Details:**
- **Size:** 820 lines
- **Problem:** Imports `psutil` (try/except), missing `asyncio` import (line 106)
- **Contents:** `ErrorRecoveryManager` class
- **Usage:** None found

---

## 1.2 Critical Bugs

### Task 1.2.1: Fix `utils/async_compat.py` - Invalid API usage
- [ ] Open `/home/bnowak/repos/vibe4d-blender/utils/async_compat.py`
- [ ] Add `import time` at top of file
- [ ] Line 156: Change `asyncio.get_event_loop().time()` to `time.time()`
- [ ] Line 159: Change `asyncio.get_event_loop().time()` to `time.time()`
- [ ] Test the changes

**Bug Details:**
```python
# Current (BROKEN):
start_time = asyncio.get_event_loop().time() if timeout else None
if timeout and (asyncio.get_event_loop().time() - start_time) > timeout:

# Fixed:
import time
start_time = time.time() if timeout else None
if timeout and (time.time() - start_time) > timeout:
```

---

### Task 1.2.2: Fix `api/streaming_parser.py` - Missing import
- [ ] Open `/home/bnowak/repos/vibe4d-blender/api/streaming_parser.py`
- [ ] Add `import time` at top of file
- [ ] Verify line 360 `time.time()` now works

**Bug Details:**
- Line 360 uses `time.time()` but `time` module is not imported
- Will cause `NameError: name 'time' is not defined`

---

## Verification Checklist

After completing all tasks:
- [ ] Addon loads without import errors in Blender
- [ ] No `ModuleNotFoundError` for numpy, sklearn, aiofiles
- [ ] No `NameError` for missing imports
- [ ] Basic chat functionality still works
- [ ] Run `python -m py_compile` on modified files

---

## Memory

- **Started:** [DATE]
- **Completed:** [DATE]
- **Notes:** [Any issues encountered]
