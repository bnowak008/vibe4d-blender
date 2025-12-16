"""
Chainlit application for Vibe4D Blender addon.

This is the main Chainlit application that provides the chat UI and communicates
with the Blender process via the bridge server.
"""

import chainlit as cl
import httpx
import json
import os
import logging
import hashlib
import time
from typing import Optional, Dict, Any, List
from openai import OpenAI

logger = logging.getLogger(__name__)

if not hasattr(cl.input_widget, "TextArea") and hasattr(cl.input_widget, "TextInput"):
    cl.input_widget.TextArea = cl.input_widget.TextInput

BRIDGE_URL = "http://localhost:8765"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
OPENROUTER_MODELS_URL = "https://openrouter.ai/api/v1/models"
DEFAULT_MODEL = "mistralai/ministral-14b-2512"

FALLBACK_MODELS = [
    "mistralai/devstral-2512",
    "mistralai/ministral-14b-2512",
    "moonshotai/kimi-k2-thinking",
    "deepseek/deepseek-v3.2",
    "minimax/minimax-m2",
    "qwen/qwen3-vl-30b-a3b-instruct",
    "z-ai/glm-4.6",
]

_OPENROUTER_MODELS_CACHE: Dict[str, Any] = {"key_fingerprint": None, "ts": 0.0, "models": []}


def _fingerprint_api_key(api_key: str) -> str:
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()[:12]


def _extract_openrouter_model_ids(models_payload: Dict[str, Any]) -> List[str]:
    data = models_payload.get("data", [])
    model_ids: List[str] = []
    for entry in data:
        model_id = entry.get("id")
        if not model_id:
            continue

        supported_parameters = entry.get("supported_parameters") or []
        if supported_parameters and "tools" not in supported_parameters:
            continue

        architecture = entry.get("architecture") or {}
        output_modalities = architecture.get("output_modalities") or []
        if output_modalities and "text" not in output_modalities:
            continue

        model_ids.append(model_id)

    model_ids = sorted(set(model_ids))
    if DEFAULT_MODEL in model_ids:
        model_ids.remove(DEFAULT_MODEL)
        model_ids.insert(0, DEFAULT_MODEL)
    return model_ids


async def get_available_openrouter_models(api_key: str, cache_ttl_seconds: int = 6 * 60 * 60) -> List[str]:
    if not api_key:
        return []

    now = time.time()
    key_fingerprint = _fingerprint_api_key(api_key)
    if (
        _OPENROUTER_MODELS_CACHE.get("key_fingerprint") == key_fingerprint
        and (now - float(_OPENROUTER_MODELS_CACHE.get("ts", 0.0))) < cache_ttl_seconds
        and _OPENROUTER_MODELS_CACHE.get("models")
    ):
        return list(_OPENROUTER_MODELS_CACHE["models"])

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(
                OPENROUTER_MODELS_URL,
                headers={"Authorization": f"Bearer {api_key}"},
            )
            response.raise_for_status()
            models = _extract_openrouter_model_ids(response.json())
    except Exception as e:
        logger.warning("Failed to fetch OpenRouter models: %s", e)
        return []

    _OPENROUTER_MODELS_CACHE["key_fingerprint"] = key_fingerprint
    _OPENROUTER_MODELS_CACHE["ts"] = now
    _OPENROUTER_MODELS_CACHE["models"] = models
    return list(models)


class BlenderBridgeClient:
    """Client for communicating with the Blender bridge server."""

    def __init__(self, base_url: str = BRIDGE_URL):
        self.base_url = base_url
        self.client = httpx.Client(timeout=30.0)

    def ping(self) -> dict:
        """Check if the bridge server is running."""
        try:
            response = self.client.get(f"{self.base_url}/ping")
            response.raise_for_status()
            return response.json()
        except Exception as e:
            return {"status": "error", "result": str(e)}

    def send_command(self, command: str, args: dict = None) -> dict:
        """Send a command to the Blender bridge."""
        if args is None:
            args = {}

        try:
            payload = {"command": command, "args": args}
            response = self.client.post(
                f"{self.base_url}/",
                json=payload,
                headers={"Content-Type": "application/json"}
            )
            response.raise_for_status()
            return response.json()
        except httpx.ConnectError:
            return {"status": "error", "result": "Cannot connect to Blender. Is the bridge server running?"}
        except Exception as e:
            return {"status": "error", "result": str(e)}

    def get_context(self) -> dict:
        """Get scene context from Blender."""
        return self.send_command("get_context")

    def get_settings(self) -> dict:
        """Get settings (model, custom instructions) from Blender."""
        return self.send_command("get_settings")

    def save_settings(self, settings: dict) -> dict:
        """Save settings to Blender."""
        return self.send_command("save_settings", {"settings": settings})

    def save_custom_instruction(self, instruction: str) -> dict:
        """Save custom instruction to Blender."""
        return self.send_command("save_custom_instruction", {"instruction": instruction})

    def execute_tool(self, tool_name: str, arguments: dict) -> dict:
        """Execute a tool call in Blender."""
        return self.send_command("tool_call", {
            "tool_name": tool_name,
            "arguments": arguments
        })

    def close(self):
        """Close the HTTP client."""
        self.client.close()


bridge_client = BlenderBridgeClient()


def get_openrouter_client() -> Optional[OpenAI]:
    """Get OpenRouter client with API key from environment or Chainlit settings."""
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        api_key = cl.user_session.get("openrouter_api_key")
    
    if not api_key:
        return None
    
    return OpenAI(
        base_url=OPENROUTER_BASE_URL,
        api_key=api_key,
        default_headers={
            "HTTP-Referer": "https://github.com/vibe4d/blender-addon",
            "X-Title": "Vibe4D Blender Addon"
        }
    )


@cl.on_settings_update
async def on_settings_update(settings: Dict[str, Any]):
    """Handle settings updates from Chainlit UI."""
    logger.info(f"Settings update received: {list(settings.keys())}")
    
    model = settings.get("model", DEFAULT_MODEL)
    temperature = settings.get("temperature", 0.7)
    api_key = settings.get("openrouter_api_key", "")
    custom_instruction = settings.get("custom_instruction", "")
    
    # Always save API key (even if empty, to clear it)
    if api_key or "openrouter_api_key" in settings:
        logger.info(f"API key setting received, length: {len(api_key)}")
        cl.user_session.set("openrouter_api_key", api_key)
        if api_key:
            os.environ["OPENROUTER_API_KEY"] = api_key
            available_models = await get_available_openrouter_models(api_key)
            if not available_models:
                available_models = list(FALLBACK_MODELS)
            cl.user_session.set("available_models", available_models)
            logger.info(f"Available models updated: {len(available_models)} models")

            if model not in available_models and DEFAULT_MODEL in available_models:
                model = DEFAULT_MODEL

    cl.user_session.set("model", model)
    cl.user_session.set("temperature", temperature)
    
    if custom_instruction:
        cl.user_session.set("custom_instruction", custom_instruction)
    
    ping_result = bridge_client.ping()
    if ping_result.get("status") == "ok":
        save_result = bridge_client.save_settings({
            "model": model,
            "custom_instruction": custom_instruction,
            "openrouter_api_key": api_key
        })
        
        if save_result.get("status") == "success":
            logger.info(f"Settings saved: model={model}, api_key={'*' * 10 if api_key else 'not set'}")
        else:
            logger.error(f"Failed to save settings: {save_result.get('result')}")
    else:
        logger.warning("Bridge not available to save settings")


def build_system_prompt(custom_instruction: str = "", scene_context: Optional[Dict[str, Any]] = None, blender_version: str = "4.5") -> str:
    """Build the system prompt for the LLM."""
    parts = [
        f"You are a helpful AI assistant for Blender {blender_version}, a 3D modeling and animation software.",
        "You can help users create, modify, and manipulate 3D scenes, objects, materials, and animations.",
        "You have access to tools to interact with Blender."
    ]
    
    parts.append(f"""
CRITICAL - Blender {blender_version} API Guidelines:
1. ALWAYS use bpy.context.temp_override() for operators requiring specific context (object mode, edit mode, etc.)
2. For smooth shading, use: obj.data.polygons.foreach_set('use_smooth', [True] * len(obj.data.polygons)) instead of bpy.ops.object.shade_smooth()
3. For applying transforms, select and make object active first, or use object.matrix_world manipulation
4. Check if objects/materials exist before accessing: if 'ObjectName' in bpy.data.objects
5. Use obj.select_set(True/False) instead of bpy.ops.object.select_all() when possible
6. Validate list indices before accessing: if index < len(collection)
7. Many operators have changed parameters in Blender 4.x - when in doubt, use minimal parameters
8. For edit mode operations, ensure proper mode switching: bpy.ops.object.mode_set(mode='EDIT')
9. Avoid deprecated parameters - if an operator fails with 'keyword unrecognized', retry without that parameter
10. bpy_prop_collection has NO .clear() method! To clear: while len(collection) > 0: collection.remove(collection[0])
11. NodeSocketShader has NO default_value! Only value sockets (NodeSocketColor, NodeSocketFloat, NodeSocketVector) have default_value
12. To clear material slots: while obj.data.materials: obj.data.materials.pop()
13. Check socket type before setting default_value: if hasattr(socket, 'default_value')
14. Object rotation uses rotation_euler or rotation_quaternion, NOT rotation! Example: obj.rotation_euler = (0, 0, 1.57)
15. Shader node inputs use exact names. Principled BSDF: inputs["Base Color"], inputs["Roughness"], inputs["Metallic"] - check node.inputs.keys() if unsure
16. Always verify variable names are consistent - double-check for typos before executing
17. Mesh select mode enum values are SHORT: 'VERT' (not VERTICES), 'EDGE' (not EDGES), 'FACE' (not FACES)
18. Common short enums: 'LOC'/'ROT'/'SCALE', 'POS'/'NEG', 'X'/'Y'/'Z', 'ADD'/'SUBTRACT'/'MULTIPLY'
19. node_tree.links.new() requires BOTH parameters: links.new(output_socket, input_socket) e.g., links.new(node1.outputs["BSDF"], node2.inputs["Surface"])""")
    
    if custom_instruction:
        parts.append(f"\nCustom instructions:\n{custom_instruction}")
    
    if scene_context:
        try:
            context_str = json.dumps(scene_context, indent=2)
            parts.append(f"\nCurrent Blender scene context:\n{context_str}")
        except Exception:
            pass
    
    return "\n".join(parts)


def get_blender_tools() -> List[Dict[str, Any]]:
    """Get the list of Blender tools in OpenAI format."""
    return [
        {
            "type": "function",
            "function": {
                "name": "execute",
                "description": "Execute Python code in Blender. The bpy module is available. Code runs with a 3D viewport context override. For operators that need specific context (edit mode, object selection), use bpy.context.temp_override() or ensure proper mode/selection first. Prefer direct data manipulation (obj.location, obj.data.polygons) over operators when possible. Check existence before accessing (if 'name' in bpy.data.objects). Validate indices before collection access.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "code": {"type": "string", "description": "Python code to execute in Blender. Use minimal operator parameters to avoid version compatibility issues."}
                    },
                    "required": ["code"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "scene_context",
                "description": "Get comprehensive scene overview including object counts by type, materials, collections, camera settings, render configuration, and world environment.",
                "parameters": {"type": "object", "properties": {}, "required": []},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "viewport",
                "description": "Capture the current 3D viewport as an image (returns data URI).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "shading_mode": {
                            "type": "string",
                            "description": "Shading mode: WIREFRAME, SOLID, MATERIAL, or RENDERED",
                            "enum": ["WIREFRAME", "SOLID", "MATERIAL", "RENDERED"],
                        }
                    },
                    "required": [],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "see_render",
                "description": "Render the current scene and return rendered image data.",
                "parameters": {"type": "object", "properties": {}, "required": []},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "list_objects",
                "description": "List scene objects with optional filters for type, selection, visibility, or collection.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "type_filter": {
                            "type": "string",
                            "description": "Filter by object type: MESH, LIGHT, CAMERA, EMPTY, CURVE, ARMATURE, etc."
                        },
                        "selected_only": {"type": "boolean", "description": "Only return selected objects"},
                        "visible_only": {"type": "boolean", "description": "Only return visible objects"},
                        "collection": {"type": "string", "description": "Filter by collection name"},
                        "limit": {"type": "integer", "description": "Maximum number of objects to return (default 50, max 200)"}
                    },
                    "required": []
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_object",
                "description": "Get detailed information about a specific object including transform, modifiers, constraints, and type-specific data.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string", "description": "Name of the object to get details for"}
                    },
                    "required": ["name"]
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "list_materials",
                "description": "List all materials in the scene with basic info (name, use_nodes, users, blend_method).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "in_use_only": {"type": "boolean", "description": "Only return materials that are used by objects"},
                        "limit": {"type": "integer", "description": "Maximum number of materials to return (default 50, max 200)"}
                    },
                    "required": []
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_material",
                "description": "Get detailed material information including node tree, properties, and which objects use it.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string", "description": "Name of the material to get details for"}
                    },
                    "required": ["name"]
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "scene_hierarchy",
                "description": "Get the scene hierarchy showing collections and object parent-child relationships.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "include_hidden": {"type": "boolean", "description": "Include hidden collections and objects"},
                        "root_object": {"type": "string", "description": "Focus on hierarchy starting from this object"},
                        "root_collection": {"type": "string", "description": "Focus on hierarchy starting from this collection"},
                        "max_depth": {"type": "integer", "description": "Maximum nesting depth to include (default 10)"}
                    },
                    "required": []
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "find_related",
                "description": "Find objects related by material, collection, parent, modifier, or constraint.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "material": {"type": "string", "description": "Find objects using this material"},
                        "collection": {"type": "string", "description": "Find objects in this collection"},
                        "parent": {"type": "string", "description": "Find children of this object"},
                        "modifier_type": {"type": "string", "description": "Find objects with this modifier type (e.g., SUBSURF, MIRROR)"},
                        "constraint_target": {"type": "string", "description": "Find objects with constraints targeting this object"},
                        "limit": {"type": "integer", "description": "Maximum results to return (default 50)"}
                    },
                    "required": []
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "api_introspect",
                "description": "Introspect Blender API to discover valid attributes, operator parameters, enum values, and node inputs BEFORE writing code. Use this to avoid errors from incorrect API usage.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query_type": {
                            "type": "string",
                            "description": "Type of query: 'object_attrs' (get object attributes), 'operator_params' (get operator parameters), 'enum_values' (get valid enum values), 'node_inputs' (get shader node inputs)",
                            "enum": ["object_attrs", "operator_params", "enum_values", "node_inputs"]
                        },
                        "target": {
                            "type": "string",
                            "description": "Target to introspect. For object_attrs: object name or empty for common attrs. For operator_params: 'module.operator' (e.g., 'mesh.primitive_cube_add'). For enum_values: 'module.operator' or empty for common enums. For node_inputs: material name or empty for common nodes."
                        }
                    },
                    "required": ["query_type"]
                },
            },
        },
    ]


@cl.on_chat_start
async def start():
    """Initialize the chat session."""
    ping_result = bridge_client.ping()
    
    model = DEFAULT_MODEL
    custom_instruction = ""
    api_key = os.getenv("OPENROUTER_API_KEY", "")
    available_models: List[str] = []
    
    if ping_result.get("status") == "ok":
        settings_result = bridge_client.get_settings()
        if settings_result.get("status") == "success":
            blender_settings = settings_result.get("result", {})
            model = blender_settings.get("model", DEFAULT_MODEL)
            custom_instruction = blender_settings.get("custom_instruction", "")
            # Load API key from Blender storage if not in environment
            if not api_key:
                api_key = blender_settings.get("openrouter_api_key", "")

    if api_key:
        available_models = await get_available_openrouter_models(api_key)
    if not available_models:
        available_models = list(FALLBACK_MODELS)

    if model not in available_models:
        model = DEFAULT_MODEL if DEFAULT_MODEL in available_models else available_models[0]
    
    settings = cl.ChatSettings(
        [
            cl.input_widget.Select(
                id="model",
                label="Model",
                values=available_models,
                initial_value=model,
            ),
            cl.input_widget.Slider(
                id="temperature",
                label="Temperature (Creativity)",
                initial=0.7,
                min=0.0,
                max=2.0,
                step=0.1,
            ),
            cl.input_widget.TextInput(
                id="openrouter_api_key",
                label="OpenRouter API Key",
                initial_value=api_key,
                placeholder="sk-or-v1-...",
            ),
            cl.input_widget.TextInput(
                id="custom_instruction",
                label="Custom Instructions",
                initial_value=custom_instruction,
                placeholder="Enter custom instructions for the AI assistant...",
            ),
        ]
    )

    await settings.send()
    
    cl.user_session.set("available_models", available_models)
    cl.user_session.set("model", model)
    cl.user_session.set("custom_instruction", custom_instruction)
    cl.user_session.set("temperature", 0.7)
    if api_key:
        cl.user_session.set("openrouter_api_key", api_key)
    
    await cl.Message(
        content="Welcome to Vibe4D! I'm your AI assistant for Blender.\n\n"
                "Let's check if Blender is connected...",
        author="System"
    ).send()

    if ping_result.get("status") == "ok":
        blender_version = ping_result.get("blender_version", "unknown")
        await cl.Message(
            content=f"✅ Connected to Blender {blender_version}!",
            author="System"
        ).send()
    else:
        await cl.Message(
            content="❌ Cannot connect to Blender. Please make sure:\n"
                    "1. Blender is running with the Vibe4D addon enabled\n"
                    "2. The bridge server is started (use the operator in Blender)",
            author="System"
        ).send()
    
    if not api_key:
        await cl.Message(
            content="⚠️ OpenRouter API key not found. Please configure it in settings (click the gear icon).",
            author="System"
        ).send()


async def handle_llm_stream(client, messages, model, temperature, msg):
    """Handle LLM streaming with tool call support."""
    max_iterations = 10
    iteration = 0
    
    try:
        while iteration < max_iterations:
            iteration += 1
            logger.info(f"LLM iteration {iteration}/{max_iterations}, model: {model}")
            
            try:
                logger.info(f"Calling OpenRouter API: model={model}, temp={temperature}, tools={len(get_blender_tools())}")
                stream = client.chat.completions.create(
                    model=model,
                    messages=messages,
                    tools=get_blender_tools(),
                    tool_choice="auto",
                    temperature=temperature,
                    stream=True
                )
                logger.info(f"Stream created successfully")
            except Exception as e:
                logger.error(f"Failed to create stream: {type(e).__name__}: {str(e)}", exc_info=True)
                error_msg = str(e)
                if "Could not connect" in error_msg or "Failed to establish" in error_msg:
                    await msg.stream_token(f"\n❌ Cannot reach OpenRouter. Check your internet connection and API key.\nError: {error_msg}")
                else:
                    await msg.stream_token(f"\n❌ LLM Error: {error_msg}")
                return
            
            accumulated_content = ""
            tool_calls_accumulator = {}
            finish_reason = None
            
            for chunk in stream:
                if not chunk.choices:
                    continue
                    
                delta = chunk.choices[0].delta
                if chunk.choices[0].finish_reason:
                    finish_reason = chunk.choices[0].finish_reason
                
                if delta.content:
                    accumulated_content += delta.content
                    await msg.stream_token(delta.content)
                
                if delta.tool_calls:
                    for tool_call_delta in delta.tool_calls:
                        index = tool_call_delta.index
                        
                        if index not in tool_calls_accumulator:
                            tool_calls_accumulator[index] = {
                                "id": "",
                                "type": "function",
                                "function": {"name": "", "arguments": ""}
                            }
                        
                        tool_call = tool_calls_accumulator[index]
                        
                        if tool_call_delta.id:
                            tool_call["id"] = tool_call_delta.id
                        if tool_call_delta.function:
                            if tool_call_delta.function.name:
                                tool_call["function"]["name"] = tool_call_delta.function.name
                            if tool_call_delta.function.arguments:
                                tool_call["function"]["arguments"] += tool_call_delta.function.arguments
            
            if finish_reason == "tool_calls" and tool_calls_accumulator:
                assistant_msg = {"role": "assistant"}
                if accumulated_content:
                    assistant_msg["content"] = accumulated_content
                
                tool_calls = []
                for index in sorted(tool_calls_accumulator.keys()):
                    tool_calls.append(tool_calls_accumulator[index])
                
                if tool_calls:
                    assistant_msg["tool_calls"] = tool_calls
                
                messages.append(assistant_msg)
                
                for tool_call in tool_calls:
                    tool_name = tool_call["function"]["name"]
                    try:
                        arguments = json.loads(tool_call["function"]["arguments"])
                    except json.JSONDecodeError:
                        arguments = {}
                    
                    await msg.stream_token(f"\n\n🔧 Calling tool: {tool_name}\n")
                    tool_result = bridge_client.execute_tool(tool_name, arguments)
                    
                    if tool_result.get("status") == "success":
                        result_data = tool_result.get("result", {})
                        result_str = str(result_data)[:200]
                        await msg.stream_token(f"✓ Result: {result_str}\n")
                        messages.append({
                            "role": "tool",
                            "tool_call_id": tool_call["id"],
                            "content": json.dumps(result_data)
                        })
                    else:
                        error_msg = tool_result.get("result", "Tool execution failed")
                        await msg.stream_token(f"❌ Error: {error_msg}\n")
                        messages.append({
                            "role": "tool",
                            "tool_call_id": tool_call["id"],
                            "content": json.dumps({"status": "error", "result": error_msg})
                        })
                
                logger.info("Tool calls processed, continuing iteration")
                continue
            elif finish_reason in ["stop", "length"]:
                logger.info(f"LLM finished with reason: {finish_reason}")
                if accumulated_content:
                    messages.append({
                        "role": "assistant",
                        "content": accumulated_content
                    })
                return
            else:
                logger.warning(f"Unexpected finish_reason: {finish_reason}")
                if accumulated_content:
                    await msg.stream_token(f"\n(Finish reason: {finish_reason})")
                return
    except Exception as e:
        logger.error(f"Error in handle_llm_stream: {e}", exc_info=True)
        await msg.stream_token(f"\n❌ Error processing response: {str(e)}")


@cl.on_message
async def main(message: cl.Message):
    """Handle incoming messages."""
    try:
        user_message = message.content
        logger.info(f"Received message: {user_message[:50]}...")
        
        # Debug: log session state
        api_key = cl.user_session.get("openrouter_api_key", "")
        logger.debug(f"Session API key present: {bool(api_key)}, length: {len(api_key) if api_key else 0}")
        
        client = get_openrouter_client()
        if not client:
            logger.error("OpenRouter client not initialized - API key missing")
            await cl.Message(
                content="❌ OpenRouter API key not configured. Please enter your API key in settings (click the gear icon ⚙️).",
                author="System"
            ).send()
            return
        
        logger.info("OpenRouter client initialized")
        
        ping_result = bridge_client.ping()
        if ping_result.get("status") != "ok":
            logger.error(f"Bridge ping failed: {ping_result}")
            await cl.Message(
                content="❌ Cannot connect to Blender. Please make sure the bridge server is running.",
                author="System"
            ).send()
            return
        
        blender_version = ping_result.get("blender_version", "4.5")
        logger.info(f"Bridge connection verified, Blender version: {blender_version}")
        
        model = cl.user_session.get("model", DEFAULT_MODEL)
        temperature = cl.user_session.get("temperature", 0.7)
        custom_instruction = cl.user_session.get("custom_instruction", "")
        
        logger.info(f"Using model: {model}, temperature: {temperature}")
        
        context_result = bridge_client.get_context()
        scene_context = None
        if context_result.get("status") == "success":
            scene_context = context_result.get("result", {}).get("result", {})
            logger.info(f"Scene context retrieved: {len(scene_context)} keys")
        else:
            logger.warning(f"Failed to get scene context: {context_result.get('result')}")
        
        system_prompt = build_system_prompt(custom_instruction, scene_context, blender_version)
        
        history = cl.user_session.get("message_history", [])
        messages = [{"role": "system", "content": system_prompt}]
        messages.extend(history[-10:])
        messages.append({"role": "user", "content": user_message})
        
        logger.info(f"Starting LLM call with {len(messages)} messages")
        
        msg = cl.Message(content="")
        await msg.send()
        
        await handle_llm_stream(client, messages, model, temperature, msg)
        
        try:
            cl.user_session.set("message_history", messages)
            logger.info(f"Message history saved: {len(messages)} messages")
        except Exception as e:
            logger.error(f"Failed to save message history: {e}")
        
        logger.info("Message handled successfully")
        
    except Exception as e:
        logger.error(f"Error handling message: {e}", exc_info=True)
        await cl.Message(
            content=f"❌ Error processing message: {str(e)}",
            author="System"
        ).send()


@cl.on_stop
async def on_stop():
    """Handle chat stop."""
    pass

