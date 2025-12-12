# Phase 2: Settings & Configuration

## Description
This phase adds OpenRouter configuration to the addon - allowing users to enter their API key, select models, and configure the LLM connection. The Settings view will be updated to include API key management instead of vibe4d user info.

## Phase Goals
- [x] Add OpenRouter API key input and storage
- [x] Update model selection with OpenRouter models
- [x] Create simple onboarding for first-time setup
- [x] Validate API key and show connection status

## Detailed Tasks

### Add API Key Storage
- [x] **Update `utils/storage.py`**
  - [x] Add `save_api_key(api_key: str)` method
  - [x] Add `load_api_key() -> Optional[str]` method
  - [x] Add `clear_api_key()` method
  - [x] Store in `~/.config/blender/vibe4d/api_key.json` (or similar)
  - [x] Consider basic obfuscation (not encryption, just not plaintext)

- [x] **Update `ui/properties.py`**
  - [x] Add `WindowManager.vibe4d_api_key` property (or Scene)
  - [x] Add `WindowManager.vibe4d_api_key_valid` boolean
  - [x] Keep for runtime, don't persist in .blend file

### Update Settings View
- [x] **Modify `ui/advanced/views/settings_view.py`**
  - [x] Remove user info section (email, plan, usage)
  - [x] Remove logout button
  - [x] Remove "Manage subscription" link
  
- [x] **Add API Configuration section**
  - [x] Section title: "OpenRouter Configuration" or "LLM Configuration"
  - [x] API Key input field (password-style, masked)
  - [x] "Save" button to store API key
  - [x] Status indicator (Valid ✓ / Invalid ✗ / Not Set)
  - [x] Link to "Get API Key ↗" (opens openrouter.ai)

- [x] **Keep existing sections**
  - [x] Custom Instructions section (unchanged)
  - [x] Vibe4D Links section (or rename to just "Links")

### Update Model Selection
- [x] **Define available models**
  - [x] Create model list in `llm/models.py` or similar:
  ```python
  OPENROUTER_MODELS = [
      {"id": "anthropic/claude-3-opus", "name": "Claude 3 Opus", "supports_tools": True},
      {"id": "anthropic/claude-3-sonnet", "name": "Claude 3 Sonnet", "supports_tools": True},
      {"id": "openai/gpt-4-turbo", "name": "GPT-4 Turbo", "supports_tools": True},
      {"id": "openai/gpt-4o", "name": "GPT-4o", "supports_tools": True},
      {"id": "meta-llama/llama-3-70b-instruct", "name": "Llama 3 70B", "supports_tools": False},
      {"id": "mistralai/mistral-large", "name": "Mistral Large", "supports_tools": True},
  ]
  ```

- [x] **Update model dropdown in Main View**
  - [x] Modify `ui/advanced/views/main_view.py`
  - [x] Load models from the model list
  - [x] Store selected model ID (not display name) in scene property
  - [x] Filter to only show models that support tools (optional)

- [ ] **Optional: Fetch models from OpenRouter**
  - [ ] GET `https://openrouter.ai/api/v1/models`
  - [ ] Cache the response
  - [ ] Filter for models supporting function calling

### Create First-Time Setup Flow
- [x] **Modify startup behavior**
  - [x] Check if API key is configured
  - [x] If not configured → show setup prompt or settings view
  - [x] If configured → go to MAIN view

- [ ] **Option A: Repurpose AUTH view**
  - [ ] Change "Enter license key" to "Enter OpenRouter API Key"
  - [ ] Update welcome text
  - [ ] Link to OpenRouter signup instead of Gumroad

- [x] **Option B: Inline prompt in MAIN view**
  - [x] Show banner/message if no API key
  - [x] "Configure API Key in Settings" button
  - [x] Less intrusive than blocking view

### API Key Validation
- [x] **Add validation method to OpenRouter client**
  ```python
  def validate_api_key(self, api_key: str) -> Tuple[bool, str]:
      # Try a simple API call (e.g., list models)
      # Return (True, "") or (False, "error message")
  ```

- [x] **Validate on save in Settings**
  - [x] Show loading indicator during validation
  - [x] Show success/error message
  - [x] Only save if valid (or warn if saving invalid)

- [x] **Validate on addon startup**
  - [x] Quick validation check
  - [x] Update `vibe4d_api_key_valid` property
  - [x] Show warning if invalid

## Dependencies
- [x] Phase 1 completed (OpenRouter client exists)

## Acceptance Criteria
- [x] Users can enter and save their OpenRouter API key
- [x] API key is persisted between Blender sessions
- [x] Model selection shows OpenRouter models
- [x] Invalid API key shows clear error message
- [x] First-time users are guided to configure API key
- [x] Settings view looks clean without auth clutter

## UI Mockup - Settings View

```
┌─────────────────────────────────────┐
│  ← Back                             │
│                                     │
│  LLM Configuration                  │
│  ┌─────────────────────────────────┐│
│  │ API Key: ••••••••••••••sk-1234 ││
│  │ [Save]                    ✓ Valid│
│  │ Get API Key ↗                   ││
│  └─────────────────────────────────┘│
│                                     │
│  Custom instruction                 │
│  ┌─────────────────────────────────┐│
│  │ Type your instructions here...  ││
│  └─────────────────────────────────┘│
│                                     │
│  Links                              │
│  Github ↗                           │
│  Website ↗                          │
│  Discord ↗                          │
└─────────────────────────────────────┘
```

## Memory
- OpenRouter API keys start with `sk-or-` typically
- API key should NOT be stored in .blend files (security risk)
- Consider showing last 4 chars of API key for user reference
- OpenRouter has a free tier with some models
- The `/models` endpoint doesn't require auth, can use for model list
