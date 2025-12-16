# Vibe4D for Blender

**The Ultimate Blender AI Assistant**

Vibe4D is an AI-powered assistant addon for Blender that provides a modern web-based chat interface. The addon uses Chainlit for the UI and communicates with Blender through a bridge server.

## Features

- **Modern Web UI**: Powered by Chainlit with markdown support, history, and element rendering
- **Deep Blender Integration**: AI can introspect and manipulate scenes through tools
- **Tool Calling**: AI can execute Python code, capture viewports, render scenes, and query scene data
- **Settings Management**: Configure models, API keys, temperature, and custom instructions through the web UI

## Architecture

Vibe4D uses a two-process architecture:
1. **Blender Process**: Runs the bridge server that exposes Blender functionality via HTTP
2. **Chainlit Process**: Runs the web UI and communicates with Blender through the bridge

## Getting Started

### 1. Install the Addon

1. Go to `Edit > Preferences > Add-ons > Install...`
2. Select the `vibe4d.zip` file
3. Enable the "Vibe4D" addon

### 2. Install Chainlit

Install Chainlit in your Python environment (the same Python that Blender uses):

```bash
# Find Blender's Python executable (usually in Blender installation directory)
# Then install Chainlit:
python -m pip install chainlit httpx openai
```

Or if you have the addon source:

```bash
cd chainlit_app
pip install -r requirements.txt
```

### 3. Configure OpenRouter API Key

1. Create an OpenRouter API key at [https://openrouter.ai/keys](https://openrouter.ai/keys)
2. You can configure it in the Chainlit UI settings (click the gear icon) or set the `OPENROUTER_API_KEY` environment variable

### 4. Launch Vibe4D

1. In Blender, open the 3D Viewport
2. Open the Sidebar (press `N` if hidden)
3. Go to the "Vibe4D" tab
4. Click "Open Vibe4D AI Assistant"

This will:
- Start the bridge server (if not already running)
- Launch the Chainlit web UI
- Open your browser to `http://localhost:8000`

### 5. Start Chatting!

The AI assistant can help you with:
- Creating and modifying 3D objects
- Working with materials and textures
- Scene organization and hierarchy
- Code execution in Blender
- Viewport and render captures

## Manual Setup (Alternative)

If you prefer to start things manually:

1. **Start Bridge Server in Blender:**
   ```python
   import bpy
   bpy.ops.vibe4d.start_bridge()
   ```

2. **Start Chainlit App:**
   ```bash
   cd chainlit_app
   chainlit run app.py
   ```

3. **Open Browser:**
   Navigate to `http://localhost:8000`

## Available Tools

The AI has access to these Blender tools:
- `execute` - Execute Python code in Blender
- `scene_context` - Get comprehensive scene overview
- `viewport` - Capture 3D viewport as image
- `see_render` - Render scene and return image
- `list_objects` - List scene objects with filters
- `get_object` - Get detailed object information
- `list_materials` - List materials in scene
- `get_material` - Get detailed material information
- `scene_hierarchy` - Get collection and object hierarchy
- `find_related` - Find objects by relationships

## Settings

Configure settings in the Chainlit UI (click the gear icon):
- **Model**: Select from available OpenRouter models (GPT-4, Claude, etc.)
- **Temperature**: Control creativity/randomness (0.0-2.0)
- **OpenRouter API Key**: Your API key for OpenRouter
- **Custom Instructions**: Additional instructions for the AI

## Requirements

- **Blender**: 4.4 or later (tested with 4.5.3)
- **Python**: 3.10+ (comes with Blender)
- **Chainlit**: 1.0.0+
- **OpenRouter API Key**: Get one at [openrouter.ai](https://openrouter.ai)

## Troubleshooting

### Chainlit won't start
- Make sure Chainlit is installed: `python -m pip install chainlit`
- Check that you're using the same Python that Blender uses

### Can't connect to Blender
- Make sure the bridge server is running (check the Vibe4D panel in Blender)
- Verify the bridge is running on `localhost:8765`

### API key not working
- Verify your OpenRouter API key is correct
- Check that you have credits/balance on OpenRouter
- Make sure the key is set in Chainlit settings or as `OPENROUTER_API_KEY` environment variable

## Contact

* [hi@emalakai.com](mailto:hi@emalakai.com)
* [Twitter](https://x.com/thevibe4d)
* [Discord](https://discord.gg/dXAN23NwkM)
* [Gumroad](https://vibe4d.gumroad.com/l/blender)
* [Website](https://vibe4d.com)
