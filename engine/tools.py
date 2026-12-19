"""
Tools module for Kiln addon.

Implements backend tools that can be called by the AI assistant:
- execute: Code execution
- scene_context: Comprehensive scene overview
- list_objects, get_object: Object introspection
- list_materials, get_material: Material introspection
- scene_hierarchy, find_related: Hierarchy and relationship queries
- viewport, see_render: Viewport and render capture
- render_async: Asynchronous render with callback support
"""

import bpy
from functools import partial
from .build_tools import TOOLS, build
import gpu
from gpu.types import GPUTexture
import base64
import array
import tempfile
import os
from typing import Dict, Any, List, Optional, Tuple
from mathutils import Vector, Matrix, Euler, Quaternion, Color

from ..utils.logger import logger
from ..utils.json_utils import to_json_serializable
from .executor import code_executor
from .render_manager import render_manager


class ToolsManager:
    """Manages and dispatches tool calls."""

    def __init__(self):
        self.tools = {
            **{name: partial(build, name) for name in TOOLS},
            "execute": self._execute_tool,
            "edit_selected": self._edit_selected,
            "scene_context": self._scene_context_tool,
            "viewport": self._viewport_tool,
            "add_viewport_render": self._viewport_tool,
            "see_viewport": self._viewport_tool,
            "see_render": self._see_render_tool,
            "render_async": self._render_async_tool,
            "get_render_result": self._get_render_result_tool,
            "cancel_render": self._cancel_render_tool,
            "list_active_renders": self._list_active_renders_tool,
            "list_objects": self._list_objects_tool,
            "get_object": self._get_object_tool,
            "list_materials": self._list_materials_tool,
            "get_material": self._get_material_tool,
            "scene_hierarchy": self._scene_hierarchy_tool,
            "find_related": self._find_related_tool,
            "api_introspect": self._api_introspect_tool,
        }

        render_manager.register_handlers()

    def handle_tool_call(
        self, tool_name: str, arguments: Dict[str, Any], context
    ) -> Tuple[bool, Any]:
        """Handle a tool call."""
        logger.info(
            f"handle_tool_call: tool={tool_name}, available tools={list(self.tools.keys())}"
        )
        if tool_name not in self.tools:
            logger.error(f"Unknown tool: {tool_name}")
            return False, {"result": f"Unknown tool: {tool_name}", "status": "error"}

        try:
            result = self.tools[tool_name](arguments, context)
            logger.info(f"Tool {tool_name} executed successfully: {type(result)}")
            return result
        except Exception as e:
            import traceback

            logger.error(f"Error in tool '{tool_name}': {str(e)}")
            logger.error(traceback.format_exc())
            return False, {"result": str(e), "status": "error"}

    def _edit_selected(self, arguments, context):
        """Return observed values, including a failure if Blender changed the input."""
        import math

        target = arguments.get("target")
        action = arguments.get("action")
        value = arguments.get("value")
        if (not isinstance(target, str) or action not in ("location", "scale", "color")
                or not isinstance(value, list) or len(value) != 3
                or not all(type(x) in (int, float) and math.isfinite(x) for x in value)):
            return False, "Expected target, action and three finite numbers"
        if action == "color" and not all(0 <= x <= 1 for x in value):
            return False, "RGB values must be between 0 and 1"
        result = bpy.ops.kiln.edit_selected("EXEC_DEFAULT", True, target=target, action=action, value=value)
        if "FINISHED" not in result:
            return False, "Select an editable object in Object Mode. Color requires a single-user mesh."
        obj = context.scene.objects[target]
        actual = (obj.active_material.diffuse_color[:3] if action == "color"
                  else list(getattr(obj, action)))
        ok = all(math.isclose(a, b, abs_tol=1e-5, rel_tol=1e-5) for a, b in zip(actual, value))
        observed = {"object": target, action: actual, "verified": ok}
        if obj.type == "MESH" and action in ("location", "scale"):
            evaluated = obj.evaluated_get(context.evaluated_depsgraph_get())
            if evaluated.type == "MESH" and evaluated.data.vertices:
                # A transformed bounding box encloses the mesh. Its corners need
                # not touch the mesh, particularly after rotation.
                corners = [evaluated.matrix_world @ Vector(v) for v in evaluated.bound_box]
                observed["bounding_box_world_z_range"] = [
                    min(v.z for v in corners), max(v.z for v in corners)
                ]
        return ok, observed

    def _execute_tool(self, arguments: Dict[str, Any], context) -> Tuple[bool, Any]:
        """Execute Python code."""
        try:
            code = arguments.get("code", "")
            if not code:
                return False, {"result": "No code provided", "status": "error"}

            prepare_success, prepare_error = code_executor.prepare_execution(code)
            if not prepare_success:
                return False, {"result": prepare_error or "Code preparation failed"}

            success, error = code_executor.execute_code(context)

            if success:

                console_output = getattr(context.scene, "kiln_console_output", "")
                if console_output:
                    result = console_output
                else:
                    result = "Code executed successfully"

                return True, {"result": result, "status": "success"}
            else:
                return False, {
                    "result": error or "Code execution failed",
                    "status": "error",
                }

        except Exception as e:
            logger.error(f"Execute tool error: {str(e)}")
            return False, {"result": f"Execution error: {str(e)}"}

    def _get_object_statistics(self, context) -> Dict[str, Any]:
        """Get object counts and selection info."""
        type_counts = {}
        selected_names = []

        for obj in context.scene.objects:
            obj_type = obj.type
            type_counts[obj_type] = type_counts.get(obj_type, 0) + 1

            if obj.select_get() and len(selected_names) < 20:
                selected_names.append(obj.name)

        active_obj = context.active_object

        return {
            "total": len(context.scene.objects),
            "by_type": type_counts,
            "selected": selected_names,
            "active": active_obj.name if active_obj else None,
            "active_type": active_obj.type if active_obj else None,
        }

    def _get_material_summary(self) -> Dict[str, Any]:
        """Get material count and names."""
        materials = list(bpy.data.materials)
        material_names = [mat.name for mat in materials[:30]]

        return {"total": len(materials), "names": material_names}

    def _get_collection_summary(self, context) -> Dict[str, Any]:
        """Get collection hierarchy summary."""

        def get_collection_names(collection, names_list):
            names_list.append(collection.name)
            for child in collection.children:
                get_collection_names(child, names_list)

        collection_names = []
        get_collection_names(context.scene.collection, collection_names)

        return {"total": len(collection_names), "names": collection_names}

    def _detect_background_type(self, world) -> str:
        """Detect world background type from node tree."""
        if not world or not world.use_nodes or not world.node_tree:
            return "COLOR"

        for node in world.node_tree.nodes:
            if node.type == "TEX_ENVIRONMENT":
                return "HDRI"
            elif node.type == "TEX_SKY":
                return "SKY"
            elif node.type == "BACKGROUND":
                for link in world.node_tree.links:
                    if (
                        link.to_node == node
                        and link.from_node.type == "TEX_ENVIRONMENT"
                    ):
                        return "HDRI"

        return "COLOR"

    def _get_world_summary(self, context) -> Dict[str, Any]:
        """Get world/environment info."""
        world = context.scene.world
        if not world:
            return {"name": None, "use_nodes": False, "background_type": None}

        background_type = self._detect_background_type(world)

        return {
            "name": world.name,
            "use_nodes": world.use_nodes,
            "background_type": background_type,
        }

    def _get_camera_info(self, context) -> Dict[str, Any]:
        """Get active camera details."""
        camera_obj = context.scene.camera
        if not camera_obj or not camera_obj.data:
            return {
                "name": None,
                "type": None,
                "focal_length": None,
                "sensor_width": None,
                "dof_enabled": False,
            }

        camera_data = camera_obj.data
        camera_info = {
            "name": camera_obj.name,
            "type": camera_data.type,
            "focal_length": camera_data.lens,
            "sensor_width": camera_data.sensor_width,
            "dof_enabled": camera_data.dof.use_dof,
        }

        if camera_data.dof.use_dof:
            camera_info["dof_focus_distance"] = camera_data.dof.focus_distance
            camera_info["dof_aperture_fstop"] = camera_data.dof.aperture_fstop

        return camera_info

    def _scene_context_tool(
        self, arguments: Dict[str, Any], context
    ) -> Tuple[bool, Any]:
        """Get comprehensive scene context information."""
        try:
            scene = context.scene
            render = scene.render

            scene_info = {
                "scene_name": scene.name,
                "frame": {
                    "current": scene.frame_current,
                    "start": scene.frame_start,
                    "end": scene.frame_end,
                    "fps": render.fps,
                },
                "render": {
                    "engine": render.engine,
                    "resolution": [render.resolution_x, render.resolution_y],
                    "percentage": render.resolution_percentage,
                    "samples": (
                        getattr(getattr(render, "cycles", None), "samples", None)
                        if render.engine == "CYCLES"
                        else None
                    ),
                },
                "camera": self._get_camera_info(context),
                "objects": self._get_object_statistics(context),
                "materials": self._get_material_summary(),
                "collections": self._get_collection_summary(context),
                "world": self._get_world_summary(context),
            }

            scene_info = to_json_serializable(scene_info)

            return True, {"result": scene_info}

        except Exception as e:
            logger.error(f"Scene context tool error: {str(e)}")
            import traceback

            logger.error(f"Full traceback: {traceback.format_exc()}")
            return False, {"result": f"Scene context error: {str(e)}"}

    def _viewport_tool(self, arguments, context):
        """Capture only a 3D area. Never fall back to a window screenshot."""
        if bpy.app.background or not context.screen:
            return False, "No interactive viewport. Use review_mesh instead."
        from ..ui.advanced.manager import ui_manager

        areas = [
            a
            for a in context.screen.areas
            if a.type == "VIEW_3D" and a != ui_manager.state.target_area
        ]
        if not areas:
            return False, "Open a separate 3D viewport for review."
        area = max(areas, key=lambda a: a.width * a.height)
        space = area.spaces.active
        region = space.region_3d
        camera_view = arguments.get("view") == "camera"
        if camera_view and (
            not context.scene.camera
            or space.region_quadviews
            or space.lock_camera
            or space.use_local_camera
        ):
            return (
                False,
                "Camera review needs an unlocked scene camera and a single view",
            )
        shading = space.shading
        previous = shading.type
        mode = arguments.get("shading_mode", previous)
        if mode not in {"SOLID", "WIREFRAME", "MATERIAL", "RENDERED"}:
            return False, "Invalid viewport shading"
        previous_view = region.view_perspective
        previous_zoom = region.view_camera_zoom
        previous_offset = region.view_camera_offset[:]
        try:
            if camera_view:
                region.view_perspective = "CAMERA"
                region.view_camera_zoom = 0
                region.view_camera_offset = (0, 0)
            with tempfile.TemporaryDirectory() as folder:
                path = os.path.join(folder, "review.png")
                if mode != previous:
                    shading.type = mode
                area.tag_redraw()
                bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=1)
                # redraw_timer can clear the area override. Establish it after redraw.
                with context.temp_override(area=area):
                    if "FINISHED" not in bpy.ops.screen.screenshot_area(filepath=path):
                        return False, "Viewport capture unavailable"
                image = bpy.data.images.load(path, check_existing=False)
                try:
                    w, h = image.size
                    if min(w, h) < 64 or w > area.width + 2 or h > area.height + 2:
                        return (
                            False,
                            "Invalid viewport dimensions. Use review_mesh instead.",
                        )
                    if max(w, h) > 1024:
                        ratio = 1024 / max(w, h)
                        image.scale(max(1, round(w * ratio)), max(1, round(h * ratio)))
                        image.save()
                    width, height = image.size
                finally:
                    bpy.data.images.remove(image)
                with open(path, "rb") as f:
                    png = f.read()
                if not png.startswith(b"\x89PNG") or len(png) > 5_000_000:
                    return False, "Expected a PNG viewport image under 5 MB"
                return True, {
                    "result": {
                        "data_uri": "data:image/png;base64,"
                        + base64.b64encode(png).decode("ascii"),
                        "width": width,
                        "height": height,
                        "original_viewport_size": [w, h],
                        "size_bytes": len(png),
                        "format": "PNG",
                        "shading_mode": mode,
                    }
                }
        finally:
            if camera_view:
                region.view_camera_zoom = previous_zoom
                region.view_camera_offset = previous_offset
                region.view_perspective = previous_view
                area.tag_redraw()
            if shading.type != previous:
                shading.type = previous
                area.tag_redraw()

    def _see_render_tool(self, arguments: Dict[str, Any], context) -> Tuple[bool, Any]:
        """Render current scene with active camera and return as base64 data URI."""
        try:
            logger.info("Starting render with active camera")

            result_data = render_manager.render_sync()

            return True, {"result": result_data}

        except Exception as e:
            logger.error(f"Render tool failed: {str(e)}")
            import traceback

            logger.error(f"Full traceback: {traceback.format_exc()}")
            return False, {"result": f"Render failed: {str(e)}"}

    def _render_async_tool(
        self, arguments: Dict[str, Any], context
    ) -> Tuple[bool, Any]:
        """Start an asynchronous render operation with callback support."""
        try:
            scene_name = arguments.get("scene_name", None)
            camera_name = arguments.get("camera_name", None)
            output_path = arguments.get("output_path", None)

            completion_data = {}
            error_data = {}

            def on_complete(result_data):
                """Callback for render completion."""
                completion_data["result"] = result_data
                completion_data["completed"] = True
                logger.info(
                    f"Async render completed: {result_data.get('render_id', 'unknown')}"
                )

            def on_error(error_msg):
                """Callback for render error."""
                error_data["error"] = error_msg
                error_data["failed"] = True
                logger.error(f"Async render failed: {error_msg}")

            render_id = render_manager.start_render_with_callback(
                scene_name=scene_name,
                camera_name=camera_name,
                on_complete=on_complete,
                on_error=on_error,
                output_path=output_path,
            )

            if not render_id:
                return False, {"result": "Failed to start render"}

            result_data = {
                "render_id": render_id,
                "status": "started",
                "message": f"Async render started with ID: {render_id}",
                "scene_name": scene_name or context.scene.name,
                "camera_name": camera_name
                or (context.scene.camera.name if context.scene.camera else None),
            }

            return True, {"result": result_data}

        except Exception as e:
            logger.error(f"Async render tool error: {str(e)}")
            return False, {"result": f"Async render error: {str(e)}"}

    def _get_render_result_tool(
        self, arguments: Dict[str, Any], context
    ) -> Tuple[bool, Any]:
        """Get the result of an async render operation."""
        try:
            render_id = arguments.get("render_id", "")
            if not render_id:
                return False, {"result": "No render ID provided"}

            result_data = render_manager.get_render_result(render_id)

            if result_data:
                return True, {"result": result_data}
            else:

                if render_manager.is_render_active(render_id):
                    return True, {
                        "result": {"status": "rendering", "render_id": render_id}
                    }
                else:
                    return False, {
                        "result": f"Render result not found for ID: {render_id}"
                    }

        except Exception as e:
            logger.error(f"Get render result tool error: {str(e)}")
            return False, {"result": f"Get render result error: {str(e)}"}

    def _cancel_render_tool(
        self, arguments: Dict[str, Any], context
    ) -> Tuple[bool, Any]:
        """Cancel an active render operation."""
        try:
            render_id = arguments.get("render_id", "")
            if not render_id:
                return False, {"result": "No render ID provided"}

            success = render_manager.cancel_render(render_id)

            if success:
                return True, {"result": f"Render {render_id} cancelled successfully"}
            else:
                return False, {"result": f"Failed to cancel render {render_id}"}

        except Exception as e:
            logger.error(f"Cancel render tool error: {str(e)}")
            return False, {"result": f"Cancel render error: {str(e)}"}

    def _list_active_renders_tool(
        self, arguments: Dict[str, Any], context
    ) -> Tuple[bool, Any]:
        """List all active render operations."""
        try:
            active_renders = render_manager.get_active_renders()

            result_data = {
                "active_renders": active_renders,
                "count": len(active_renders),
            }

            return True, {"result": result_data}

        except Exception as e:
            logger.error(f"List active renders tool error: {str(e)}")
            return False, {"result": f"List active renders error: {str(e)}"}

    def _list_objects_tool(
        self, arguments: Dict[str, Any], context
    ) -> Tuple[bool, Any]:
        """List objects with optional filters."""
        try:
            type_filter = arguments.get("type_filter", None)
            selected_only = arguments.get("selected_only", False)
            visible_only = arguments.get("visible_only", False)
            collection = arguments.get("collection", None)
            limit = arguments.get("limit", 50)

            if limit < 1:
                limit = 50
            if limit > 200:
                limit = 200

            if type_filter:
                if isinstance(type_filter, str):
                    type_filter = [type_filter.upper()]
                elif isinstance(type_filter, list):
                    type_filter = [
                        t.upper() if isinstance(t, str) else str(t).upper()
                        for t in type_filter
                    ]
                else:
                    type_filter = [str(type_filter).upper()]

            objects_list = []
            filtered_count = 0
            total_count = len(context.scene.objects)

            for obj in context.scene.objects:
                if type_filter and obj.type not in type_filter:
                    continue

                if selected_only and not obj.select_get():
                    continue

                if visible_only and not obj.visible_get():
                    continue

                if collection:
                    obj_collections = [col.name for col in obj.users_collection]
                    if collection not in obj_collections:
                        continue

                filtered_count += 1

                if len(objects_list) < limit:
                    obj_data = {
                        "name": obj.name,
                        "type": obj.type,
                        "location": to_json_serializable(obj.location),
                        "visible": obj.visible_get(),
                        "selected": obj.select_get(),
                        "parent": obj.parent.name if obj.parent else None,
                        "collection": (
                            obj.users_collection[0].name
                            if obj.users_collection
                            else None
                        ),
                    }

                    objects_list.append(obj_data)

            result = {
                "objects": objects_list,
                "count": total_count,
                "filtered_count": filtered_count,
                "truncated": filtered_count > limit,
            }

            result = to_json_serializable(result)
            return True, {"result": result}

        except Exception as e:
            logger.error(f"List objects tool error: {str(e)}")
            import traceback

            logger.error(f"Full traceback: {traceback.format_exc()}")
            return False, {"result": f"List objects error: {str(e)}"}

    def _extract_object_modifiers(self, obj) -> List[Dict[str, Any]]:
        """Extract modifier information from object."""
        modifiers = []
        for mod in obj.modifiers:
            mod_data = {
                "name": mod.name,
                "type": mod.type,
                "show_viewport": mod.show_viewport,
                "show_render": mod.show_render,
                "params": {},
            }

            if mod.type == "SUBSURF":
                mod_data["params"] = {
                    "levels": mod.levels,
                    "render_levels": mod.render_levels,
                    "subdivision_type": mod.subdivision_type,
                }
            elif mod.type == "ARRAY":
                mod_data["params"] = {
                    "count": mod.count,
                    "use_relative_offset": mod.use_relative_offset,
                    "relative_offset_displace": (
                        to_json_serializable(mod.relative_offset_displace)
                        if hasattr(mod, "relative_offset_displace")
                        else None
                    ),
                }
            elif mod.type == "MIRROR":
                mod_data["params"] = {
                    "use_axis": list(mod.use_axis),
                    "use_bisect_axis": list(mod.use_bisect_axis),
                    "mirror_object": (
                        mod.mirror_object.name if mod.mirror_object else None
                    ),
                }
            elif mod.type == "BEVEL":
                mod_data["params"] = {
                    "width": mod.width,
                    "segments": mod.segments,
                    "limit_method": mod.limit_method,
                }
            elif mod.type == "SOLIDIFY":
                mod_data["params"] = {
                    "thickness": mod.thickness,
                    "offset": mod.offset,
                    "use_rim": mod.use_rim,
                }
            elif mod.type == "BOOLEAN":
                mod_data["params"] = {
                    "operation": mod.operation,
                    "object": mod.object.name if mod.object else None,
                    "solver": mod.solver,
                }
            elif mod.type == "ARMATURE":
                mod_data["params"] = {
                    "object": mod.object.name if mod.object else None,
                    "use_vertex_groups": mod.use_vertex_groups,
                }
            elif mod.type == "SHRINKWRAP":
                mod_data["params"] = {
                    "target": mod.target.name if mod.target else None,
                    "wrap_method": mod.wrap_method,
                }

            modifiers.append(mod_data)

        return modifiers

    def _extract_object_constraints(self, obj) -> List[Dict[str, Any]]:
        """Extract constraint information from object."""
        constraints = []
        for constraint in obj.constraints:
            constraint_data = {
                "name": constraint.name,
                "type": constraint.type,
                "enabled": constraint.enabled,
                "influence": constraint.influence,
                "target": constraint.target.name if constraint.target else None,
            }
            constraints.append(constraint_data)

        return constraints

    def _extract_mesh_data(self, obj) -> Dict[str, Any]:
        """Extract mesh-specific data."""
        if not obj.data or obj.type != "MESH":
            return {}

        mesh = obj.data
        return {
            "vertices": len(mesh.vertices),
            "edges": len(mesh.edges),
            "faces": len(mesh.polygons),
            "has_uv": len(mesh.uv_layers) > 0,
            "has_vertex_colors": len(mesh.vertex_colors) > 0,
        }

    def _extract_light_data(self, obj) -> Dict[str, Any]:
        """Extract light-specific data."""
        if not obj.data or obj.type != "LIGHT":
            return {}

        light = obj.data
        light_data = {
            "light_type": light.type,
            "energy": light.energy,
            "color": to_json_serializable(light.color),
            "shadow": light.use_shadow,
        }

        if light.type == "AREA":
            light_data["size"] = light.size
            light_data["shape"] = light.shape

        return light_data

    def _extract_camera_data(self, obj) -> Dict[str, Any]:
        """Extract camera-specific data."""
        if not obj.data or obj.type != "CAMERA":
            return {}

        camera = obj.data
        camera_data = {
            "camera_type": camera.type,
            "focal_length": camera.lens,
            "sensor_width": camera.sensor_width,
            "dof_enabled": camera.dof.use_dof,
        }

        if camera.dof.use_dof:
            camera_data["dof_focus_distance"] = camera.dof.focus_distance
            camera_data["dof_aperture_fstop"] = camera.dof.aperture_fstop

        return camera_data

    def _extract_armature_data(self, obj) -> Dict[str, Any]:
        """Extract armature-specific data."""
        if not obj.data or obj.type != "ARMATURE":
            return {}

        armature = obj.data
        return {
            "bones_count": len(armature.bones),
            "bone_names": [bone.name for bone in armature.bones[:50]],
        }

    def _get_object_tool(self, arguments: Dict[str, Any], context) -> Tuple[bool, Any]:
        """Get detailed object information by name."""
        try:
            obj_name = arguments.get("name", "")
            if not obj_name:
                return False, {"result": "Object name is required"}

            obj = bpy.data.objects.get(obj_name)
            if not obj:
                return False, {"result": f"Object '{obj_name}' not found"}

            import math

            obj_data = {
                "name": obj.name,
                "type": obj.type,
                "location": to_json_serializable(obj.location),
                "rotation": [math.degrees(r) for r in obj.rotation_euler],
                "scale": to_json_serializable(obj.scale),
                "visible": obj.visible_get(),
                "selected": obj.select_get(),
                "active": obj == context.active_object,
                "parent": obj.parent.name if obj.parent else None,
                "children": [child.name for child in obj.children],
                "collections": [col.name for col in obj.users_collection],
                "modifiers": self._extract_object_modifiers(obj),
                "constraints": self._extract_object_constraints(obj),
                "materials": [
                    slot.material.name for slot in obj.material_slots if slot.material
                ],
            }

            if obj.type == "MESH":
                obj_data["data"] = self._extract_mesh_data(obj)
            elif obj.type == "LIGHT":
                obj_data["data"] = self._extract_light_data(obj)
            elif obj.type == "CAMERA":
                obj_data["data"] = self._extract_camera_data(obj)
            elif obj.type == "ARMATURE":
                obj_data["data"] = self._extract_armature_data(obj)
            else:
                obj_data["data"] = {}

            obj_data = to_json_serializable(obj_data)

            return True, {"result": obj_data}

        except Exception as e:
            logger.error(f"Get object tool error: {str(e)}")
            import traceback

            logger.error(f"Full traceback: {traceback.format_exc()}")
            return False, {"result": f"Get object error: {str(e)}"}

    def _list_materials_tool(
        self, arguments: Dict[str, Any], context
    ) -> Tuple[bool, Any]:
        """List all materials with basic info."""
        try:
            in_use_only = arguments.get("in_use_only", False)
            limit = arguments.get("limit", 50)

            if limit < 1:
                limit = 50
            if limit > 200:
                limit = 200

            materials_list = []
            total_count = len(bpy.data.materials)

            for mat in bpy.data.materials:
                if in_use_only and mat.users == 0:
                    continue

                if len(materials_list) >= limit:
                    break

                mat_data = {
                    "name": mat.name,
                    "use_nodes": mat.use_nodes,
                    "users": mat.users,
                    "blend_method": mat.blend_method,
                    "is_grease_pencil": mat.is_grease_pencil,
                }

                materials_list.append(mat_data)

            filtered_count = len(materials_list)
            truncated = filtered_count < total_count if not in_use_only else False

            result = {
                "materials": materials_list,
                "count": total_count,
                "filtered_count": filtered_count,
                "truncated": truncated,
            }

            result = to_json_serializable(result)
            return True, {"result": result}

        except Exception as e:
            logger.error(f"List materials tool error: {str(e)}")
            import traceback

            logger.error(f"Full traceback: {traceback.format_exc()}")
            return False, {"result": f"List materials error: {str(e)}"}

    def _extract_input_values(self, node) -> Dict[str, Any]:
        """Extract input values from a node (non-linked sockets only)."""
        inputs = {}
        for socket in node.inputs:
            if socket.is_linked:
                continue
            if not hasattr(socket, "default_value"):
                continue

            value = socket.default_value
            inputs[socket.name] = to_json_serializable(value)

        return inputs

    def _extract_node(self, node) -> Dict[str, Any]:
        """Extract node information."""
        node_data = {
            "name": node.name,
            "type": node.type,
            "location": to_json_serializable(node.location),
        }

        inputs = self._extract_input_values(node)
        if inputs:
            node_data["inputs"] = inputs

        outputs_connected = []
        for output in node.outputs:
            if output.is_linked:
                outputs_connected.append(output.name)
        if outputs_connected:
            node_data["outputs_connected"] = outputs_connected

        if node.type == "TEX_IMAGE":
            if hasattr(node, "image") and node.image:
                node_data["image"] = {
                    "name": node.image.name,
                    "filepath": (
                        os.path.basename(node.image.filepath)
                        if node.image.filepath
                        else None
                    ),
                }

        elif node.type == "BSDF_PRINCIPLED":
            principled_inputs = {}
            for key in [
                "Base Color",
                "Metallic",
                "Roughness",
                "Specular",
                "Emission",
                "Alpha",
            ]:
                if key in inputs:
                    principled_inputs[key] = inputs[key]
            if principled_inputs:
                node_data["shader_params"] = principled_inputs

        elif node.type in ["MIX_SHADER", "MIX_RGB"]:
            if "Fac" in inputs:
                node_data["fac"] = inputs["Fac"]

        elif node.type == "MATH":
            if hasattr(node, "operation"):
                node_data["operation"] = node.operation

        elif node.type == "MAPPING":
            mapping_inputs = {}
            for key in ["Location", "Rotation", "Scale"]:
                if key in inputs:
                    mapping_inputs[key] = inputs[key]
            if mapping_inputs:
                node_data["transform"] = mapping_inputs

        return node_data

    def _extract_node_tree(self, material) -> Optional[Dict[str, Any]]:
        """Extract node tree from material."""
        if not material.use_nodes or not material.node_tree:
            return None

        node_tree = material.node_tree
        nodes_list = []
        connections_list = []

        for node in node_tree.nodes:
            if len(nodes_list) >= 30:
                break
            node_data = self._extract_node(node)
            nodes_list.append(node_data)

        for link in node_tree.links:
            try:
                connection = {
                    "from_node": link.from_node.name,
                    "from_socket": link.from_socket.name,
                    "to_node": link.to_node.name,
                    "to_socket": link.to_socket.name,
                }
                connections_list.append(connection)
            except Exception:
                continue

        node_tree_data = {"nodes": nodes_list, "connections": connections_list}

        if len(node_tree.nodes) > 30:
            node_tree_data["truncated"] = True
            node_tree_data["total_nodes"] = len(node_tree.nodes)

        return node_tree_data

    def _get_material_tool(
        self, arguments: Dict[str, Any], context
    ) -> Tuple[bool, Any]:
        """Get detailed material information by name."""
        try:
            mat_name = arguments.get("name", "")
            if not mat_name:
                return False, {"result": "Material name is required"}

            mat = bpy.data.materials.get(mat_name)
            if not mat:
                return False, {"result": f"Material '{mat_name}' not found"}

            mat_data = {
                "name": mat.name,
                "use_nodes": mat.use_nodes,
                "users": mat.users,
                "blend_method": mat.blend_method,
            }

            # Add shadow method only if available (Blender version dependent)
            if hasattr(mat, "shadow_method"):
                mat_data["shadow_method"] = mat.shadow_method
            elif hasattr(mat, "shadow_cast_method"):
                mat_data["shadow_method"] = mat.shadow_cast_method

            properties = {}
            if hasattr(mat, "diffuse_color"):
                properties["diffuse_color"] = to_json_serializable(mat.diffuse_color)
            if hasattr(mat, "metallic"):
                properties["metallic"] = mat.metallic
            if hasattr(mat, "roughness"):
                properties["roughness"] = mat.roughness
            if hasattr(mat, "specular_intensity"):
                properties["specular_intensity"] = mat.specular_intensity

            if properties:
                mat_data["properties"] = properties

            node_tree_data = self._extract_node_tree(mat)
            if node_tree_data:
                mat_data["node_tree"] = node_tree_data

            used_by = []
            for obj in bpy.data.objects:
                if len(used_by) >= 20:
                    break
                for slot in obj.material_slots:
                    if slot.material == mat:
                        used_by.append(obj.name)
                        break

            if used_by:
                mat_data["used_by"] = used_by

            mat_data = to_json_serializable(mat_data)

            return True, {"result": mat_data}

        except Exception as e:
            logger.error(f"Get material tool error: {str(e)}")
            import traceback

            logger.error(f"Full traceback: {traceback.format_exc()}")
            return False, {"result": f"Get material error: {str(e)}"}

    def _build_collection_tree(
        self,
        collection,
        depth: int = 0,
        max_depth: int = 10,
        include_hidden: bool = False,
    ) -> Dict[str, Any]:
        """Build recursive collection tree structure."""
        if depth >= max_depth:
            return {"truncated": True}

        if not include_hidden and collection.hide_viewport:
            return None

        result = {
            "objects": [
                obj.name
                for obj in collection.objects
                if include_hidden or obj.visible_get()
            ],
            "children": {},
        }

        for child_col in collection.children:
            child_tree = self._build_collection_tree(
                child_col, depth + 1, max_depth, include_hidden
            )
            if child_tree is not None:
                result["children"][child_col.name] = child_tree

        return result

    def _build_object_tree(
        self,
        obj,
        depth: int = 0,
        max_depth: int = 10,
        include_hidden: bool = False,
        visited: Optional[set] = None,
    ) -> Dict[str, Any]:
        """Build recursive object parent-child tree structure."""
        if visited is None:
            visited = set()

        if obj.name in visited:
            return {"type": obj.type, "circular": True}

        if depth >= max_depth:
            return {"type": obj.type, "truncated": True}

        if not include_hidden and not obj.visible_get():
            return None

        visited.add(obj.name)

        result = {"type": obj.type, "children": {}}

        for child in obj.children:
            child_tree = self._build_object_tree(
                child, depth + 1, max_depth, include_hidden, visited.copy()
            )
            if child_tree is not None:
                result["children"][child.name] = child_tree

        return result

    def _scene_hierarchy_tool(
        self, arguments: Dict[str, Any], context
    ) -> Tuple[bool, Any]:
        """Get scene hierarchy of collections and objects."""
        try:
            include_hidden = arguments.get("include_hidden", False)
            max_depth = arguments.get("max_depth", 10)
            root_object = arguments.get("root_object", None)
            root_collection = arguments.get("root_collection", None)

            if max_depth < 1:
                max_depth = 1
            if max_depth > 20:
                max_depth = 20

            result = {}

            if root_object:
                obj = bpy.data.objects.get(root_object)
                if not obj:
                    return False, {"result": f"Object '{root_object}' not found"}

                object_hierarchy = self._build_object_tree(
                    obj, max_depth=max_depth, include_hidden=include_hidden
                )
                if object_hierarchy:
                    result["object_hierarchy"] = {root_object: object_hierarchy}
                else:
                    return False, {
                        "result": f"Could not build hierarchy for object '{root_object}'"
                    }

                result = to_json_serializable(result)
                return True, {"result": result}

            if root_collection:
                collection = bpy.data.collections.get(root_collection)
                if not collection:
                    return False, {
                        "result": f"Collection '{root_collection}' not found"
                    }

                collection_tree = self._build_collection_tree(
                    collection, max_depth=max_depth, include_hidden=include_hidden
                )
                if collection_tree:
                    result["collections"] = {root_collection: collection_tree}
                else:
                    return False, {
                        "result": f"Could not build hierarchy for collection '{root_collection}'"
                    }

                result = to_json_serializable(result)
                return True, {"result": result}

            scene_collection = context.scene.collection

            total_objects = len(context.scene.objects)
            total_collections = len(bpy.data.collections)

            if total_objects > 100:
                result["note"] = (
                    "Scene too large for full hierarchy. Use root_collection or root_object to focus."
                )
                result["stats"] = {
                    "total_objects": total_objects,
                    "total_collections": total_collections,
                    "collections_summary": [
                        f"{col .name } ({len (col .objects )} objs)"
                        for col in bpy.data.collections[:20]
                    ],
                }
                result = to_json_serializable(result)
                return True, {"result": result}

            collections_tree = self._build_collection_tree(
                scene_collection, max_depth=max_depth, include_hidden=include_hidden
            )
            if collections_tree:
                result["collections"] = {scene_collection.name: collections_tree}

            object_hierarchy = {}
            root_objects = [obj for obj in context.scene.objects if not obj.parent]
            for root_obj in root_objects:
                obj_tree = self._build_object_tree(
                    root_obj, max_depth=max_depth, include_hidden=include_hidden
                )
                if obj_tree:
                    object_hierarchy[root_obj.name] = obj_tree

            if object_hierarchy:
                result["object_hierarchy"] = object_hierarchy

            orphan_objects = []
            for obj in context.scene.objects:
                if not obj.users_collection:
                    if include_hidden or obj.visible_get():
                        orphan_objects.append(obj.name)

            if orphan_objects:
                result["orphan_objects"] = orphan_objects

            max_collection_depth = 0

            def get_collection_depth(col_tree, depth=0):
                nonlocal max_collection_depth
                if depth > max_collection_depth:
                    max_collection_depth = depth
                for child in col_tree.get("children", {}).values():
                    get_collection_depth(child, depth + 1)

            if collections_tree:
                get_collection_depth(collections_tree)

            max_object_depth = 0

            def get_object_depth(obj_tree, depth=0):
                nonlocal max_object_depth
                if depth > max_object_depth:
                    max_object_depth = depth
                for child in obj_tree.get("children", {}).values():
                    get_object_depth(child, depth + 1)

            for obj_tree in object_hierarchy.values():
                get_object_depth(obj_tree)

            result["stats"] = {
                "total_collections": total_collections,
                "total_objects": total_objects,
                "max_depth": max(max_collection_depth, max_object_depth),
            }

            result = to_json_serializable(result)
            return True, {"result": result}

        except Exception as e:
            logger.error(f"Scene hierarchy tool error: {str(e)}")
            import traceback

            logger.error(f"Full traceback: {traceback.format_exc()}")
            return False, {"result": f"Scene hierarchy error: {str(e)}"}

    def _find_by_material(
        self, material_name: str, context, limit: int = 50
    ) -> List[Dict[str, Any]]:
        """Find objects using a specific material."""
        results = []
        material = bpy.data.materials.get(material_name)
        if not material:
            return results

        for obj in context.scene.objects:
            if len(results) >= limit:
                break
            if obj.type in ("MESH", "CURVE", "SURFACE", "META", "FONT"):
                for slot in obj.material_slots:
                    if slot.material == material:
                        results.append({"name": obj.name, "type": obj.type})
                        break
        return results

    def _find_by_collection(
        self, collection_name: str, context, limit: int = 50
    ) -> List[Dict[str, Any]]:
        """Find objects in a specific collection."""
        results = []
        collection = bpy.data.collections.get(collection_name)
        if not collection:
            return results

        for obj in collection.objects:
            if len(results) >= limit:
                break
            results.append({"name": obj.name, "type": obj.type})
        return results

    def _find_children(
        self, parent_name: str, context, limit: int = 50
    ) -> List[Dict[str, Any]]:
        """Find children of a specific object."""
        results = []
        parent = bpy.data.objects.get(parent_name)
        if not parent:
            return results

        for child in parent.children:
            if len(results) >= limit:
                break
            results.append({"name": child.name, "type": child.type})
        return results

    def _find_by_modifier(
        self, modifier_type: str, context, limit: int = 50
    ) -> List[Dict[str, Any]]:
        """Find objects with a specific modifier type."""
        results = []
        modifier_type_upper = modifier_type.upper()

        for obj in context.scene.objects:
            if len(results) >= limit:
                break
            for mod in obj.modifiers:
                if mod.type == modifier_type_upper:
                    results.append({"name": obj.name, "type": obj.type})
                    break
        return results

    def _find_by_constraint_target(
        self, target_name: str, context, limit: int = 50
    ) -> List[Dict[str, Any]]:
        """Find objects with constraints targeting a specific object."""
        results = []
        target = bpy.data.objects.get(target_name)
        if not target:
            return results

        for obj in context.scene.objects:
            if len(results) >= limit:
                break
            for constraint in obj.constraints:
                if hasattr(constraint, "target") and constraint.target == target:
                    results.append({"name": obj.name, "type": obj.type})
                    break
        return results

    def _find_related_tool(
        self, arguments: Dict[str, Any], context
    ) -> Tuple[bool, Any]:
        """Find objects related by material, collection, parent, modifier, or constraint."""
        try:
            material = arguments.get("material", None)
            collection = arguments.get("collection", None)
            parent = arguments.get("parent", None)
            modifier_type = arguments.get("modifier_type", None)
            constraint_target = arguments.get("constraint_target", None)
            limit = arguments.get("limit", 50)

            if limit < 1:
                limit = 50
            if limit > 200:
                limit = 200

            query_params = {}
            result_sets = []

            if material:
                query_params["material"] = material
                results = self._find_by_material(material, context, limit * 2)
                result_sets.append(set((r["name"], r["type"]) for r in results))

            if collection:
                query_params["collection"] = collection
                results = self._find_by_collection(collection, context, limit * 2)
                result_sets.append(set((r["name"], r["type"]) for r in results))

            if parent:
                query_params["parent"] = parent
                results = self._find_children(parent, context, limit * 2)
                result_sets.append(set((r["name"], r["type"]) for r in results))

            if modifier_type:
                query_params["modifier_type"] = modifier_type
                results = self._find_by_modifier(modifier_type, context, limit * 2)
                result_sets.append(set((r["name"], r["type"]) for r in results))

            if constraint_target:
                query_params["constraint_target"] = constraint_target
                results = self._find_by_constraint_target(
                    constraint_target, context, limit * 2
                )
                result_sets.append(set((r["name"], r["type"]) for r in results))

            if not query_params:
                return False, {
                    "result": "At least one query parameter is required (material, collection, parent, modifier_type, or constraint_target)"
                }

            if len(result_sets) == 1:
                intersection = result_sets[0]
            else:
                intersection = result_sets[0]
                for result_set in result_sets[1:]:
                    intersection = intersection.intersection(result_set)

            all_results = [
                {"name": name, "type": obj_type} for name, obj_type in intersection
            ]

            truncated = len(all_results) > limit
            if truncated:
                all_results = all_results[:limit]

            result = {
                "query": query_params,
                "results": all_results,
                "count": len(all_results),
                "truncated": truncated,
            }

            result = to_json_serializable(result)
            return True, {"result": result}

        except Exception as e:
            logger.error(f"Find related tool error: {str(e)}")
            import traceback

            logger.error(f"Full traceback: {traceback.format_exc()}")
            return False, {"result": f"Find related error: {str(e)}"}

    def _api_introspect_tool(
        self, arguments: Dict[str, Any], context
    ) -> Tuple[bool, Any]:
        """Introspect Blender API to discover valid methods, attributes, and enum values."""
        try:
            query_type = arguments.get("query_type", "")
            target = arguments.get("target", "")

            if not query_type:
                return False, {
                    "result": "query_type is required (object_attrs, operator_params, enum_values, node_inputs)"
                }

            result = {}

            if query_type == "object_attrs":
                if not target:
                    result = {
                        "common_object_attrs": [
                            "location",
                            "rotation_euler",
                            "rotation_quaternion",
                            "scale",
                            "hide_viewport",
                            "hide_render",
                            "select_set",
                            "visible_get",
                            "parent",
                            "children",
                            "modifiers",
                            "constraints",
                            "data",
                            "type",
                            "name",
                            "users_collection",
                            "matrix_world",
                        ],
                        "mesh_data_attrs": [
                            "vertices",
                            "edges",
                            "polygons",
                            "uv_layers",
                            "vertex_colors",
                            "materials",
                        ],
                        "note": "Use hasattr() to check before accessing",
                    }
                else:
                    obj = bpy.data.objects.get(target)
                    if obj:
                        attrs = [
                            a
                            for a in dir(obj)
                            if not a.startswith("_")
                            and not callable(getattr(obj, a, None))
                        ][:50]
                        methods = [
                            a
                            for a in dir(obj)
                            if not a.startswith("_") and callable(getattr(obj, a, None))
                        ][:30]
                        result = {
                            "object": target,
                            "type": obj.type,
                            "attributes": attrs,
                            "methods": methods,
                        }
                    else:
                        return False, {"result": f"Object '{target}' not found"}

            elif query_type == "operator_params":
                if not target:
                    return False, {
                        "result": "target operator name required (e.g., 'mesh.primitive_cube_add')"
                    }

                try:
                    parts = target.split(".")
                    if len(parts) == 2:
                        op_module = getattr(bpy.ops, parts[0], None)
                        if op_module:
                            op = getattr(op_module, parts[1], None)
                            if op:
                                import inspect

                                try:
                                    doc = op.__doc__ or ""
                                    rna_type = op.get_rna_type()
                                    props = {}
                                    for prop in rna_type.properties:
                                        if prop.identifier == "rna_type":
                                            continue
                                        prop_info = {"type": prop.type}
                                        if hasattr(prop, "default"):
                                            prop_info["default"] = str(prop.default)[
                                                :50
                                            ]
                                        if prop.type == "ENUM":
                                            prop_info["enum_items"] = [
                                                item.identifier
                                                for item in prop.enum_items
                                            ][:20]
                                        props[prop.identifier] = prop_info
                                    result = {"operator": target, "properties": props}
                                except Exception as e:
                                    result = {
                                        "operator": target,
                                        "doc": doc[:500] if doc else "No documentation",
                                        "error": str(e),
                                    }
                            else:
                                return False, {
                                    "result": f"Operator '{target}' not found"
                                }
                        else:
                            return False, {
                                "result": f"Operator module '{parts[0]}' not found"
                            }
                    else:
                        return False, {
                            "result": "Invalid operator format. Use 'module.operator' (e.g., 'mesh.primitive_cube_add')"
                        }
                except Exception as e:
                    return False, {"result": f"Error introspecting operator: {str(e)}"}

            elif query_type == "enum_values":
                if not target:
                    result = {
                        "common_enums": {
                            "object_mode": [
                                "OBJECT",
                                "EDIT",
                                "POSE",
                                "SCULPT",
                                "VERTEX_PAINT",
                                "WEIGHT_PAINT",
                                "TEXTURE_PAINT",
                            ],
                            "mesh_select_mode": ["VERT", "EDGE", "FACE"],
                            "transform_orientation": [
                                "GLOBAL",
                                "LOCAL",
                                "NORMAL",
                                "GIMBAL",
                                "VIEW",
                                "CURSOR",
                            ],
                            "shading_type": [
                                "WIREFRAME",
                                "SOLID",
                                "MATERIAL",
                                "RENDERED",
                            ],
                            "object_type": [
                                "MESH",
                                "CURVE",
                                "SURFACE",
                                "META",
                                "FONT",
                                "ARMATURE",
                                "LATTICE",
                                "EMPTY",
                                "GPENCIL",
                                "CAMERA",
                                "LIGHT",
                                "SPEAKER",
                                "LIGHT_PROBE",
                            ],
                            "light_type": ["POINT", "SUN", "SPOT", "AREA"],
                            "blend_method": ["OPAQUE", "CLIP", "HASHED", "BLEND"],
                            "modifier_type": [
                                "SUBSURF",
                                "MIRROR",
                                "ARRAY",
                                "BEVEL",
                                "BOOLEAN",
                                "SOLIDIFY",
                                "ARMATURE",
                                "SHRINKWRAP",
                                "DECIMATE",
                                "REMESH",
                            ],
                        }
                    }
                else:
                    try:
                        parts = target.split(".")
                        if len(parts) == 2:
                            op_module = getattr(bpy.ops, parts[0], None)
                            if op_module:
                                op = getattr(op_module, parts[1], None)
                                if op:
                                    rna_type = op.get_rna_type()
                                    enums = {}
                                    for prop in rna_type.properties:
                                        if prop.type == "ENUM":
                                            enums[prop.identifier] = [
                                                item.identifier
                                                for item in prop.enum_items
                                            ]
                                    result = {"operator": target, "enums": enums}
                                else:
                                    return False, {
                                        "result": f"Operator '{target}' not found"
                                    }
                        else:
                            return False, {
                                "result": "For operator enums, use 'module.operator' format"
                            }
                    except Exception as e:
                        return False, {"result": f"Error getting enum values: {str(e)}"}

            elif query_type == "node_inputs":
                if not target:
                    result = {
                        "common_nodes": {
                            "ShaderNodeBsdfPrincipled": [
                                "Base Color",
                                "Metallic",
                                "Roughness",
                                "IOR",
                                "Alpha",
                                "Normal",
                                "Subsurface Weight",
                                "Specular IOR Level",
                                "Coat Weight",
                                "Sheen Weight",
                                "Emission Color",
                                "Emission Strength",
                            ],
                            "ShaderNodeMixRGB": ["Fac", "Color1", "Color2"],
                            "ShaderNodeTexImage": ["Vector"],
                            "ShaderNodeMapping": [
                                "Vector",
                                "Location",
                                "Rotation",
                                "Scale",
                            ],
                            "ShaderNodeMath": ["Value", "Value_001", "Value_002"],
                            "ShaderNodeValToRGB": ["Fac"],
                        },
                        "note": "NodeSocketShader type sockets (like BSDF output) have NO default_value",
                    }
                else:
                    mat = bpy.data.materials.get(target)
                    if mat and mat.use_nodes and mat.node_tree:
                        nodes_info = {}
                        for node in mat.node_tree.nodes[:20]:
                            inputs_list = []
                            for inp in node.inputs:
                                inp_info = {
                                    "name": inp.name,
                                    "type": inp.type,
                                    "is_linked": inp.is_linked,
                                }
                                if hasattr(inp, "default_value"):
                                    inp_info["has_default_value"] = True
                                inputs_list.append(inp_info)
                            nodes_info[node.name] = {
                                "type": node.type,
                                "inputs": inputs_list,
                            }
                        result = {"material": target, "nodes": nodes_info}
                    else:
                        return False, {
                            "result": f"Material '{target}' not found or has no nodes"
                        }

            else:
                return False, {
                    "result": f"Unknown query_type: {query_type}. Use: object_attrs, operator_params, enum_values, node_inputs"
                }

            result = to_json_serializable(result)
            return True, {"result": result}

        except Exception as e:
            logger.error(f"API introspect tool error: {str(e)}")
            import traceback

            logger.error(f"Full traceback: {traceback.format_exc()}")
            return False, {"result": f"API introspect error: {str(e)}"}

    def cleanup(self):
        """Clean up resources."""
        render_manager.cleanup()


tools_manager = ToolsManager()
