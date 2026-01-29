# Phase 1: Foundation & Standardization - Logging Improvement

## Description
Establish a solid foundation for logging by unifying the initialization logic and ensuring consistent usage across the codebase. 
Currently, there is a mix of `AddonLogger` usage and direct `logging.getLogger` calls, with split configuration. 
This phase focuses on creating a single source of truth for logger configuration.

## Phase Goals
- [ ] Refactor `utils/logger.py` to be the central configuration point.
- [ ] Ensure `vibe4d` is the root logger for the addon.
- [ ] Implement file rotation basics (even if hardcoded initially).
- [ ] Verify propagation works correctly for `logging.getLogger(__name__)`.

## Detailed Tasks
- [ ] **Refactor `utils/logger.py`**
  - [ ] Create a `LoggerManager` or enhanced `AddonLogger` class.
  - [ ] Consolidate `setup_vibe4d_logging` into the main class.
  - [ ] Ensure `vibe4d` logger captures all child logs (propagate=True for children, False for root `vibe4d`).
  - [ ] Add `RotatingFileHandler` setup (10MB limit, 5 backups).
- [ ] **Update Module Usage**
  - [ ] Audit `__init__.py` to ensure logging is set up early.
  - [ ] Verify `logging.getLogger(__name__)` correctly inherits settings.
  - [ ] Remove redundant logger setups if any exist in submodules.

## Dependencies
- Standard `logging` library.
- `appdirs` or `pathlib` for determining config paths (already used in `utils/storage.py` likely).

## Acceptance Criteria
- [ ] `utils/logger.py` is the single place for logging config.
- [ ] Logs appear in both console (stdout) and a log file.
- [ ] Log file rotates correctly.
- [ ] Child modules (e.g. `vibe4d.api`) logs appear in the output.

## Memory
- Need to check if `logging.getLogger(__name__)` names start with `vibe4d.` or `vibe4d_blender.` depending on folder name. 
- Ideally we force the root logger name to be consistent regardless of installation folder name if possible, or adapt to it.

