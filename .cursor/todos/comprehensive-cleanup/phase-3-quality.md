# Phase 3: Code Quality Fixes

**Status:** Not Started
**Priority:** Medium
**Estimated Effort:** 3-4 hours
**Prerequisites:** Phase 1 Complete (Phase 2 recommended)

## Overview
Fix bugs, remove debug code, standardize formatting, and improve code quality.

---

## 3.1 Bug Fixes

### Task 3.1.1: Fix `engine/executor.py` - Undefined variable risk
- [ ] Open `/home/bnowak/repos/vibe4d-blender/engine/executor.py`
- [ ] Find the stdout redirection code around line 200-230
- [ ] Initialize `original_stdout = None` and `original_stderr = None` before try block
- [ ] Add check before restoring: `if original_stdout is not None:`
- [ ] Test code execution functionality

**Bug Details:**
```python
# Current (RISKY):
try:
    original_stdout = sys.stdout  # Could fail before this
    # ... more code
except:
    # original_stdout might be undefined here
    sys.stdout = original_stdout  # NameError possible

# Fixed:
original_stdout = None
original_stderr = None
try:
    original_stdout = sys.stdout
    original_stderr = sys.stderr
    # ... more code
finally:
    if original_stdout is not None:
        sys.stdout = original_stdout
    if original_stderr is not None:
        sys.stderr = original_stderr
```

---

### Task 3.1.2: Fix `utils/error_utils.py` - Unimplemented function
- [ ] Open `/home/bnowak/repos/vibe4d-blender/utils/error_utils.py`
- [ ] Line 12: `format_error_message()` only returns `user_message`
- [ ] Either implement the function properly OR simplify signature
- [ ] Option A: Implement formatting with all parameters
- [ ] Option B: Remove unused parameters from signature

**Current Code:**
```python
def format_error_message(error_code: str, user_message: str, suggestions: List[str] = None,
                         retryable: bool = True, technical_info: str = None) -> str:
    return user_message  # Ignores all other parameters!
```

---

### Task 3.1.3: Fix `utils/storage.py` - Type hint error
- [ ] Open `/home/bnowak/repos/vibe4d-blender/utils/storage.py`
- [ ] Line 157: Change `any` to `Any` (needs `from typing import Any`)
- [ ] Line 235: Same fix if present
- [ ] Verify type hints are correct

**Bug:** `List[Dict[str, any]]` should be `List[Dict[str, Any]]`

---

## 3.2 Debug Code Cleanup

### Task 3.2.1: Remove debug code from `api/enhanced_openrouter_client.py`
- [ ] Open `/home/bnowak/repos/vibe4d-blender/api/enhanced_openrouter_client.py`
- [ ] Find lines 216-225 (debug JSON file writing)
- [ ] Remove or guard with debug flag:
  ```python
  DEBUG_REQUESTS = False  # Set True only for debugging
  if DEBUG_REQUESTS:
      # debug code here
  ```
- [ ] Verify API requests still work

**Debug Code to Remove:**
```python
try:
    import tempfile
    import os
    debug_path = os.path.join(tempfile.gettempdir(), 'vibe4d_last_request.json')
    with open(debug_path, 'w', encoding='utf-8') as f:
        f.write(json_str)
    logger.info(f"Debug: Wrote request JSON to {debug_path}")
except Exception as write_err:
    logger.warning(f"Could not write debug JSON: {write_err}")
```

---

## 3.3 Code Formatting

### Task 3.3.1: Run formatter on codebase
- [ ] Install black or ruff if not available
- [ ] Run formatter (excluding packages/):
  ```bash
  cd /home/bnowak/repos/vibe4d-blender
  python -m black . --exclude "packages/"
  # OR
  ruff format . --exclude packages/
  ```
- [ ] Review changes (especially in files with custom spacing)
- [ ] Verify addon still loads

**Files with known spacing issues:**
- `api/client.py` - `self .timeout`, `json .dumps`
- `api/websocket_client.py` - Similar issues
- `llm/request_builder.py` - `Dict ,Any ,Optional`
- `engine/executor.py` - `self .execution_state`
- `engine/tools.py` - Various spacing issues
- `engine/render_manager.py` - Various spacing issues

---

## 3.4 Security Documentation

### Task 3.4.1: Document executor security model
- [ ] Open `/home/bnowak/repos/vibe4d-blender/engine/executor.py`
- [ ] Add docstring explaining security model:
  - What's blocked (dangerous imports, builtins)
  - What's allowed (bpy, math, etc.)
  - Known limitations
  - How `__import__` override works
- [ ] Consider adding to README or separate SECURITY.md

---

## 3.5 Logging Standardization

### Task 3.5.1: Audit logging usage
- [ ] Search for `logging.getLogger(__name__)` usage
- [ ] List files not using `from ..utils.logger import logger`
- [ ] Create list of files to update

### Task 3.5.2: Standardize logging imports
- [ ] Update files to use `from ..utils.logger import logger` (or appropriate relative path)
- [ ] Remove `import logging` and `logging.getLogger(__name__)` patterns
- [ ] Verify logging still works

**Known files using non-standard logging:**
- `api/__init__.py` line 41
- `llm/token_optimizer.py` line 18
- (others to be identified)

---

## Verification Checklist

After completing all tasks:
- [ ] No undefined variable errors in executor
- [ ] Error formatting works as expected
- [ ] Type hints are correct
- [ ] No debug code writing to temp files
- [ ] Code formatting is consistent
- [ ] Logging works properly

---

## Memory

- **Started:** [DATE]
- **Completed:** [DATE]
- **Notes:** [Any issues encountered]
