"""
Request builder for LLM API calls.

Prepares requests in the required format for the AI service.
"""

import json
import bpy
from typing import Dict, Any, Optional, List

from ..utils.logger import logger
from ..utils.error_learning import error_learning
from .token_optimizer import (
    system_message_generator,
    semantic_history_manager,
    tool_response_optimizer,
    optimize_request_tokens,
    TokenUsageStats,
)
from .models import DEFAULT_MODEL


class LLMRequestBuilder:
    """Builds LLM API requests in the required format."""

    DEFAULT_MODEL = DEFAULT_MODEL  # canonical constant from llm/models.py
    SOFTWARE_NAME = "blender"

    # Standard OpenAI message fields - any other fields will be stripped
    ALLOWED_MESSAGE_FIELDS = {"role", "content", "name", "tool_calls", "tool_call_id"}

    @staticmethod
    def _sanitize_message(message: Dict[str, Any]) -> Dict[str, Any]:
        """Remove non-standard fields from a message to ensure OpenAI API compatibility."""
        if not isinstance(message, dict):
            return message

        sanitized = {}
        for key, value in message.items():
            if key in LLMRequestBuilder.ALLOWED_MESSAGE_FIELDS:
                sanitized[key] = value

        return sanitized

    @staticmethod
    def _sanitize_messages(messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Sanitize a list of messages, removing non-standard fields and fixing ordering issues."""
        sanitized = [LLMRequestBuilder._sanitize_message(msg) for msg in messages]
        return LLMRequestBuilder._fix_message_ordering(sanitized)

    @staticmethod
    def _fix_message_ordering(messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Fix message ordering issues that would cause API errors.

        Rules:
        - 'tool' messages must be preceded by an 'assistant' message with 'tool_calls'
        - Remove orphaned tool messages that would cause "Unexpected role 'tool'" errors
        """
        if not messages:
            return messages

        fixed = []
        pending_tool_call_ids = set()

        for msg in messages:
            role = msg.get("role")

            if role == "assistant":
                tool_calls = msg.get("tool_calls", [])
                if tool_calls:
                    for tc in tool_calls:
                        tc_id = tc.get("id") if isinstance(tc, dict) else None
                        if tc_id:
                            pending_tool_call_ids.add(tc_id)
                fixed.append(msg)

            elif role == "tool":
                tool_call_id = msg.get("tool_call_id")
                if tool_call_id and tool_call_id in pending_tool_call_ids:
                    fixed.append(msg)
                    pending_tool_call_ids.discard(tool_call_id)
                else:
                    logger.debug(
                        f"Removing orphaned tool message (no matching tool_call_id: {tool_call_id})"
                    )

            else:
                fixed.append(msg)

        return fixed

    @staticmethod
    def _get_addon_info() -> Dict[str, Any]:
        """Extract addon information from bl_info."""
        try:

            import sys

            addon_module = None

            try:

                current_package = __name__.split(".")[0]
                addon_module = sys.modules.get(current_package)

                if addon_module and hasattr(addon_module, "bl_info"):
                    logger.debug(
                        f"Found addon module via package name: {current_package}"
                    )
                else:
                    addon_module = None
            except Exception as e:
                logger.debug(f"Failed to get module via package name: {str(e)}")

            if not addon_module:
                for module_name, module in sys.modules.items():
                    if (
                        hasattr(module, "bl_info")
                        and isinstance(module.bl_info, dict)
                        and module.bl_info.get("name") == "Kiln"
                    ):
                        addon_module = module
                        logger.debug(
                            f"Found addon module via name search: {module_name}"
                        )
                        break

            if not addon_module:
                for module_name, module in sys.modules.items():
                    if (
                        "kiln" in module_name.lower()
                        and hasattr(module, "bl_info")
                        and isinstance(module.bl_info, dict)
                    ):
                        addon_module = module
                        logger.debug(
                            f"Found addon module via name pattern: {module_name}"
                        )
                        break

            if addon_module and hasattr(addon_module, "bl_info"):
                bl_info = addon_module.bl_info

                version_tuple = bl_info.get("version", (0, 0, 0))
                version_str = ".".join(map(str, version_tuple))

                return {
                    "name": bl_info.get("name", "Unknown Addon"),
                    "version": version_str,
                    "author": bl_info.get("author", "Unknown"),
                    "description": bl_info.get("description", ""),
                    "category": bl_info.get("category", "Unknown"),
                }

            logger.warning("Could not find bl_info, using fallback addon information")
            return {
                "name": "Kiln",
                "version": "1.0.0",
                "author": "Kiln Team",
                "description": "AI-powered Blender addon",
                "category": "Development",
            }

        except Exception as e:
            logger.error(f"Failed to extract addon info: {str(e)}")

            return {
                "name": "Kiln",
                "version": "1.0.0",
                "author": "Kiln Team",
                "description": "AI-powered Blender addon",
                "category": "Development",
            }

    @staticmethod
    def _get_model_and_instructions(context):
        """Get model and custom instructions from unified properties."""

        model_prop = getattr(
            context.scene, "kiln_model", LLMRequestBuilder.DEFAULT_MODEL
        )

        # Registered property is the SINGULAR kiln_custom_instruction StringProperty
        # (ui/properties.py). Normalize to a list for the system message generator.
        instruction = getattr(context.scene, "kiln_custom_instruction", "")
        instruction = (instruction or "").strip()
        instructions = [instruction] if instruction else []

        return model_prop, instructions

    @staticmethod
    def build_chat_request(
        context,
        prompt: str,
        user_id: str,
        token: str,
        model: Optional[str] = None,
        include_history: bool = True,
    ) -> Dict[str, Any]:
        """
        Build chat request with message history for /kiln/v1/chat endpoint.

        Args:
            context: Blender context object
            prompt: User's prompt/question
            user_id: Authenticated user ID
            token: Authentication token
            model: Model to use (defaults to unified model selection)
            include_history: Whether to include chat history in messages

        Returns:
            Dict containing the formatted chat request
        """
        try:

            selected_model, raw_instructions = (
                LLMRequestBuilder._get_model_and_instructions(context)
            )
            selected_model = model or selected_model

            instructions = LLMRequestBuilder._get_enabled_instructions_from_collection(
                raw_instructions
            )

            blender_version = LLMRequestBuilder._get_blender_version()

            addon_info = LLMRequestBuilder._get_addon_info()

            messages = []

            if include_history:

                recent_messages = LLMRequestBuilder._get_chat_messages_from_history(
                    context, limit=10
                )
                messages.extend(recent_messages)

            messages.append({"role": "user", "content": prompt.strip()})

            # NOTE: The legacy SQL-like query engine (`engine/query/*`) is currently disabled in this build.
            # Keeping schema summary empty prevents addon import failures.
            schema_summary = ""

            request = {
                "user": user_id,
                "token": token,
                "messages": messages,
                "model": selected_model,
                "instructions": instructions,
                "tables_schemas_summary": schema_summary,
                "software": {
                    "name": LLMRequestBuilder.SOFTWARE_NAME,
                    "version": blender_version,
                },
                "addon": {"version": addon_info["version"], "name": addon_info["name"]},
            }

            logger.debug(f"Built chat request with {len(messages)} messages")
            return request

        except Exception as e:
            logger.error(f"Failed to build chat request: {str(e)}")
            raise

    @staticmethod
    def build_request(
        context, prompt: str, user_id: str, token: str, model: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Build LLM request.

        Args:
            context: Blender context object
            prompt: User's prompt/question
            user_id: Authenticated user ID
            token: Authentication token
            model: Model to use (defaults to unified model selection)

        Returns:
            Dict containing the formatted request
        """
        return LLMRequestBuilder.build_chat_request(
            context=context,
            prompt=prompt,
            user_id=user_id,
            token=token,
            model=model,
            include_history=True,
        )

    @staticmethod
    def _select_tools_for_prompt(
        prompt: str, all_tools: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Select relevant tools based on the user prompt to reduce token usage.

        Tool categories:
        - execute: Always included (core functionality)
        - scene_context: Include when user mentions scene/objects/materials/render
        - scene_query: Include for queries about objects/materials/hierarchy
        - render: Include when user mentions images/render/viewport
        """
        prompt_lower = prompt.lower()
        selected_tools = []

        # Keywords for tool categories
        scene_keywords = {
            "scene",
            "object",
            "material",
            "collection",
            "camera",
            "render",
            "mesh",
            "modifier",
            "texture",
            "node",
            "shader",
            "world",
            "light",
            "count",
            "info",
        }
        render_keywords = {
            "image",
            "render",
            "viewport",
            "view",
            "screenshot",
            "visualize",
            "display",
            "show",
        }

        prompt_has_scene_terms = any(kw in prompt_lower for kw in scene_keywords)
        prompt_has_render_terms = any(kw in prompt_lower for kw in render_keywords)

        # Always include execute tool
        execute_tool = next(
            (t for t in all_tools if t.get("function", {}).get("name") == "execute"),
            None,
        )
        if execute_tool:
            selected_tools.append(execute_tool)

        # Include scene_context if user asks about scene/objects/materials
        if prompt_has_scene_terms:
            scene_context_tool = next(
                (
                    t
                    for t in all_tools
                    if t.get("function", {}).get("name") == "scene_context"
                ),
                None,
            )
            if scene_context_tool:
                selected_tools.append(scene_context_tool)

        # Include list_objects and get_object for scene queries
        if prompt_has_scene_terms:
            list_objects_tool = next(
                (
                    t
                    for t in all_tools
                    if t.get("function", {}).get("name") == "list_objects"
                ),
                None,
            )
            get_object_tool = next(
                (
                    t
                    for t in all_tools
                    if t.get("function", {}).get("name") == "get_object"
                ),
                None,
            )
            if list_objects_tool:
                selected_tools.append(list_objects_tool)
            if get_object_tool:
                selected_tools.append(get_object_tool)

        # Include material tools for material-related queries
        if (
            "material" in prompt_lower
            or "shader" in prompt_lower
            or "texture" in prompt_lower
            or "color" in prompt_lower
        ):
            list_materials = next(
                (
                    t
                    for t in all_tools
                    if t.get("function", {}).get("name") == "list_materials"
                ),
                None,
            )
            get_material = next(
                (
                    t
                    for t in all_tools
                    if t.get("function", {}).get("name") == "get_material"
                ),
                None,
            )
            if list_materials:
                selected_tools.append(list_materials)
            if get_material:
                selected_tools.append(get_material)

        # Include hierarchy tools for structure/parent-child queries
        if (
            "hierarchy" in prompt_lower
            or "parent" in prompt_lower
            or "structure" in prompt_lower
            or "collection" in prompt_lower
        ):
            hierarchy_tool = next(
                (
                    t
                    for t in all_tools
                    if t.get("function", {}).get("name") == "scene_hierarchy"
                ),
                None,
            )
            find_related_tool = next(
                (
                    t
                    for t in all_tools
                    if t.get("function", {}).get("name") == "find_related"
                ),
                None,
            )
            if hierarchy_tool:
                selected_tools.append(hierarchy_tool)
            if find_related_tool:
                selected_tools.append(find_related_tool)

        # Include render/viewport tools if user asks about images/rendering
        if prompt_has_render_terms:
            viewport_tool = next(
                (
                    t
                    for t in all_tools
                    if t.get("function", {}).get("name") == "viewport"
                ),
                None,
            )
            see_render_tool = next(
                (
                    t
                    for t in all_tools
                    if t.get("function", {}).get("name") == "see_render"
                ),
                None,
            )
            render_async_tool = next(
                (
                    t
                    for t in all_tools
                    if t.get("function", {}).get("name") == "render_async"
                ),
                None,
            )
            if viewport_tool:
                selected_tools.append(viewport_tool)
            if see_render_tool:
                selected_tools.append(see_render_tool)
            if render_async_tool:
                selected_tools.append(render_async_tool)

        # If no specific tools selected, include at least essential ones
        if len(selected_tools) <= 1:  # Only execute tool selected
            # Add scene_context and basic query tools as fallback
            scene_context_tool = next(
                (
                    t
                    for t in all_tools
                    if t.get("function", {}).get("name") == "scene_context"
                ),
                None,
            )
            list_objects_tool = next(
                (
                    t
                    for t in all_tools
                    if t.get("function", {}).get("name") == "list_objects"
                ),
                None,
            )
            if scene_context_tool:
                selected_tools.append(scene_context_tool)
            if list_objects_tool:
                selected_tools.append(list_objects_tool)

        # Remove duplicates while preserving order
        seen_names = set()
        unique_tools = []
        for tool in selected_tools:
            tool_name = tool.get("function", {}).get("name")
            if tool_name not in seen_names:
                unique_tools.append(tool)
                seen_names.add(tool_name)

        return unique_tools

    @staticmethod
    def _get_blender_tools() -> List[Dict[str, Any]]:
        """Tools in OpenAI-compatible format (for OpenRouter)."""
        return [
            {
                "type": "function",
                "function": {
                    "name": "execute",
                    "description": "Execute Python code in Blender. The bpy module is available. Code runs with a 3D viewport context override. For operators that need specific context (edit mode, object selection), use bpy.context.temp_override() or ensure proper mode/selection first. Prefer direct data manipulation (obj.location, obj.data.polygons) over operators when possible. Check existence before accessing (if 'name' in bpy.data.objects). Validate indices before collection access.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "code": {
                                "type": "string",
                                "description": "Python code to execute in Blender. Use minimal operator parameters to avoid version compatibility issues.",
                            }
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
                                "description": "Filter by object type: MESH, LIGHT, CAMERA, EMPTY, CURVE, ARMATURE, etc.",
                            },
                            "selected_only": {
                                "type": "boolean",
                                "description": "Only return selected objects",
                            },
                            "visible_only": {
                                "type": "boolean",
                                "description": "Only return visible objects",
                            },
                            "collection": {
                                "type": "string",
                                "description": "Filter by collection name",
                            },
                            "limit": {
                                "type": "integer",
                                "description": "Maximum number of objects to return (default 50, max 200)",
                            },
                        },
                        "required": [],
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
                            "name": {
                                "type": "string",
                                "description": "Name of the object to get details for",
                            }
                        },
                        "required": ["name"],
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
                            "in_use_only": {
                                "type": "boolean",
                                "description": "Only return materials that are used by objects",
                            },
                            "limit": {
                                "type": "integer",
                                "description": "Maximum number of materials to return (default 50, max 200)",
                            },
                        },
                        "required": [],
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
                            "name": {
                                "type": "string",
                                "description": "Name of the material to get details for",
                            }
                        },
                        "required": ["name"],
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
                            "include_hidden": {
                                "type": "boolean",
                                "description": "Include hidden collections and objects",
                            },
                            "root_object": {
                                "type": "string",
                                "description": "Focus on hierarchy starting from this object",
                            },
                            "root_collection": {
                                "type": "string",
                                "description": "Focus on hierarchy starting from this collection",
                            },
                            "max_depth": {
                                "type": "integer",
                                "description": "Maximum nesting depth to include (default 10)",
                            },
                        },
                        "required": [],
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
                            "material": {
                                "type": "string",
                                "description": "Find objects using this material",
                            },
                            "collection": {
                                "type": "string",
                                "description": "Find objects in this collection",
                            },
                            "parent": {
                                "type": "string",
                                "description": "Find children of this object",
                            },
                            "modifier_type": {
                                "type": "string",
                                "description": "Find objects with this modifier type (e.g., SUBSURF, MIRROR)",
                            },
                            "constraint_target": {
                                "type": "string",
                                "description": "Find objects with constraints targeting this object",
                            },
                            "limit": {
                                "type": "integer",
                                "description": "Maximum results to return (default 50)",
                            },
                        },
                        "required": [],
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
                                "enum": [
                                    "object_attrs",
                                    "operator_params",
                                    "enum_values",
                                    "node_inputs",
                                ],
                            },
                            "target": {
                                "type": "string",
                                "description": "Target to introspect. For object_attrs: object name or empty for common attrs. For operator_params: 'module.operator' (e.g., 'mesh.primitive_cube_add'). For enum_values: 'module.operator' or empty for common enums. For node_inputs: material name or empty for common nodes.",
                            },
                        },
                        "required": ["query_type"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "render_async",
                    "description": "Start a non-blocking background render of the scene. Returns immediately with a render_id - poll with get_render_result. Prefer this over blocking renders for anything but tiny previews.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "scene_name": {
                                "type": "string",
                                "description": "Scene to render. Leave empty for the active scene.",
                            },
                            "camera_name": {
                                "type": "string",
                                "description": "Camera to render from. Leave empty for the scene's active camera.",
                            },
                            "output_path": {
                                "type": "string",
                                "description": "Optional file path for the rendered image. Leave empty for an auto-generated path.",
                            },
                        },
                        "required": [],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "get_render_result",
                    "description": "Check the status/result of a render started with render_async. Returns status 'rendering' while in progress, or the finished result (image path, dimensions, duration).",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "render_id": {
                                "type": "string",
                                "description": "The render_id returned by render_async.",
                            }
                        },
                        "required": ["render_id"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "cancel_render",
                    "description": "Cancel an in-progress async render started with render_async.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "render_id": {
                                "type": "string",
                                "description": "The render_id returned by render_async.",
                            }
                        },
                        "required": ["render_id"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "list_active_renders",
                    "description": "List all currently active async render operations with their ids and status.",
                    "parameters": {"type": "object", "properties": {}, "required": []},
                },
            },
        ]

    @staticmethod
    def build_openrouter_request(
        context,
        prompt: str,
        model: Optional[str] = None,
        include_history: bool = True,
        tool_results: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """
        Build a request in OpenRouter/OpenAI format with token optimization.
        """
        selected_model, raw_instructions = (
            LLMRequestBuilder._get_model_and_instructions(context)
        )
        selected_model = model or selected_model or LLMRequestBuilder.DEFAULT_MODEL

        if not selected_model:
            selected_model = LLMRequestBuilder.DEFAULT_MODEL

        # Provider config (plan 3.7): sampling params, local token budget and
        # OpenRouter-only extras. Falls back to OpenRouter behavior if storage
        # is unavailable.
        try:
            from ..utils.storage import secure_storage, DEFAULT_HISTORY_TOKEN_BUDGETS

            provider_cfg = secure_storage.load_provider_config()
        except Exception as e:
            logger.debug(f"Provider config unavailable for request build: {e}")
            provider_cfg = {
                "type": "openrouter",
                "temperature": None,
                "max_tokens": None,
                "history_token_budget": None,
            }
            DEFAULT_HISTORY_TOKEN_BUDGETS = {"openrouter": 1500}
        provider_type = provider_cfg.get("type", "openrouter")
        history_token_budget = provider_cfg.get(
            "history_token_budget"
        ) or DEFAULT_HISTORY_TOKEN_BUDGETS.get(provider_type, 1500)

        blender_version = LLMRequestBuilder._get_blender_version()

        # Get scene context for intelligent system message generation
        scene_context = LLMRequestBuilder._get_scene_context(context)

        # Get learned errors
        learned_errors = error_learning.get_error_summary_for_prompt(
            max_chars=500
        )  # Reduced from 1000

        # Get instructions
        instructions = LLMRequestBuilder._get_enabled_instructions_from_collection(
            raw_instructions
        )

        # Generate optimized system message
        system_content = system_message_generator.generate_system_message(
            context=context,
            learned_errors=learned_errors,
            instructions=instructions,
            scene_context=scene_context,
        )

        messages: List[Dict[str, Any]] = []
        if system_content:
            messages.append({"role": "system", "content": system_content})

        # Get and optimize history
        if include_history:
            raw_history = LLMRequestBuilder._get_chat_messages_from_history(
                context, limit=20
            )  # Increased from 10
            optimized_history = semantic_history_manager.optimize_history(
                raw_history,
                prompt,
                max_tokens=history_token_budget,  # 1500 OpenRouter / 750 local default
            )
            messages.extend(optimized_history)

        # Optimize tool results
        if tool_results:
            for tool_result in tool_results:
                tool_name = tool_result.get("tool_name", "unknown")
                result_data = tool_result.get("result", {})

                # Optimize the tool response
                optimized_result = tool_response_optimizer.optimize_response(
                    tool_name=tool_name,
                    result=result_data,
                    max_tokens=300,  # Limit each tool response to 300 tokens
                )

                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tool_result.get("tool_call_id"),
                        "content": json.dumps(optimized_result),
                    }
                )

        # Ensure prompt is never None
        user_content = (prompt or "").strip()
        if user_content:
            messages.append({"role": "user", "content": user_content})

        # Sanitize messages to remove non-standard fields (message_id, is_summary, etc.)
        # that can cause "JSON parsing failed" errors from OpenRouter
        sanitized_messages = LLMRequestBuilder._sanitize_messages(messages)

        request: Dict[str, Any] = {
            "model": selected_model,
            "messages": sanitized_messages,
            "stream": True,
        }

        # Sampling params from provider config (plan 3.7) — only sent when the
        # user configured them, so untouched providers see the exact old payload.
        if provider_cfg.get("temperature") is not None:
            request["temperature"] = provider_cfg["temperature"]
        if provider_cfg.get("max_tokens"):
            request["max_tokens"] = provider_cfg["max_tokens"]

        # Token usage in the final SSE chunk — OpenRouter only; some local
        # servers (older llama.cpp builds) reject unknown fields, so omit for
        # openai_compat (plan 3.7).
        if provider_type == "openrouter":
            request["stream_options"] = {"include_usage": True}

        # Get all tools and select relevant ones based on prompt (token optimization)
        all_tools = LLMRequestBuilder._get_blender_tools()
        selected_tools = LLMRequestBuilder._select_tools_for_prompt(prompt, all_tools)
        if selected_tools:
            request["tools"] = selected_tools
            request["tool_choice"] = "auto"

        # Analyze token usage for logging
        token_stats = optimize_request_tokens(
            system_message=system_content,
            history=(
                sanitized_messages[1:] if sanitized_messages else []
            ),  # Exclude system message
            user_prompt=user_content,
            tool_results=tool_results or [],
        )

        logger.info(
            f"Request token usage: {token_stats.total_tokens} total tokens "
            f"(system: {token_stats.system_tokens}, history: {token_stats.history_tokens}, "
            f"user: {token_stats.user_tokens}, tools: {token_stats.tool_tokens}) "
            f"- efficiency: {token_stats.efficiency_score():.2f}"
        )

        return request

    @staticmethod
    def _get_chat_messages_from_history(
        context, limit: int = 10
    ) -> List[Dict[str, Any]]:
        """Get recent chat messages from history."""
        try:
            from ..utils.history_manager import history_manager

            current_chat_id = getattr(context.scene, "kiln_current_chat_id", "")
            logger.debug(
                f"🔍 _get_chat_messages_from_history: Using chat_id='{current_chat_id}' for context scene '{context.scene.name if context.scene else 'None'}'"
            )

            messages = history_manager.get_chat_messages(context)

            logger.debug(
                f"✓ Retrieved {len(messages)} messages from history (limit={limit})"
            )
            return messages[-limit:] if len(messages) > limit else messages

        except Exception as e:
            logger.error(f"Failed to get chat messages from history: {str(e)}")
            return []

    @staticmethod
    def _get_blender_version() -> str:
        """Get Blender version string."""
        try:
            version = bpy.app.version

            return f"{version[0]}.{version[1]}"
        except Exception as e:
            logger.error(f"Failed to get Blender version: {str(e)}")
            return "4.4"

    @staticmethod
    def _get_enabled_instructions(context) -> List[str]:
        """Get list of enabled custom instructions."""
        try:
            instruction = getattr(context.scene, "kiln_custom_instruction", "")
            instruction = (instruction or "").strip()
            instructions = [instruction] if instruction else []

            total_chars = sum(len(text) for text in instructions)
            logger.debug(
                f"Found {len(instructions)} enabled custom instructions ({total_chars} chars)"
            )
            return instructions

        except Exception as e:
            logger.error(f"Failed to get custom instructions: {str(e)}")
            return []

    @staticmethod
    def _get_enabled_instructions_from_collection(custom_instructions) -> List[str]:
        """Normalize instructions to a list of non-empty strings.

        Accepts plain strings (current singular property) as well as legacy
        items with .enabled/.text attributes.
        """
        try:
            instructions = []

            for instruction in custom_instructions or []:
                if isinstance(instruction, str):
                    if instruction.strip():
                        instructions.append(instruction.strip())
                    continue

                if (
                    getattr(instruction, "enabled", True)
                    and str(getattr(instruction, "text", "")).strip()
                ):
                    instructions.append(str(instruction.text).strip())

            total_chars = sum(len(text) for text in instructions)
            logger.debug(
                f"Found {len(instructions)} enabled custom instructions ({total_chars} chars)"
            )
            return instructions

        except Exception as e:
            logger.error(f"Failed to get custom instructions from collection: {str(e)}")
            return []

    @staticmethod
    def _get_scene_context(context: bpy.types.Context) -> Dict[str, Any]:
        """Get scene context information for intelligent system message generation."""
        try:
            scene = context.scene

            # Count objects by type
            object_counts = {}
            for obj in scene.objects:
                obj_type = obj.type
                object_counts[obj_type] = object_counts.get(obj_type, 0) + 1

            # Count materials
            material_count = len(bpy.data.materials)

            # Count collections
            collection_count = (
                len(scene.collection.children) + 1
            )  # +1 for master collection

            # Get total object count
            total_objects = len(scene.objects)
            visible_objects = len([obj for obj in scene.objects if obj.visible_get()])
            selected_objects = len(context.selected_objects)

            return {
                "object_count": total_objects,
                "visible_objects": visible_objects,
                "selected_objects": selected_objects,
                "object_counts": object_counts,
                "material_count": material_count,
                "collection_count": collection_count,
                "scene_name": scene.name,
            }

        except Exception as e:
            logger.error(f"Failed to get scene context: {str(e)}")
            return {
                "object_count": 0,
                "visible_objects": 0,
                "selected_objects": 0,
                "object_counts": {},
                "material_count": 0,
                "collection_count": 1,
                "scene_name": "Unknown",
            }
