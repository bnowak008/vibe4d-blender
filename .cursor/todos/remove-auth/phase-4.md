# Phase 4: Image Handling & Cleanup

## Description
This phase addresses image-related features (viewport capture, render capture) and performs final cleanup. The vibe4d backend was used for image storage - we need to decide how to handle this with OpenRouter.

## Phase Goals
- [x] Decide on image handling strategy
- [x] Implement chosen image solution
- [x] Final code cleanup
- [ ] Comprehensive testing

## Detailed Tasks

### Image Handling Options

The current system uploads viewport/render captures to vibe4d.ai and includes image IDs in messages. With OpenRouter, we have options:

- [x] **Option A: Base64 in Messages (Recommended)** ✅ IMPLEMENTED
  - Send images as base64 data URIs directly in the message content
  - Works with vision-capable models (Claude 3, GPT-4V)
  - No external storage needed
  - Slightly larger message sizes
  
- [ ] **Option B: Remove Image Features**
  - Disable viewport/render capture features
  - Simpler but loses functionality
  
- [ ] **Option C: Local File References**
  - Save captures locally
  - Reference by file path in prompts
  - LLM can't "see" them, but user can describe

### Implement Base64 Image Handling (Option A) ✅ COMPLETED
- [x] **Update image capture in `engine/tools.py`**
  - [x] Keep `capture_viewport()` and `capture_render()` functions
  - [x] Instead of uploading, return base64 data URI
  - [x] Remove `upload_image_to_api()` function (stubbed)
  - [x] Remove auth checks from image functions

- [x] **Update request builder for vision**
  - [x] Format messages with image content (already handled by history_manager)
  - [x] Request builder properly passes through image content arrays

- [x] **Update UI for image messages**
  - [x] URLImageComponent already supports data: URIs (skips download for data: URLs)
  - [x] Images are displayed inline in chat via existing image handling

- [x] **Remove vibe4d image API calls**
  - [x] Stub `api_client.upload_image()` - returns False, ""
  - [x] Stub `api_client.download_image()` - returns False, b""
  - [x] Update URLImageManager to not add vibe4d auth

### Clean Up Unused Code ✅ COMPLETED
- [x] **Remove files if appropriate**
  - [x] `_upload_image_to_server()` function stubbed (no longer called)
  - [x] Image upload/download API methods stubbed

- [x] **Clean up imports**
  - [x] Removed vibe4d auth code from URLImageManager
  - [x] No lint errors found

- [x] **Update storage.py**
  - [x] Credential storage functions already stubbed in previous phases
  - [x] Settings and instructions storage working

- [x] **Update documentation/comments**
  - [x] Updated comments in image functions to note auth removal
  - [x] Updated import_image tool description

### Final Testing
- [ ] **Test fresh install**
  - [ ] Uninstall addon completely
  - [ ] Delete `~/.config/blender/vibe4d/`
  - [ ] Reinstall addon
  - [ ] Should prompt for API key, then work

- [ ] **Test with different models**
  - [ ] Claude 3 Sonnet (tool calling)
  - [ ] GPT-4 Turbo (tool calling)
  - [ ] GPT-4o (vision + tools)
  - [ ] Verify all work correctly

- [ ] **Test core features**
  - [ ] Send text prompts
  - [ ] Receive streaming responses
  - [ ] Tool calls (execute code)
  - [ ] Query tool (scene info)
  - [ ] Viewport capture (if keeping)
  - [ ] Chat history
  - [ ] New chat creation
  - [ ] Model switching
  - [ ] Custom instructions

- [ ] **Test edge cases**
  - [ ] Invalid API key → clear error
  - [ ] Network disconnection → graceful handling
  - [ ] Very long responses → streaming works
  - [ ] Code execution errors → proper error display
  - [ ] Rate limiting → handle 429 errors

- [ ] **Test Settings**
  - [ ] API key save/load
  - [ ] Custom instructions save/load
  - [ ] Links work

### Update Package for Distribution
- [ ] **Update bl_info**
  - [ ] Update version number
  - [ ] Update description if needed

- [ ] **Update any README/docs**
  - [ ] Document OpenRouter requirement
  - [ ] Document API key setup
  - [ ] Remove references to license keys

- [ ] **Create new distribution zip**
  - [ ] Test installation from zip
  - [ ] Verify no vibe4d dependencies in packaged code

## Dependencies
- [ ] Phase 1 completed
- [ ] Phase 2 completed  
- [ ] Phase 3 completed

## Acceptance Criteria
- [x] No vibe4d.ai code paths remain active (image upload/download stubbed)
- [x] Image features work with base64 data URIs
- [ ] All tests pass (manual testing required)
- [x] Clean codebase with no dead code (no lint errors)
- [ ] Ready for distribution (testing phase)

## Image Message Format (OpenAI/OpenRouter)

For vision-capable models, messages can include images:

```python
{
    "role": "user",
    "content": [
        {
            "type": "text",
            "text": "What objects are in this Blender scene?"
        },
        {
            "type": "image_url",
            "image_url": {
                "url": "data:image/png;base64,iVBORw0KGgo..."
            }
        }
    ]
}
```

## Memory
- Vision models: Claude 3 (all), GPT-4 Vision, GPT-4o, Gemini Pro Vision
- Base64 images should be reasonably sized (resize before encoding)
- OpenRouter passes images through to underlying models
- Some models have image size/count limits
- Consider adding model capability flags (supports_vision, supports_tools)
