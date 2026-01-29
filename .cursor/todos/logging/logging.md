# Logging Improvement Strategy Todo List

## Description
This task covers the complete overhaul of the logging system in Vibe4D. 
The goal is to move from ad-hoc console logging to a robust, persistent, and production-ready logging system that aids in debugging and provides meaningful insights.
We will unify logging initialization, introduce file persistence with rotation, ensure sensitive data is scrubbed, and allow user configuration.

- **CRITICAL: Mark items complete with checkbox when completed. NEVER REMOVE COMPLETED TASKS.**
- **CRITICAL: Update this todo regularly as tasks and subtasks are completed.**

## Phase Overview
- [ ] **Phase 1: Foundation & Standardization** - Unify logger initialization and implement core logging infrastructure.
- [ ] **Phase 2: Configuration & Persistence** - Add user settings for logging and ensure file persistence.
- [ ] **Phase 3: Content Quality & Security** - Improve log message quality and implement PII scrubbing.
- [ ] **Phase 4: Advanced Debugging & Analysis** - Add specialized tracing and performance logging.

## Phase 1: Foundation & Standardization
- [ ] Unify Logging Infrastructure
  - [ ] Refactor `utils/logger.py` to support a unified configuration
  - [ ] Ensure all modules use the central logger configuration
  - [ ] Standardize logger naming convention (e.g., `vibe4d.module`)
- [ ] Basic File Logging
  - [ ] Implement `RotatingFileHandler` in `utils/logger.py`
  - [ ] Define default log directory in `~/.config/blender/vibe4d/logs/`

## Phase 2: Configuration & Persistence
- [ ] User Settings
  - [ ] Add Log Level selector in `SettingsView`
  - [ ] Add "Enable File Logging" toggle
  - [ ] Add "Open Log Folder" button
- [ ] Persistence Logic
  - [ ] Load log settings on addon startup
  - [ ] Apply settings changes dynamically

## Phase 3: Content Quality & Security
- [ ] Log Content Audit
  - [ ] Review and improve existing log messages for clarity
  - [ ] Remove "meaningless" or spammy logs
- [ ] Security
  - [ ] Implement filter to redact API keys and tokens
  - [ ] Ensure no personal paths or sensitive info is logged unnecessarily

## Phase 4: Advanced Debugging & Analysis
- [ ] Specialized Tracing
  - [ ] Add LLM Request/Response tracing (debug level only)
  - [ ] Add Performance logging (timings)
- [ ] Debug Console Improvements
  - [ ] Enhance in-app Debug Console to filter/search better
  - [ ] Link Debug Console to file logs if possible

## Memory
- Current logging is split between `AddonLogger` and `setup_vibe4d_logging`.
- `LogBufferHandler` is used for the in-app debug console.
- Most modules use `logging.getLogger(__name__)`, which relies on correct root/parent configuration.

