# Vibe4D Chainlit Application

This is the Chainlit-based UI for the Vibe4D Blender addon. It provides a modern web interface for interacting with the AI assistant.

## Setup

1. **Install dependencies:**
```bash
pip install -r requirements.txt
```

This installs:
- `chainlit` - The web UI framework
- `httpx` - HTTP client for bridge communication
- `openai` - OpenAI-compatible API client for OpenRouter

2. **Make sure Blender is running** with the Vibe4D addon enabled and the bridge server is started.

## Usage

### Quick Start (Recommended)

Use the "Open Vibe4D AI Assistant" button in Blender's Vibe4D panel. This will automatically:
- Start the bridge server
- Launch Chainlit
- Open your browser

### Manual Start

1. **Start Blender** and enable the Vibe4D addon
2. **Start the bridge server** in Blender:
   - Use the Vibe4D panel: Click "Start Bridge"
   - Or in Python console: `bpy.ops.vibe4d.start_bridge()`
3. **Run Chainlit:**
   ```bash
   chainlit run app.py
   ```
4. **Open browser** to `http://localhost:8000`

## Features

### Settings

Click the gear icon (⚙️) in the Chainlit UI to configure:
- **Model**: Select from available OpenRouter models
- **Temperature**: Control AI creativity (0.0-2.0)
- **OpenRouter API Key**: Your API key (or set `OPENROUTER_API_KEY` env var)
- **Custom Instructions**: Additional instructions for the AI

Settings are automatically saved to Blender's persistent storage.

### Chat Features

- **Markdown Support**: Rich text formatting
- **Code Blocks**: Syntax-highlighted code
- **Image Display**: Viewport and render captures
- **History**: Chat history preserved in session
- **Tool Calls**: See AI tool execution in real-time

## Bridge Server

The bridge server runs on `http://localhost:8765` by default. It handles:
- Tool execution in Blender
- Scene context gathering
- Settings persistence
- Image capture and rendering

You can change the bridge port in Blender's operator settings if needed.

## Architecture

```
┌─────────────┐         HTTP          ┌──────────────┐
│   Chainlit │ ◄──────────────────► │   Bridge    │
│   (Web UI)  │   localhost:8765      │   Server    │
└─────────────┘                       └──────┬───────┘
                                             │
                                             ▼
                                      ┌─────────────┐
                                      │   Blender   │
                                      │    (bpy)    │
                                      └─────────────┘
```

## Troubleshooting

### "Cannot connect to Blender"
- Make sure the bridge server is running
- Check Blender console for errors
- Verify bridge is on `localhost:8765`

### "OpenRouter API key not configured"
- Set it in Chainlit settings (gear icon)
- Or set `OPENROUTER_API_KEY` environment variable
- Restart Chainlit after setting env var

### Chainlit won't start
- Check Python version: `python --version` (needs 3.10+)
- Verify installation: `python -m pip list | grep chainlit`
- Check for port conflicts (default: 8000)

