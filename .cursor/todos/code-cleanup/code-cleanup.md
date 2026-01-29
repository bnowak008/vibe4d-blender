# Code Cleanup & Refactoring Todo List

## Description
This todo category addresses critical code quality issues, dead code removal, security vulnerabilities, and architectural improvements identified through a comprehensive deep analysis of the Vibe4D Blender addon codebase. The cleanup efforts target technical debt, redundant implementations, security gaps, and code organization problems that prevent the addon from reaching world-class quality.

**Key Areas of Focus:**
- Dead/unused code removal (WASM, GPU accelerator, ML cache modules)
- Redundant API client consolidation (5+ client implementations → 1)
- Security vulnerabilities in code execution sandbox
- Code formatting and style consistency
- Test file organization
- Invalid default values and hardcoded magic numbers
- Empty/obsolete modules cleanup

**How Tasks Should Be Tracked:**
- Each phase represents a distinct cleanup focus area
- Tasks are organized by impact level (Critical → High → Medium → Low)
- Subtasks break down complex refactoring into manageable steps
- Memory sections document technical decisions and lessons learned
- **CRITICAL: Mark items complete with checkbox when completed. NEVER REMOVE COMPLETED TASKS.**
- **CRITICAL: Update this todo regularly as tasks and subtasks are completed.**

**Implementation Guidelines:**
- Prioritize Phase 1 tasks to fix breaking issues first
- Run tests after each major change to ensure stability
- Maintain backward compatibility for user data/settings
- Document all breaking changes
- Use automated formatters (black/ruff) for consistency

## Phase Overview
- [ ] **Phase 1: Critical Fixes** - Remove dead code with missing dependencies, fix security issues, fix breaking defaults
- [ ] **Phase 2: API Client Consolidation** - Merge redundant clients into single implementation
- [ ] **Phase 3: Code Organization** - Move test files, remove empty modules, fix formatting
- [ ] **Phase 4: Architecture Improvements** - Refactor large modules, improve typing, add documentation

---

## Phase 1: Critical Fixes

### 1.1 Dead Code with Missing Dependencies
These files import libraries that are NOT bundled with Blender's Python and will cause import errors if their code paths are triggered.

- [ ] **Remove WASM Optimizer** (`utils/wasm_optimizer.py`)
  - [ ] Delete `utils/wasm_optimizer.py` (imports `wasmtime`, `pywasm3` - not available)
  - [ ] Remove any imports/references to `wasm_optimizer` in other files
  - [ ] Update `utils/__init__.py` if needed

- [ ] **Remove GPU Accelerator** (`utils/gpu_accelerator.py`)
  - [ ] Delete `utils/gpu_accelerator.py` (imports `torch`, `cupy` - not available)
  - [ ] Remove any imports/references to `gpu_accelerator` in other files
  - [ ] Update `utils/__init__.py` if needed

- [ ] **Remove ML Cache** (`utils/advanced_ml_cache.py`)
  - [ ] Delete `utils/advanced_ml_cache.py` (imports `sklearn`, `joblib` - not available)
  - [ ] Remove any imports/references to `advanced_ml_cache` in other files
  - [ ] Update `utils/__init__.py` if needed

- [ ] **Remove Async OpenRouter Client** (`api/async_openrouter_client.py`)
  - [ ] Delete `api/async_openrouter_client.py` (imports `aiohttp` - not available in Blender)
  - [ ] Remove any imports/references in `api/__init__.py`
  - [ ] Verify no other files depend on this

### 1.2 Security Vulnerabilities in Code Execution
The `ScriptGuard` uses a blocklist approach which is inherently less secure than an allowlist.

- [ ] **Review and Fix ScriptGuard** (`engine/script_guard.py`)
  - [ ] Review current blocklist for completeness
  - [ ] Add missing dangerous modules: `code`, `codeop`, `pdb`, `trace`, `pty`, `pipes`
  - [ ] Remove harmless modules from blocklist: `uuid` (commonly needed)
  - [ ] Consider adding `__builtins__` manipulation detection
  - [ ] Document security model in code comments

- [ ] **Review Executor Safe Globals** (`engine/executor.py`)
  - [ ] Audit `_prepare_safe_globals()` for security gaps
  - [ ] Ensure pre-imported modules don't bypass ScriptGuard
  - [ ] Add sandboxing documentation

### 1.3 Invalid Default Values
Fix hardcoded model names that don't exist.

- [ ] **Fix Default Model Names**
  - [ ] Update `utils/storage.py` - Change `gpt-5-mini` to `openai/gpt-4o-mini`
  - [ ] Update `llm/request_builder.py` - Change `gpt-4.1-mini` to `openai/gpt-4o-mini`
  - [ ] Search codebase for other invalid model references
  - [ ] Add model validation on startup

---

## Phase 2: API Client Consolidation

### 2.1 Analyze Current Client Usage
- [ ] **Audit API Client Usage**
  - [ ] Trace all imports of `openrouter_client` in codebase
  - [ ] Trace all imports of `enhanced_openrouter_client` in codebase
  - [ ] Identify which client is actually used in production path
  - [ ] Document feature differences between clients

### 2.2 Consolidate to Single Client
- [ ] **Merge Client Implementations**
  - [ ] Choose `enhanced_openrouter_client.py` as the primary (has optimizations)
  - [ ] Migrate any unique features from `openrouter_client.py`
  - [ ] Update all imports to use consolidated client
  - [ ] Delete redundant `openrouter_client.py`

- [ ] **Clean Up Support Files**
  - [ ] Review `api/optimized_client.py` - Keep if used by enhanced client
  - [ ] Review `api/streaming_parser.py` - Keep if used by enhanced client
  - [ ] Review `api/websocket_client.py` - Mark as legacy, document status
  - [ ] Delete `api/bridge.py` if unused
  - [ ] Delete `api/client.py` if unused

### 2.3 Remove Test/Benchmark Files from API
- [ ] **Clean API Directory**
  - [ ] Move `api/performance_benchmark.py` to `/tests/` or delete
  - [ ] Move `api/test_optimizations.py` to `/tests/` or delete

---

## Phase 3: Code Organization

### 3.1 Test File Organization
Move test files from root directory to proper `/tests/` directory.

- [ ] **Create Test Directory Structure**
  - [ ] Create `/tests/` directory
  - [ ] Create `/tests/__init__.py`
  - [ ] Create appropriate subdirectories if needed

- [ ] **Move Test Files**
  - [ ] Move `test_api_optimizations.py` to `/tests/`
  - [ ] Move `test_core_optimizations.py` to `/tests/`
  - [ ] Move `test_phase3_architecture.py` to `/tests/`
  - [ ] Move `test_phase3_simple.py` to `/tests/`
  - [ ] Move `test_phase3_standalone.py` to `/tests/`
  - [ ] Move `test_phase4_advanced.py` to `/tests/`
  - [ ] Move `test_phase4_isolated.py` to `/tests/`
  - [ ] Move `test_phase4_standalone.py` to `/tests/`
  - [ ] Move `validate_phase3.py` to `/tests/`
  - [ ] Move `validate_phase3_complete.py` to `/tests/`

- [ ] **Update Build Script**
  - [ ] Update `build.py` to exclude `/tests/` directory from zip

### 3.2 Remove Empty/Obsolete Modules
- [ ] **Clean Auth Module**
  - [ ] Delete `auth/__init__.py` (empty, unused)
  - [ ] Remove `auth` directory entirely
  - [ ] Update `__init__.py` to not import auth module
  - [ ] Search for any auth references and remove

### 3.3 Code Formatting
- [ ] **Fix Inconsistent Spacing**
  - [ ] Run `black` or `ruff format` on entire codebase
  - [ ] Fix unusual spacing patterns (e.g., `import bpy ` with trailing space)
  - [ ] Fix spacing around dots (e.g., `gpu .types` → `gpu.types`)
  - [ ] Ensure consistent indentation throughout

### 3.4 Unify Logging
- [ ] **Standardize Logger Usage**
  - [ ] Audit all files using `logging.getLogger(__name__)`
  - [ ] Migrate to use `from ..utils.logger import logger` consistently
  - [ ] Remove duplicate logger instantiations
  - [ ] Ensure log levels are appropriate

---

## Phase 4: Architecture Improvements

### 4.1 Simplify Complex Modules
- [ ] **Refactor UIManager** (`ui/advanced/manager.py`)
  - [ ] Extract API handling logic into separate class
  - [ ] Extract conversation tracking into separate class
  - [ ] Extract tool call handling into separate class
  - [ ] Reduce file size from 3000+ lines to manageable chunks
  - [ ] Improve error handling in async callbacks

- [ ] **Simplify Performance Autotuner** (`utils/performance_autotuner.py`)
  - [ ] Review if 900+ lines of tuning logic is actually used
  - [ ] Remove unused optimization strategies
  - [ ] Simplify to essential functionality only

### 4.2 Improve Type Hints
- [ ] **Add Proper Typing**
  - [ ] Replace `Any` types with specific types where possible
  - [ ] Add return type hints to all public methods
  - [ ] Add parameter type hints to all public methods
  - [ ] Consider using `typing.Protocol` for interfaces

### 4.3 Extract Magic Numbers
- [ ] **Create Constants Module**
  - [ ] Create `constants.py` or add to existing config
  - [ ] Extract hardcoded limits (limit=50, max_depth=10, etc.)
  - [ ] Document the purpose of each constant
  - [ ] Make configurable where appropriate

### 4.4 Documentation
- [ ] **Add Module Docstrings**
  - [ ] Ensure all modules have proper docstrings
  - [ ] Document public APIs
  - [ ] Add usage examples where helpful

---

## Files to Delete (Summary)
| File | Reason |
|------|--------|
| `utils/wasm_optimizer.py` | Imports unavailable `wasmtime`/`pywasm3` |
| `utils/gpu_accelerator.py` | Imports unavailable `torch`/`cupy` |
| `utils/advanced_ml_cache.py` | Imports unavailable `sklearn`/`joblib` |
| `api/async_openrouter_client.py` | Imports unavailable `aiohttp` |
| `api/openrouter_client.py` | Redundant, use enhanced version |
| `auth/__init__.py` | Empty module, unused |
| Root test files (10 files) | Move to `/tests/` |

## Files to Modify (Summary)
| File | Change |
|------|--------|
| `utils/storage.py` | Fix default model names |
| `llm/request_builder.py` | Fix default model names |
| `engine/script_guard.py` | Security improvements |
| `__init__.py` | Remove auth import |
| `api/__init__.py` | Update client imports |
| `build.py` | Exclude tests from build |

---

## Memory
- **Analysis Date**: January 2026
- **Analysis Method**: Comprehensive codebase review including all Python files
- **Key Finding**: Project has solid foundations but accumulated technical debt from rapid iteration
- **Primary Issues**: Dead code with missing dependencies, redundant implementations, security gaps
- **Positive Observations**: Good separation of concerns, solid tool system, error learning system, atomic file writes
- **Estimated Effort**: 1-2 days for Phase 1-2, 2-3 days for Phase 3-4
- **Risk Assessment**: Phase 1 changes are low-risk (removing unused code), Phase 2 requires careful testing
- **Dependencies**: Should complete Phase 1 before Phase 2; Phase 3-4 can be done in parallel

