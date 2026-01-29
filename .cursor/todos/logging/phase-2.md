# Phase 2: Configuration & Persistence - Logging Improvement

## Description
Expose logging controls to the user and ensure settings are respected and persisted. 
Users should be able to control verbosity and manage storage usage (by disabling file logging if desired).

## Phase Goals
- [ ] Add UI controls for logging in Settings.
- [ ] Connect Settings to `LoggerManager`.
- [ ] Ensure settings persist across Blender restarts.

## Detailed Tasks
- [ ] **Settings UI (`SettingsView`)**
  - [ ] Add `Dropdown` for Log Level (DEBUG, INFO, WARNING, ERROR).
  - [ ] Add `Checkbox` for "Enable File Logging".
  - [ ] Add `Button` to "Open Log Directory".
- [ ] **Settings Storage**
  - [ ] Update `utils/settings_manager.py` (or `storage.py`) to include logging preferences.
  - [ ] Define defaults (INFO level, File Logging Enabled).
- [ ] **Dynamic Reconfiguration**
  - [ ] Add method to `LoggerManager` to `update_config(settings)`.
  - [ ] Call `update_config` when settings change in UI.
  - [ ] Call `update_config` on addon startup after loading settings.

## Dependencies
- Phase 1 completion.
- `ui/advanced` components.

## Acceptance Criteria
- [ ] User can change log level in UI, and it immediately affects output.
- [ ] User can disable file logging.
- [ ] "Open Log Directory" opens the correct folder in OS file explorer.
- [ ] Settings are saved and restored on restart.

## Memory
- Blender's `bpy.ops.wm.path_open` or `webbrowser` or `subprocess` can be used to open folders.

