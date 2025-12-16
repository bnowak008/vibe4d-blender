# Testing Phase 1: Chainlit Bridge

## Prerequisites

1. Blender 4.4+ with Vibe4D addon installed
2. Python environment with Chainlit installed:
   ```bash
   pip install -r requirements.txt
   ```

## Testing Steps

### 1. Start Blender Bridge Server

In Blender, open the Python console and run:
```python
import bpy
bpy.ops.vibe4d.start_bridge()
```

Or use the operator from the UI (if available in the addon menu).

You should see in the console:
```
Bridge server started on localhost:8765
```

### 2. Start Chainlit App

In a terminal, navigate to the `chainlit_app` directory and run:
```bash
chainlit run app.py
```

The app should start and be available at `http://localhost:8000`

### 3. Test Connection

1. Open the Chainlit app in your browser
2. You should see a welcome message
3. The app should automatically check the connection and show:
   - ✅ "Connected to Blender X.X.X!" if the bridge is running
   - ❌ Error message if the bridge is not running

### 4. Test "Hello Blender" Command

In the Chainlit chat, type:
```
hello blender
```

You should receive a response like:
```
Hello from Blender 4.5.3!
```

### 5. Test Ping Command

The ping command is automatically tested on startup. You can also test it manually by checking the `/ping` endpoint:
```bash
curl http://localhost:8765/ping
```

Expected response:
```json
{
  "status": "ok",
  "blender_version": "4.5.3",
  "bridge_version": "1.0.0"
}
```

### 6. Stop Bridge Server

In Blender Python console:
```python
bpy.ops.vibe4d.stop_bridge()
```

## Troubleshooting

### Bridge won't start
- Check if port 8765 is already in use
- Check Blender console for error messages
- Try changing the port in the operator

### Chainlit can't connect
- Verify the bridge server is running (test with curl)
- Check firewall settings
- Verify the URL in `chainlit_app/app.py` matches the bridge server address

### Commands timeout
- Some operations may take longer than 30 seconds
- Check Blender console for errors
- Verify Blender is not frozen (UI should remain responsive)

