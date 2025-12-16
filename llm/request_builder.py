"""
Request builder for LLM API calls.

Prepares requests in the required format for the AI service.
"""

import json
import bpy 
from typing import Dict ,Any ,Optional ,List 

from ..utils .logger import logger
from ..utils .error_learning import error_learning 


class LLMRequestBuilder :
    """Builds LLM API requests in the required format."""

    DEFAULT_MODEL ="gpt-4.1-mini"
    SOFTWARE_NAME ="blender"

    @staticmethod 
    def _get_addon_info ()->Dict [str ,Any ]:
        """Extract addon information from bl_info."""
        try :

            import sys 
            addon_module =None 


            try :

                current_package =__name__ .split ('.')[0 ]
                addon_module =sys .modules .get (current_package )


                if addon_module and hasattr (addon_module ,'bl_info'):
                    logger .debug (f"Found addon module via package name: {current_package}")
                else :
                    addon_module =None 
            except Exception as e :
                logger .debug (f"Failed to get module via package name: {str(e)}")


            if not addon_module :
                for module_name ,module in sys .modules .items ():
                    if (hasattr (module ,'bl_info')and 
                    isinstance (module .bl_info ,dict )and 
                    module .bl_info .get ('name')=='Vibe4D'):
                        addon_module =module 
                        logger .debug (f"Found addon module via name search: {module_name}")
                        break 


            if not addon_module :
                for module_name ,module in sys .modules .items ():
                    if ('vibe4d'in module_name .lower ()and 
                    hasattr (module ,'bl_info')and 
                    isinstance (module .bl_info ,dict )):
                        addon_module =module 
                        logger .debug (f"Found addon module via name pattern: {module_name}")
                        break 

            if addon_module and hasattr (addon_module ,'bl_info'):
                bl_info =addon_module .bl_info 


                version_tuple =bl_info .get ('version',(0 ,0 ,0 ))
                version_str ='.'.join (map (str ,version_tuple ))

                return {
                "name":bl_info .get ('name','Unknown Addon'),
                "version":version_str ,
                "author":bl_info .get ('author','Unknown'),
                "description":bl_info .get ('description',''),
                "category":bl_info .get ('category','Unknown')
                }


            logger .warning ("Could not find bl_info, using fallback addon information")
            return {
            "name":"Vibe4D",
            "version":"1.0.0",
            "author":"Vibe4D Team",
            "description":"AI-powered Blender addon",
            "category":"Development"
            }

        except Exception as e :
            logger .error (f"Failed to extract addon info: {str(e)}")

            return {
            "name":"Vibe4D",
            "version":"1.0.0",
            "author":"Vibe4D Team",
            "description":"AI-powered Blender addon",
            "category":"Development"
            }

    @staticmethod 
    def _get_model_and_instructions (context ):
        """Get model and custom instructions from unified properties."""

        model_prop =getattr (context .scene ,'vibe4d_model',LLMRequestBuilder .DEFAULT_MODEL )


        instructions =getattr (context .scene ,'vibe4d_custom_instructions',[])

        return model_prop ,instructions 

    @staticmethod 
    def build_chat_request (
    context ,
    prompt :str ,
    user_id :str ,
    token :str ,
    model :Optional [str ]=None ,
    include_history :bool =True 
    )->Dict [str ,Any ]:
        """
        Build chat request with message history for /vibe4d/v1/chat endpoint.
        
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
        try :

            selected_model ,raw_instructions =LLMRequestBuilder ._get_model_and_instructions (context )
            selected_model =model or selected_model 


            instructions =LLMRequestBuilder ._get_enabled_instructions_from_collection (raw_instructions )


            blender_version =LLMRequestBuilder ._get_blender_version ()


            addon_info =LLMRequestBuilder ._get_addon_info ()


            messages =[]

            if include_history :

                recent_messages =LLMRequestBuilder ._get_chat_messages_from_history (context ,limit =10 )
                messages .extend (recent_messages )


            messages .append ({
            "role":"user",
            "content":prompt .strip ()
            })


            # NOTE: The legacy SQL-like query engine (`engine/query/*`) is currently disabled in this build.
            # Keeping schema summary empty prevents addon import failures.
            schema_summary = ""


            request ={
            "user":user_id ,
            "token":token ,
            "messages":messages ,
            "model":selected_model ,
            "instructions":instructions ,
            "tables_schemas_summary":schema_summary ,
            "software":{
            "name":LLMRequestBuilder .SOFTWARE_NAME ,
            "version":blender_version 
            },
            "addon":{
            "version":addon_info ["version"],
            "name":addon_info ["name"]
            }
            }

            logger .debug (f"Built chat request with {len(messages)} messages")
            return request 

        except Exception as e :
            logger .error (f"Failed to build chat request: {str(e)}")
            raise 

    @staticmethod 
    def build_request (
    context ,
    prompt :str ,
    user_id :str ,
    token :str ,
    model :Optional [str ]=None 
    )->Dict [str ,Any ]:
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
        return LLMRequestBuilder .build_chat_request (
        context =context ,
        prompt =prompt ,
        user_id =user_id ,
        token =token ,
        model =model ,
        include_history =True 
        )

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
                            "selected_only": {
                                "type": "boolean",
                                "description": "Only return selected objects"
                            },
                            "visible_only": {
                                "type": "boolean",
                                "description": "Only return visible objects"
                            },
                            "collection": {
                                "type": "string",
                                "description": "Filter by collection name"
                            },
                            "limit": {
                                "type": "integer",
                                "description": "Maximum number of objects to return (default 50, max 200)"
                            }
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
                            "name": {
                                "type": "string",
                                "description": "Name of the object to get details for"
                            }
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
                            "in_use_only": {
                                "type": "boolean",
                                "description": "Only return materials that are used by objects"
                            },
                            "limit": {
                                "type": "integer",
                                "description": "Maximum number of materials to return (default 50, max 200)"
                            }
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
                            "name": {
                                "type": "string",
                                "description": "Name of the material to get details for"
                            }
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
                            "include_hidden": {
                                "type": "boolean",
                                "description": "Include hidden collections and objects"
                            },
                            "root_object": {
                                "type": "string",
                                "description": "Focus on hierarchy starting from this object"
                            },
                            "root_collection": {
                                "type": "string",
                                "description": "Focus on hierarchy starting from this collection"
                            },
                            "max_depth": {
                                "type": "integer",
                                "description": "Maximum nesting depth to include (default 10)"
                            }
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
                            "material": {
                                "type": "string",
                                "description": "Find objects using this material"
                            },
                            "collection": {
                                "type": "string",
                                "description": "Find objects in this collection"
                            },
                            "parent": {
                                "type": "string",
                                "description": "Find children of this object"
                            },
                            "modifier_type": {
                                "type": "string",
                                "description": "Find objects with this modifier type (e.g., SUBSURF, MIRROR)"
                            },
                            "constraint_target": {
                                "type": "string",
                                "description": "Find objects with constraints targeting this object"
                            },
                            "limit": {
                                "type": "integer",
                                "description": "Maximum results to return (default 50)"
                            }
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

    @staticmethod
    def build_openrouter_request(
        context,
        prompt: str,
        model: Optional[str] = None,
        include_history: bool = True,
        tool_results: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """
        Build a request in OpenRouter/OpenAI format.
        """
        selected_model, raw_instructions = LLMRequestBuilder._get_model_and_instructions(context)
        selected_model = model or selected_model or LLMRequestBuilder.DEFAULT_MODEL
        
        if not selected_model:
            selected_model = LLMRequestBuilder.DEFAULT_MODEL

        blender_version = LLMRequestBuilder._get_blender_version()

        system_parts: List[str] = []
        system_parts.append(f"You are a helpful AI assistant for Blender {blender_version}, a 3D modeling and animation software.")
        system_parts.append("You can help users create, modify, and manipulate 3D scenes, objects, materials, and animations.")
        system_parts.append("You have access to tools to interact with Blender.")
        
        system_parts.append(f"""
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

        learned_errors = error_learning.get_error_summary_for_prompt(max_chars=1000)
        if learned_errors:
            system_parts.append(learned_errors)

        instructions = LLMRequestBuilder._get_enabled_instructions_from_collection(raw_instructions)
        if instructions and isinstance(instructions, list):
            system_parts.append("\nCustom instructions:\n" + "\n".join(instructions))

        system_content = "\n".join(system_parts)

        messages: List[Dict[str, Any]] = []
        if system_content:
            messages.append({"role": "system", "content": system_content})

        if include_history:
            messages.extend(LLMRequestBuilder._get_chat_messages_from_history(context, limit=10))

        if tool_results:
            for tool_result in tool_results:
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tool_result.get("tool_call_id"),
                        "content": json.dumps(tool_result.get("result", {})),
                    }
                )

        # Ensure prompt is never None
        user_content = (prompt or "").strip()
        if user_content:
            messages.append({"role": "user", "content": user_content})

        request: Dict[str, Any] = {"model": selected_model, "messages": messages, "stream": True}

        tools = LLMRequestBuilder._get_blender_tools()
        if tools:
            request["tools"] = tools
            request["tool_choice"] = "auto"

        return request

    @staticmethod 
    def _get_chat_messages_from_history (context ,limit :int =10 )->List [Dict [str ,Any ]]:
        """Get recent chat messages from history."""
        try :
            from ..utils .history_manager import history_manager 

            messages =history_manager .get_chat_messages (context )


            return messages [-limit :]if len (messages )>limit else messages 

        except Exception as e :
            logger .error (f"Failed to get chat messages from history: {str(e)}")
            return []

    @staticmethod 
    def _get_blender_version ()->str :
        """Get Blender version string."""
        try :
            version =bpy .app .version 

            return f"{version[0]}.{version[1]}"
        except Exception as e :
            logger .error (f"Failed to get Blender version: {str(e)}")
            return "4.4"

    @staticmethod 
    def _get_enabled_instructions (context )->List [str ]:
        """Get list of enabled custom instructions."""
        try :
            instructions =[]
            custom_instructions =getattr (context .scene ,'vibe4d_custom_instructions',[])

            for instruction in custom_instructions :
                if instruction .enabled and instruction .text .strip ():
                    instructions .append (instruction .text .strip ())

            logger .debug (f"Found {len(instructions)} enabled custom instructions")
            return instructions 

        except Exception as e :
            logger .error (f"Failed to get custom instructions: {str(e)}")
            return []

    @staticmethod 
    def _get_enabled_instructions_from_collection (custom_instructions )->List [str ]:
        """Get list of enabled custom instructions from a specific collection."""
        try :
            instructions =[]

            for instruction in custom_instructions :
                if instruction .enabled and instruction .text .strip ():
                    instructions .append (instruction .text .strip ())

            logger .debug (f"Found {len(instructions)} enabled custom instructions from collection")
            return instructions 

        except Exception as e :
            logger .error (f"Failed to get custom instructions from collection: {str(e)}")
            return []