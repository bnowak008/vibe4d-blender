# Phase 4: Advanced Debugging & Analysis - Logging Improvement

## Description
Add specialized logging capabilities for deep debugging of LLM interactions and performance issues.

## Phase Goals
- [ ] Implement trace logging for LLM traffic.
- [ ] Add performance profiling logs.
- [ ] Improve the in-app debug console.

## Detailed Tasks
- [ ] **LLM Tracing**
  - [ ] Create a dedicated logger `vibe4d.trace` for raw LLM JSON (request/response).
  - [ ] Add setting to enable/disable "Trace Logging" (off by default, potentially huge files).
  - [ ] Save traces to separate file `trace.log`?
- [ ] **Performance Logging**
  - [ ] Add decorators or context managers for timing functions.
  - [ ] Log slow operations (>100ms) automatically in DEBUG.
- [ ] **Debug Console Upgrade**
  - [ ] Update `utils/log_buffer.py` to respect global log filters/formatters.
  - [ ] Add search/filter UI in `DebugConsole` operator (if applicable).

## Dependencies
- Phase 1-3 completion.

## Acceptance Criteria
- [ ] Can enable full LLM tracing when needed.
- [ ] Can see performance metrics for heavy operations.
- [ ] In-app console reflects the improved logging system.

## Memory
- Tracing LLM requests can generate massive logs, so it must be strictly opt-in and maybe auto-disable after restart.

