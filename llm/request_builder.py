import json
import sys
from typing import Dict, Any, Optional, List, Tuple

import bpy

from ..utils.logger import logger


class LLMRequestBuilder:
    DEFAULT_MODEL = "gpt-5-mini"
    SOFTWARE_NAME = "blender"
    DEFAULT_HISTORY_MESSAGE_LIMIT = 10

    FALLBACK_ADDON_INFO = {
    :"Vibe4D",
    : "1.0.0",
    :"Vibe4D Team",
    : "AI-powered Blender addon",
    :"Development"
    }

    @staticmethod
    def _find_addon_module_by_package() -> Optional[Any]:
        current_package = __name__.split('.')[0]
        addon_module = sys.modules.get(current_package)

        if addon_module and hasattr(addon_module, 'bl_info'):
            logger.debug(f"Found addon module via package name: {current_package}")
            return addon_module
        return None

    @staticmethod
    def _find_addon_module_by_name() -> Optional[Any]:
        for module_name, module in sys.modules.items():
            if (hasattr(module, 'bl_info') and
                    isinstance(module.bl_info, dict) and
                    module.bl_info.get('name') == 'Vibe4D'):
                logger.debug(f"Found addon module via name search: {module_name}")
                return module
        return None

    @staticmethod
    def _find_addon_module_by_pattern() -> Optional[Any]:
        for module_name, module in sys.modules.items():
            if ('vibe4d' in module_name.lower() and
                    hasattr(module, 'bl_info') and
                    isinstance(module.bl_info, dict)):
                logger.debug(f"Found addon module via name pattern: {module_name}")
                return module
        return None

    @staticmethod
    def _extract_addon_info_from_module(addon_module: Any) -> Dict[str, Any]:
        bl_info = addon_module.bl_info
        version_tuple = bl_info.get('version', (0, 0, 0))
        version_str = '.'.join(map(str, version_tuple))

        return {
        :bl_info.get('name', 'Unknown Addon'),
        : version_str,
        :bl_info.get('author', 'Unknown'),
        : bl_info.get('description', ''),
        :bl_info.get('category', 'Unknown')
        }

        @staticmethod
        def _get_addon_info() -> Dict[str, Any]:
            try:
                addon_module = (
                        LLMRequestBuilder._find_addon_module_by_package() or
                        LLMRequestBuilder._find_addon_module_by_name() or
                        LLMRequestBuilder._find_addon_module_by_pattern()
                )

                if addon_module and hasattr(addon_module, 'bl_info'):
                    return LLMRequestBuilder._extract_addon_info_from_module(addon_module)

                logger.warning("Could not find bl_info, using fallback addon information")
                return LLMRequestBuilder.FALLBACK_ADDON_INFO

            except Exception as e:
                logger.error(f"Failed to extract addon info: {str(e)}")
                return LLMRequestBuilder.FALLBACK_ADDON_INFO

        @staticmethod
        def _get_model_and_instruction(context) -> Tuple[str, str]:
            model = getattr(context.scene, 'vibe4d_model', LLMRequestBuilder.DEFAULT_MODEL)
            instruction = getattr(context.scene, 'vibe4d_custom_instruction', '')
            return model, instruction

        @staticmethod
        def build_chat_request(
                context,
                prompt: str,
                user_id: str,
                token: str,
                model: Optional[str] = None,
                include_history: bool = True
        ) -> Dict[str, Any]:
            selected_model, instruction = LLMRequestBuilder._get_model_and_instruction(context)
            selected_model = model or selected_model

            instructions = LLMRequestBuilder._to_instruction_array(instruction)
            addon_info = LLMRequestBuilder._get_addon_info()

            messages = []
            if include_history:
                recent_messages = LLMRequestBuilder._get_chat_messages_from_history(
                    context,
                    limit=LLMRequestBuilder.DEFAULT_HISTORY_MESSAGE_LIMIT
                )
                messages.extend(recent_messages)

            messages.append({
            : "user",
            :prompt.strip()
            })

            schema_summary = LLMRequestBuilder._get_schema_summary(context)

            from ..utils.history_manager import history_manager
            chat_id = history_manager.get_current_chat_id(context)

            request = {
            :user_id,
            : token,
            :chat_id,
            : messages,
            :selected_model,
            : instructions,
            :schema_summary,
            : {
            :LLMRequestBuilder.SOFTWARE_NAME,
            : LLMRequestBuilder._get_blender_version()
            },
            :{
            : addon_info["version"],
            :addon_info["name"]
            }
            }

            logger.debug(
                f"Built chat request with chat_id={chat_id}, {len(messages)} messages and {len(instructions)} instructions")
            return request

        @staticmethod
        def _get_schema_summary(context) -> str:
            try:
                from ..engine.query import scene_query_engine
                return scene_query_engine.get_llm_friendly_schema_summary(context)
            except Exception as e:
                logger.warning(f"Failed to get schema summary: {str(e)}")
                return ""

        @staticmethod
        def _get_chat_messages_from_history(context, limit: int) -> List[Dict[str, Any]]:
            try:
                from ..utils.history_manager import history_manager
                messages = history_manager.get_chat_messages(context)
                return messages[-limit:] if len(messages) > limit else messages
            except Exception as e:
                logger.error(f"Failed to get chat messages from history: {str(e)}")
                return []

        @staticmethod
        def _get_blender_version() -> str:
            try:
                version = bpy.app.version
                return f"{version[0]}.{version[1]}"
            except Exception as e:
                logger.error(f"Failed to get Blender version: {str(e)}")
                return "4.4"

        @staticmethod
        def _to_instruction_array(instruction_text: str) -> List[str]:
            if instruction_text and instruction_text.strip():
                return [instruction_text.strip()]
            return []

        @staticmethod
        def _get_blender_tools() -> List[Dict[str, Any]]:
            """Get Blender tools in OpenAI function format."""
            return [
                {
                    "type": "function",
                    "function": {
                        "name": "execute",
                        "description": "Execute Python code in Blender. Use this to create, modify, or manipulate objects, materials, scenes, etc. The code runs in Blender's Python environment with full access to bpy module.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "code": {
                                    "type": "string",
                                    "description": "Python code to execute in Blender"
                                }
                            },
                            "required": ["code"]
                        }
                    }
                },
                {
                    "type": "function",
                    "function": {
                        "name": "query",
                        "description": "Query the Blender scene using SQL-like syntax. Use this to explore objects, materials, meshes, lights, cameras, collections, scenes, and other data in the scene.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "sql": {
                                    "type": "string",
                                    "description": "SQL query expression (e.g., 'SELECT * FROM objects WHERE type = \"MESH\"')"
                                },
                                "expr": {
                                    "type": "string",
                                    "description": "Alternative name for sql parameter"
                                },
                                "limit": {
                                    "type": "integer",
                                    "description": "Maximum number of results to return",
                                    "default": 100
                                },
                                "format": {
                                    "type": "string",
                                    "description": "Output format: 'json', 'csv', or 'table'",
                                    "default": "json"
                                }
                            },
                            "required": ["sql"]
                        }
                    }
                },
                {
                    "type": "function",
                    "function": {
                        "name": "scene_context",
                        "description": "Get current scene context information including scene name, frame, render engine, Blender version, selected objects, etc.",
                        "parameters": {
                            "type": "object",
                            "properties": {},
                            "required": []
                        }
                    }
                },
                {
                    "type": "function",
                    "function": {
                        "name": "viewport",
                        "description": "Capture the current 3D viewport as an image. Can specify shading mode: WIREFRAME, SOLID, MATERIAL, or RENDERED.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "shading_mode": {
                                    "type": "string",
                                    "description": "Shading mode: WIREFRAME, SOLID, MATERIAL, or RENDERED",
                                    "enum": ["WIREFRAME", "SOLID", "MATERIAL", "RENDERED"]
                                }
                            },
                            "required": []
                        }
                    }
                },
                {
                    "type": "function",
                    "function": {
                        "name": "see_viewport",
                        "description": "Alias for viewport - capture the current 3D viewport as an image.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "shading_mode": {
                                    "type": "string",
                                    "description": "Shading mode: WIREFRAME, SOLID, MATERIAL, or RENDERED",
                                    "enum": ["WIREFRAME", "SOLID", "MATERIAL", "RENDERED"]
                                }
                            },
                            "required": []
                        }
                    }
                },
                {
                    "type": "function",
                    "function": {
                        "name": "add_viewport_render",
                        "description": "Alias for viewport - capture the current 3D viewport as an image.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "shading_mode": {
                                    "type": "string",
                                    "description": "Shading mode: WIREFRAME, SOLID, MATERIAL, or RENDERED",
                                    "enum": ["WIREFRAME", "SOLID", "MATERIAL", "RENDERED"]
                                }
                            },
                            "required": []
                        }
                    }
                },
                {
                    "type": "function",
                    "function": {
                        "name": "screenshot_camera_view",
                        "description": "Capture a screenshot from a camera's perspective. Can specify camera name, frame, and shading mode.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "camera_name": {
                                    "type": "string",
                                    "description": "Name of the camera to use (optional, uses active camera if not specified)"
                                },
                                "frame": {
                                    "type": "integer",
                                    "description": "Frame number to render (optional)"
                                },
                                "shading_mode": {
                                    "type": "string",
                                    "description": "Shading mode: WIREFRAME, SOLID, MATERIAL, or RENDERED",
                                    "enum": ["WIREFRAME", "SOLID", "MATERIAL", "RENDERED"]
                                }
                            },
                            "required": []
                        }
                    }
                },
                {
                    "type": "function",
                    "function": {
                        "name": "screenshot",
                        "description": "Capture a screenshot of the entire Blender window.",
                        "parameters": {
                            "type": "object",
                            "properties": {},
                            "required": []
                        }
                    }
                },
                {
                    "type": "function",
                    "function": {
                        "name": "see_render",
                        "description": "Render the scene using the current render settings and return the rendered image. Can specify scene and camera.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "scene_name": {
                                    "type": "string",
                                    "description": "Name of the scene to render (optional, uses active scene if not specified)"
                                },
                                "camera_name": {
                                    "type": "string",
                                    "description": "Name of the camera to use (optional, uses scene camera if not specified)"
                                }
                            },
                            "required": []
                        }
                    }
                },
                {
                    "type": "function",
                    "function": {
                        "name": "render_async",
                        "description": "Start an asynchronous render. Returns a render_id that can be used to check status or get results later.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "scene_name": {
                                    "type": "string",
                                    "description": "Name of the scene to render (optional)"
                                },
                                "camera_name": {
                                    "type": "string",
                                    "description": "Name of the camera to use (optional)"
                                },
                                "output_path": {
                                    "type": "string",
                                    "description": "File path to save the render (optional)"
                                }
                            },
                            "required": []
                        }
                    }
                },
                {
                    "type": "function",
                    "function": {
                        "name": "get_render_result",
                        "description": "Get the result of an asynchronous render by render_id.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "render_id": {
                                    "type": "string",
                                    "description": "The render ID returned from render_async"
                                }
                            },
                            "required": ["render_id"]
                        }
                    }
                },
                {
                    "type": "function",
                    "function": {
                        "name": "cancel_render",
                        "description": "Cancel an active asynchronous render.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "render_id": {
                                    "type": "string",
                                    "description": "The render ID to cancel"
                                }
                            },
                            "required": ["render_id"]
                        }
                    }
                },
                {
                    "type": "function",
                    "function": {
                        "name": "list_active_renders",
                        "description": "List all currently active asynchronous renders.",
                        "parameters": {
                            "type": "object",
                            "properties": {},
                            "required": []
                        }
                    }
                },
                {
                    "type": "function",
                    "function": {
                        "name": "screenshot_object",
                        "description": "Render an isolated view of a specific object with optimal camera framing.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "object_name": {
                                    "type": "string",
                                    "description": "Name of the object to render"
                                }
                            },
                            "required": ["object_name"]
                        }
                    }
                },
                {
                    "type": "function",
                    "function": {
                        "name": "import_image",
                        "description": "Import an image from a previous capture. The image data URI should be from a recent viewport/render capture. Can import as texture, image plane, or background.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "data_uri": {
                                    "type": "string",
                                    "description": "The data URI (data:image/png;base64,...) from a previous image capture. If not provided, will search recent chat history."
                                },
                                "image_id": {
                                    "type": "string",
                                    "description": "Legacy parameter - if data_uri not provided, will search chat history for images (deprecated)"
                                },
                                "import_type": {
                                    "type": "string",
                                    "description": "How to import: 'texture' (image data block), 'image_plane' (plane with image), or 'background' (world background)",
                                    "enum": ["texture", "image_plane", "background"]
                                },
                                "name": {
                                    "type": "string",
                                    "description": "Custom name for the imported image (optional)"
                                }
                            },
                            "required": ["import_type"]
                        }
                    }
                }
            ]

        @staticmethod
        def build_openrouter_request(
            context,
            prompt: str,
            model: Optional[str] = None,
            include_history: bool = True,
            tool_results: Optional[List[Dict[str, Any]]] = None
        ) -> Dict[str, Any]:
            """
            Build a request in OpenRouter/OpenAI format.
            
            Args:
                context: Blender context
                prompt: User prompt
                model: Model name (e.g., "anthropic/claude-3-opus", "openai/gpt-4-turbo")
                include_history: Whether to include chat history
                tool_results: List of tool results from previous tool calls (for continuing conversation)
                
            Returns:
                Request dict in OpenRouter format
            """
            selected_model, instruction = LLMRequestBuilder._get_model_and_instruction(context)
            selected_model = model or selected_model
            
            # Build system prompt
            system_parts = []
            system_parts.append("You are a helpful AI assistant for Blender, a 3D modeling and animation software.")
            system_parts.append("You can help users create, modify, and manipulate 3D scenes, objects, materials, and animations.")
            system_parts.append("You have access to various tools to interact with Blender.")
            
            # Add schema summary
            schema_summary = LLMRequestBuilder._get_schema_summary(context)
            if schema_summary:
                system_parts.append("\n" + schema_summary)
            
            # Add custom instructions
            if instruction:
                system_parts.append(f"\nCustom instructions: {instruction}")
            
            system_content = "\n".join(system_parts)
            
            # Build messages array
            messages = []
            
            # Add system message
            if system_content:
                messages.append({
                    "role": "system",
                    "content": system_content
                })
            
            # Add history
            if include_history:
                recent_messages = LLMRequestBuilder._get_chat_messages_from_history(
                    context,
                    limit=LLMRequestBuilder.DEFAULT_HISTORY_MESSAGE_LIMIT
                )
                # Convert history messages to OpenAI format
                for msg in recent_messages:
                    role = msg.get("role", "user")
                    content = msg.get("content", "")
                    tool_calls = msg.get("tool_calls")
                    tool_call_id = msg.get("tool_call_id")
                    
                    if role == "tool" and tool_call_id:
                        # Tool result message
                        messages.append({
                            "role": "tool",
                            "tool_call_id": tool_call_id,
                            "content": content if isinstance(content, str) else json.dumps(content)
                        })
                    elif role == "assistant" and tool_calls:
                        # Assistant message with tool calls
                        assistant_msg = {
                            "role": "assistant",
                            "content": content or None
                        }
                        if tool_calls:
                            assistant_msg["tool_calls"] = tool_calls
                        messages.append(assistant_msg)
                    elif role in ["user", "assistant", "system"]:
                        # Content can be a string or a list (for images)
                        messages.append({
                            "role": role,
                            "content": content
                        })
            
            # Add tool results if provided (for continuing after tool calls)
            if tool_results:
                for tool_result in tool_results:
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tool_result.get("tool_call_id"),
                        "content": json.dumps(tool_result.get("result", {}))
                    })
            
            # Add current user prompt
            messages.append({
                "role": "user",
                "content": prompt.strip()
            })
            
            # Build request
            request = {
                "model": selected_model,
                "messages": messages,
                "stream": True
            }
            
            # Add tools
            tools = LLMRequestBuilder._get_blender_tools()
            if tools:
                request["tools"] = tools
                # Enable tool calling
                request["tool_choice"] = "auto"
            
            logger.debug(
                f"Built OpenRouter request with model={selected_model}, {len(messages)} messages, {len(tools)} tools"
            )
            
            return request
