# Replace vibe4d.ai Backend with OpenRouter

## Description
This todo tracks replacing the vibe4d.ai backend with OpenRouter, allowing users to bring their own API key and use any LLM available on OpenRouter (Claude, GPT-4, Llama, Mistral, etc.). The extension should work exactly as it does now but use the user's own OpenRouter API key instead of vibe4d.ai authentication.

**Current Architecture:**
```
[Blender Addon] → [vibe4d.ai Backend] → [OpenAI/Anthropic APIs]
                  (license required)    (paid by vibe4d)
```

**Target Architecture:**
```
[Blender Addon] → [OpenRouter API] → [Any LLM]
                  (user's API key)   (paid by user)
```

**Key Changes:**
1. Replace WebSocket connection to vibe4d.ai with OpenRouter API calls
2. Replace license key auth with OpenRouter API key input
3. Remove usage tracking (OpenRouter handles billing)
4. Remove vibe4d-specific image upload/download (or make optional)
5. Keep all Blender integration, tools, and UI

**OpenRouter API:**
- Base URL: `https://openrouter.ai/api/v1`
- Auth: `Authorization: Bearer <API_KEY>`
- Compatible with OpenAI API format
- Docs: https://openrouter.ai/docs

**CRITICAL: Mark items complete with checkbox when completed. NEVER REMOVE COMPLETED TASKS.**

## Phase Overview
- [ ] **Phase 1: OpenRouter Integration** - Add OpenRouter API client, replace LLM calls
- [ ] **Phase 2: Settings & Configuration** - API key input, model selection from OpenRouter
- [ ] **Phase 3: Remove vibe4d Dependencies** - Remove auth, license checks, usage tracking
- [ ] **Phase 4: Image Handling & Cleanup** - Handle image features, clean up unused code

## Phase 1: OpenRouter Integration
- [ ] Create OpenRouter API client
  - [ ] Create `api/openrouter_client.py`
  - [ ] Implement chat completion endpoint
  - [ ] Handle streaming responses
  - [ ] Support tool calls (function calling)
- [ ] Update request builder for OpenRouter format
  - [ ] Modify `llm/request_builder.py` or create new builder
  - [ ] Format messages for OpenRouter/OpenAI format
  - [ ] Include system prompts and tool definitions
- [ ] Replace WebSocket with HTTP streaming
  - [ ] OpenRouter uses SSE (Server-Sent Events) not WebSocket
  - [ ] Update `api/websocket_client.py` or create new streaming client
  - [ ] Handle streaming response parsing

## Phase 2: Settings & Configuration
- [ ] Add OpenRouter API key setting
  - [ ] Add to Settings view UI
  - [ ] Store securely in storage.py
  - [ ] Validate API key on save
- [ ] Update model selection
  - [ ] Fetch available models from OpenRouter (or use static list)
  - [ ] Update dropdown in main view
  - [ ] Map display names to OpenRouter model IDs
- [ ] Remove license key input
  - [ ] Remove AUTH view or repurpose for API key entry
  - [ ] Update startup flow

## Phase 3: Remove vibe4d Dependencies
- [ ] Remove/bypass auth manager
  - [ ] `auth/manager.py` - simplify or remove
  - [ ] Remove license verification
  - [ ] Remove token validation
- [ ] Remove usage tracking
  - [ ] Remove usage API calls
  - [ ] Remove usage display in settings
- [ ] Update UI flow
  - [ ] Skip AUTH view (or repurpose)
  - [ ] Start in MAIN view if API key configured
  - [ ] Show API key setup if not configured

## Phase 4: Image Handling & Cleanup
- [ ] Handle image features
  - [ ] Viewport/render capture - keep locally
  - [ ] Image upload to vibe4d - remove or replace
  - [ ] Decide: base64 in prompts vs external upload
- [ ] Clean up unused code
  - [ ] Remove vibe4d-specific operators
  - [ ] Remove unused properties
  - [ ] Update no-connection view
- [ ] Testing
  - [ ] Test with various OpenRouter models
  - [ ] Test tool calling works
  - [ ] Test code execution
  - [ ] Test streaming responses

## Memory
- OpenRouter uses OpenAI-compatible API format
- Tool calling format should be similar to current implementation
- OpenRouter supports streaming via SSE (`stream: true`)
- Image handling: Can send base64 images in messages for vision models
- Models available: claude-3-opus, gpt-4-turbo, llama-3, mistral-large, etc.
- The current system prompt and tool definitions should work with minimal changes
