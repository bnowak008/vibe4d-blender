# Phase 2: Dead Code Removal

**Status:** Not Started
**Priority:** High
**Estimated Effort:** 2-3 hours
**Prerequisites:** Phase 1 Complete

## Overview
Remove unused modules and legacy files. This phase removes ~3,600+ lines of dead code.

---

## 2.1 Completely Unused Modules

### Task 2.1.1: Delete `utils/history_optimizer.py`
- [ ] Verify no imports exist (confirmed: zero found)
- [ ] Delete `/home/bnowak/repos/kiln-blender/utils/history_optimizer.py`
- [ ] Verify addon loads

**Details:**
- **Size:** 616 lines
- **Contents:** `HistoryOptimizer`, `MessageCompressor`, `HistoryPruner`, `HistoryArchiver`
- **Usage:** None

---

### Task 2.1.2: Delete `engine/snapshot_optimizer.py`
- [ ] Verify no imports exist (confirmed: zero found)
- [ ] Delete `/home/bnowak/repos/kiln-blender/engine/snapshot_optimizer.py`
- [ ] Verify addon loads

**Details:**
- **Size:** 234 lines
- **Contents:** `SmartSnapshotOptimizer` class
- **Usage:** None (not in `engine/__init__.py`)

---

## 2.2 Legacy/Obsolete Files

### Task 2.2.1: Remove legacy `api/client.py`
- [ ] Identify usage in `ui/advanced/views/no_connection_view.py`
- [ ] Update `no_connection_view.py` to use alternative connectivity check
  - Option A: Simple HTTP request to known endpoint
  - Option B: Remove connectivity check entirely
  - Option C: Check OpenRouter API status endpoint
- [ ] Remove imports from `no_connection_view.py` (lines 203, 206, 288, 291)
- [ ] Delete `/home/bnowak/repos/kiln-blender/api/client.py`
- [ ] Verify addon loads

**Details:**
- **Size:** 267 lines
- **Purpose:** Legacy the upstream vendor API client
- **Problem:** Points to `(URL removed in de-brand)` - no longer used

---

### Task 2.2.2: Remove/migrate `api/websocket_client.py`
- [ ] Identify what's still used from this file
  - `StreamingResponse` class is imported by `enhanced_openrouter_client.py`
- [ ] Extract `StreamingResponse` class to `enhanced_openrouter_client.py` or create `api/types.py`
- [ ] Update import in `enhanced_openrouter_client.py`
- [ ] Delete `/home/bnowak/repos/kiln-blender/api/websocket_client.py`
- [ ] Verify addon loads

**Details:**
- **Size:** 968 lines
- **Purpose:** Legacy WebSocket client for the upstream vendor
- **Keep:** Only `StreamingResponse` dataclass

---

### Task 2.2.3: Remove empty `auth/` directory
- [ ] Verify `auth/__init__.py` only contains stub functions
- [ ] Verify not imported from main `__init__.py`
- [ ] Delete `/home/bnowak/repos/kiln-blender/auth/` directory
- [ ] Update `operators/__init__.py` if needed (imports `from . import auth`)
- [ ] Wait - check if `operators/auth.py` is different from `auth/__init__.py`
  - `operators/auth.py` contains Discord/Website operators - KEEP this
  - `auth/__init__.py` is empty stub - DELETE this
- [ ] Verify addon loads

**Details:**
- `auth/__init__.py` contains only empty register/unregister
- `operators/auth.py` is misnamed but functional - handle in separate task

---

### Task 2.2.4: Rename `operators/auth.py` to `operators/links.py`
- [ ] Rename file: `operators/auth.py` → `operators/links.py`
- [ ] Update import in `operators/__init__.py`: `from . import auth` → `from . import links`
- [ ] Update class list: `auth.classes` → `links.classes`
- [ ] Verify addon loads

**Details:**
- File contains `KILN_OT_open_discord`, `KILN_OT_open_website`, `KILN_OT_clear_network_error`
- These are link/external operators, not auth

---

## 2.3 Unused Imports/Code

### Task 2.3.1: Clean `engine/tools.py` imports
- [ ] Remove line 16: `GPUTexture` import (unused)
- [ ] Remove line 18: `array` import (unused)
- [ ] Remove from line 22: `Vector, Matrix, Euler, Quaternion, Color` (unused from mathutils)
- [ ] Verify addon loads

---

### Task 2.3.2: Clean `engine/executor.py` imports
- [ ] Remove line 12: `contextmanager` import (unused)
- [ ] Verify addon loads

---

### Task 2.3.3: Remove unused `SSEEventBatcher` class
- [ ] Review `/home/bnowak/repos/kiln-blender/api/streaming_parser.py`
- [ ] Lines 341-380: `SSEEventBatcher` class is defined but never used
- [ ] Remove the class
- [ ] Verify addon loads

---

## Verification Checklist

After completing all tasks:
- [ ] Addon loads without errors
- [ ] Chat functionality works
- [ ] All operators still accessible
- [ ] No missing module errors
- [ ] Total lines removed: ~3,600+

---

## Memory

- **Started:** [DATE]
- **Completed:** [DATE]
- **Lines Removed:** [COUNT]
- **Notes:** [Any issues encountered]
