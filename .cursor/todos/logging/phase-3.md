# Phase 3: Content Quality & Security - Logging Improvement

## Description
Improve the actual content of the logs to make them useful for debugging while ensuring user privacy and security.

## Phase Goals
- [ ] Audit and cleanup log messages.
- [ ] Implement scrubbing of sensitive data.
- [ ] Add context to logs (e.g. request IDs).

## Detailed Tasks
- [ ] **Log Content Audit**
  - [ ] Search for `print()` statements and replace with logger calls.
  - [ ] Review `DEBUG` vs `INFO` usage (reduce noise in INFO).
  - [ ] Add structured info where missing (e.g., "Starting render" -> "Starting render: <details>").
- [ ] **Security / Scrubbing**
  - [ ] Create a `logging.Filter` subclass `SensitiveDataFilter`.
  - [ ] Configure it to mask patterns (API keys, Authorization headers).
  - [ ] Apply filter to file and console handlers.
- [ ] **Context Enhancement**
  - [ ] Ensure errors include stack traces in DEBUG/ERROR mode.
  - [ ] Add context info (e.g. current tool being executed) to relevant logs.

## Dependencies
- Phase 1 & 2 completion.

## Acceptance Criteria
- [ ] No raw API keys appear in logs.
- [ ] Log noise is reduced in INFO mode.
- [ ] Critical errors have sufficient context (tracebacks).

## Memory
- `utils/log_buffer.py` already has some filter presets, we can reuse logic there.

