# Testing Vibe4D Blender Addon

## Building the Addon

### Option 1: Using the Build Script (Recommended)

```bash
cd /home/bnowak/repos/vibe4d-blender
python3 build.py
```

This will create `dist/vibe4d.zip` ready for installation.

### Option 2: Manual Build

1. Create a zip file containing all addon files (excluding `.git`, `__pycache__`, `.cursor`, etc.)
2. The zip should contain the root directory structure (all `.py` files, `fonts/`, `ui/`, etc.)
3. Save as `dist/vibe4d.zip`

## Installing in Blender

1. **Open Blender 4.4+**
   - The addon requires Blender 4.4 or later

2. **Install the Addon**
   - Go to `Edit > Preferences > Add-ons`
   - Click `Install...` button
   - Select `dist/vibe4d.zip`
   - The addon should appear in the list

3. **Enable the Addon**
   - Check the checkbox next to "Vibe4D"
   - The addon should now be active

## Testing OpenRouter Integration

### Initial Setup

1. **Get an OpenRouter API Key**
   - Go to https://openrouter.ai/
   - Sign up/login
   - Create an API key in your dashboard
   - Copy the API key

2. **Configure in Blender**
   - The addon should show a settings view (or main view if API key already set)
   - Enter your OpenRouter API key
   - Select a model (e.g., `anthropic/claude-3-opus`, `openai/gpt-4-turbo`, `openai/gpt-4o`)

### Testing Core Features

#### 1. Basic Chat
- Send a text message
- Verify streaming response works
- Check that messages appear in chat history

#### 2. Tool Calling
- Ask the AI to execute code: "Create a cube at position (2, 0, 0)"
- Verify code execution works
- Check console output

#### 3. Query Tool
- Ask: "What objects are in the scene?"
- Verify the AI can query scene data

#### 4. Image Features (Vision Models)
- Use a vision-capable model (e.g., `openai/gpt-4o`, `anthropic/claude-3-opus`)
- Ask: "Capture the viewport and describe what you see"
- Verify:
  - Viewport capture works
  - Image is sent as base64 data URI
  - AI can see and describe the image

#### 5. Render Capture
- Ask: "Render the scene and show me the result"
- Verify render capture and display

#### 6. Model Switching
- Switch between different models in settings
- Verify each model works correctly

#### 7. Custom Instructions
- Add custom instructions in settings
- Verify they're applied to conversations

### Testing Edge Cases

1. **Invalid API Key**
   - Enter an invalid API key
   - Verify clear error message appears

2. **Network Issues**
   - Disconnect internet
   - Try to send a message
   - Verify graceful error handling

3. **Rate Limiting**
   - Send many requests quickly
   - Verify 429 errors are handled properly

4. **Long Responses**
   - Ask for a very long response
   - Verify streaming works correctly

5. **Code Execution Errors**
   - Ask AI to execute invalid code
   - Verify error is displayed properly

## Development Testing

### Quick Reload (Without Reinstalling)

If you're actively developing, you can reload the addon:

1. In Blender, go to `Edit > Preferences > Add-ons`
2. Find "Vibe4D" in the list
3. Click the refresh/reload button (if available)
4. Or disable and re-enable the addon

### Viewing Logs

Blender console output:
- On Linux: Run Blender from terminal to see console output
- On Windows: Check Blender's console window
- On macOS: Check Console.app or run from terminal

Look for log messages prefixed with the addon's logger.

### Common Issues

1. **Addon doesn't appear**
   - Check Blender version (needs 4.4+)
   - Check console for import errors
   - Verify all files are in the zip

2. **API key not saving**
   - Check file permissions in `~/.config/blender/vibe4d/`
   - Check console for storage errors

3. **Images not working**
   - Verify you're using a vision-capable model
   - Check console for image encoding errors
   - Verify base64 data URI format

4. **Tool calls not working**
   - Check console for tool execution errors
   - Verify OpenRouter supports tool calling for your model
   - Check that tools are properly defined in request

## Testing Checklist

- [ ] Addon installs successfully
- [ ] API key can be entered and saved
- [ ] Basic chat works with streaming
- [ ] Tool calling (execute code) works
- [ ] Query tool works
- [ ] Viewport capture works
- [ ] Render capture works
- [ ] Images are sent to vision models
- [ ] Model switching works
- [ ] Custom instructions work
- [ ] Chat history persists
- [ ] Error handling works (invalid key, network issues)
- [ ] No vibe4d.ai dependencies remain active

## Notes

- The addon now uses OpenRouter instead of vibe4d.ai backend
- Images are sent as base64 data URIs (no external upload)
- All auth/license checks have been removed
- Users need their own OpenRouter API key

