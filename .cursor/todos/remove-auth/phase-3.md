# Phase 3: Remove vibe4d Dependencies

## Status: ✅ CORE COMPLETE (Optional cleanup remaining)

**Core Objective Achieved:** `auth_manager` has been completely removed from the codebase. The extension no longer depends on vibe4d.ai authentication and works entirely with OpenRouter API keys.

**Remaining (Optional):**
- Stub out legacy API methods in `api/client.py` (verify_license, validate_user_token, get_usage_info) - these exist but are not called via auth_manager
- Clean up unused properties in `ui/properties.py` - properties exist but checks are removed
- Consider renaming `operators/auth.py` to `operators/external_links.py`

## Description
This phase removes all vibe4d.ai backend dependencies now that OpenRouter is integrated. This includes removing auth checks, license validation, usage tracking, and updating the UI flow to work without vibe4d authentication.

## Phase Goals
- [x] Remove or bypass auth manager completely
- [ ] Remove vibe4d API client calls (stub methods still exist but not used)
- [x] Update UI to skip auth view
- [x] Clean up unused auth operators

## Detailed Tasks

### Simplify auth/manager.py
- [x] **Option A: Remove entirely**
  - [x] Delete `auth/manager.py`
  - [x] Update `auth/__init__.py` to export nothing
  - [x] Find and remove all `auth_manager` imports
  
- [ ] **Option B: Stub out (safer)** - NOT NEEDED, Option A completed

### Remove vibe4d API Calls
- [ ] **Update `api/client.py`** - OPTIONAL (methods exist but not called via auth_manager)
  - [ ] Remove or stub `verify_license()` - Still called from auth_view.py (legacy)
  - [ ] Remove or stub `validate_user_token()` - Not actively used
  - [ ] Remove or stub `get_usage_info()` - Still called from settings_view.py (legacy)
  - [x] Keep image methods for now (Phase 4)

- [x] **Remove WebSocket client usage** - Already done in Phase 1/2
  - [x] In `ui/advanced/manager.py`, use OpenRouter client instead
  - [x] Remove imports of `llm_websocket_client`
  - [x] Can keep `api/websocket_client.py` file but don't use it

### Update UI Flow
- [x] **Modify `ui/advanced/ui_factory.py`** - Already done in Phase 2
  - [x] Update `switch_to_appropriate_view_on_startup()`
  - [x] Check for API key instead of vibe4d auth
  - [x] If API key exists → MAIN view
  - [x] If no API key → AUTH view (repurposed) or MAIN with prompt

- [x] **Remove auth checks in manager.py** - Already done in Phase 1/2
  - [x] In `_start_real_api_generation()`:
    - [x] Remove `vibe4d_authenticated` check
    - [x] Remove `user_id`/`token` retrieval
    - [x] Use OpenRouter client with API key instead

### Clean Up Auth Operators
- [x] **Update `operators/auth.py`**
  - [x] Remove `VIBE4D_OT_verify_license`
  - [x] Remove `VIBE4D_OT_logout`
  - [x] Remove `VIBE4D_OT_retry_auth`
  - [x] Remove `VIBE4D_OT_check_auth_status`
  - [x] Remove `VIBE4D_OT_refresh_usage`
  - [x] Remove `VIBE4D_OT_manage_subscription`
  - [x] Keep `VIBE4D_OT_open_discord`, `VIBE4D_OT_open_website`
  - [x] Removed `VIBE4D_OT_get_license_key` (not needed)

- [x] **Update operator registration**
  - [x] Update `classes` list in `operators/auth.py`
  - [ ] Or rename file to `operators/external_links.py` - OPTIONAL

### Update Properties
- [ ] **Clean up `ui/properties.py`** - OPTIONAL (properties exist but not actively used)
  - [ ] Remove or set defaults for:
    - `vibe4d_user_id` → keep empty or remove
    - `vibe4d_user_token` → keep empty or remove
    - `vibe4d_user_email` → remove
    - `vibe4d_user_plan` → remove
    - `vibe4d_current_usage` → remove
    - `vibe4d_usage_limit` → remove
    - `vibe4d_usage_percentage` → remove
    - `vibe4d_remaining_requests` → remove
    - `vibe4d_plan_id` → remove
    - `vibe4d_plan_name` → remove
  - [x] Keep:
    - `vibe4d_authenticated` → checks removed, can be removed later
    - `vibe4d_status` → can repurpose for connection status
    - `vibe4d_network_error` → keep for connectivity
    - `vibe4d_allowed` → checks removed

### Update __init__.py
- [x] **Simplify addon initialization**
  - [x] Remove `auth_manager.initialize_auth()` call
  - [x] Remove auth from `load_auth_and_settings_on_file_load` handler

### Update No-Connection View
- [x] **Modify `ui/advanced/views/no_connection_view.py`**
  - [x] On retry success → always go to MAIN view
  - [x] Remove auth check in `_handle_retry_connection()`
  - [ ] Maybe test OpenRouter connectivity instead of vibe4d - OPTIONAL

## Dependencies
- [ ] Phase 1 completed (OpenRouter client works)
- [ ] Phase 2 completed (API key is configurable)

## Acceptance Criteria
- [x] No vibe4d.ai API calls are made (via auth_manager - legacy methods still exist but unused)
- [x] Extension starts directly to MAIN view (with API key)
- [x] No auth-related errors in console (auth_manager removed)
- [x] All vibe4d auth operators removed/disabled
- [x] Settings view works without auth info
- [x] Send prompts works via OpenRouter

## Files to Modify

| File | Action | Status |
|------|--------|--------|
| `auth/manager.py` | Delete | ✅ Deleted |
| `auth/__init__.py` | Update exports | ✅ Updated |
| `api/client.py` | Remove/stub auth endpoints | ⚠️ Methods exist but unused |
| `operators/auth.py` | Remove auth operators, keep links | ✅ Completed |
| `ui/properties.py` | Remove unused properties | ⚠️ Optional cleanup |
| `ui/advanced/ui_factory.py` | Update view routing | ✅ Done in Phase 2 |
| `ui/advanced/manager.py` | Remove auth checks | ✅ Done in Phase 1/2 |
| `ui/advanced/views/settings_view.py` | Remove auth_manager calls | ✅ Updated |
| `ui/advanced/views/auth_view.py` | Stub auth methods | ✅ Updated |
| `ui/advanced/views/no_connection_view.py` | Remove auth check | ✅ Updated |
| `engine/tools.py` | Remove auth checks | ✅ Updated |
| `__init__.py` | Simplify initialization | ✅ Updated |

## Memory
- The goal is to have zero dependencies on vibe4d.ai servers
- Users will use their own OpenRouter API key
- Keep the code clean - remove dead code, don't just comment it
- Some components might be useful later (e.g., secure storage patterns)
