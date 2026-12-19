"""
Code execution engine for Kiln addon.

Handles safe code execution with rollback capabilities and error reporting.
"""

import bpy
import traceback
import sys
import io
import time
from typing import Dict, Any, Optional, Tuple, List
from contextlib import contextmanager

from ..utils.logger import logger
from ..utils.error_learning import error_learning
from ..utils.error_recovery import error_recovery, ErrorSeverity, ErrorCategory
from ..engine.snapshot_optimizer import snapshot_optimizer
from .script_guard import script_guard


class ExecutionState:
    """Tracks execution state for rollback functionality."""

    def __init__(self):
        self.scene_snapshot = None
        self.objects_snapshot = None
        self.materials_snapshot = None
        self.meshes_snapshot = None
        self.is_executing = False
        self.execution_id = None
        self.execution_content = ""
        self.error_info = None
        self.existing_data = None

    def clear(self):
        """Clear execution state."""
        self.scene_snapshot = None
        self.objects_snapshot = None
        self.materials_snapshot = None
        self.meshes_snapshot = None
        self.is_executing = False
        self.execution_id = None
        self.execution_content = ""
        self.error_info = None
        self.existing_data = None


class PrintCapture:
    """Captures print statements and stores them for UI display."""

    def __init__(self, context):
        self.context = context
        self.outputs = []
        self.original_stdout = sys.stdout

    def write(self, text):
        """Capture written text."""
        if text.strip():
            self.outputs.append(text.strip())

            try:
                current_output = getattr(self.context.scene, "kiln_console_output", "")
                if current_output:
                    new_output = current_output + "\n" + text.strip()
                else:
                    new_output = text.strip()
                self.context.scene.kiln_console_output = new_output
            except Exception as e:
                logger.error(f"Failed to update console output: {str(e)}")

    def flush(self):
        """Required for stdout compatibility."""
        pass

    def get_output(self):
        """Get captured output as string."""
        return "\n".join(self.outputs)


class CodeExecutor:
    """Handles safe code execution with rollback capabilities."""

    def __init__(self):
        self.execution_state = ExecutionState()
        self.restricted_globals = self._create_restricted_globals()

    def _create_restricted_globals(self) -> Dict[str, Any]:
        """Create restricted globals for safe execution."""

        import builtins

        safe_builtins = {}

        excluded_builtins = {"eval", "exec", "compile", "open", "input", "__import__"}

        for name in dir(builtins):
            if not name.startswith("_") or name in ["__name__", "__doc__"]:
                if name not in excluded_builtins:
                    safe_builtins[name] = getattr(builtins, name)

        return {
            "__builtins__": safe_builtins,
            "bpy": bpy,
            "bmesh": None,
            "mathutils": None,
        }

    def prepare_execution(self, code: str) -> Tuple[bool, Optional[str]]:
        """
        Prepare code for execution with safety checks.

        Args:
            code: Raw code content (may include markdown)

        Returns:
            Tuple of (success, error_message)
        """
        try:

            python_code = script_guard.extract_python_code(code)

            if not python_code.strip():
                return False, "No Python code found to execute"

            is_safe, error_msg = script_guard.validate_code(python_code)
            if not is_safe:
                return False, f"Security check failed: {error_msg}"

            self._create_snapshot()

            self.execution_state.execution_content = python_code
            self.execution_state.is_executing = True
            self.execution_state.execution_id = self._generate_execution_id()

            logger.info(
                f"Code prepared for execution (ID: {self.execution_state.execution_id})"
            )
            return True, None

        except Exception as e:
            error_msg = f"Failed to prepare code execution: {str(e)}"
            logger.error(error_msg)
            return False, error_msg

    def execute_code(self, context) -> Tuple[bool, Optional[str]]:
        """
        Execute prepared code in safe environment.

        Args:
            context: Blender context

        Returns:
            Tuple of (success, error_message)
        """
        if not self.execution_state.is_executing:
            return False, "No code prepared for execution"

        try:
            logger.info(f"Executing code (ID: {self.execution_state.execution_id})")

            context.scene.kiln_console_output = ""

            safe_globals = self._prepare_safe_globals()
            # A single fresh module namespace lets helpers see sibling imports and variables.

            print_capture = PrintCapture(context)
            original_stdout = sys.stdout

            try:

                sys.stdout = print_capture

                viewport_area = None
                viewport_region = None
                viewport_space = None
                for area in context.screen.areas if context.screen else ():
                    if area.type == "VIEW_3D":
                        for region in area.regions:
                            if region.type == "WINDOW":
                                viewport_area = area
                                viewport_region = region
                                for space in area.spaces:
                                    if space.type == "VIEW_3D":
                                        viewport_space = space
                                        break
                                break
                        if viewport_area:
                            break

                if viewport_area and viewport_region:
                    override_kwargs = {
                        "scene": context.scene,
                        "area": viewport_area,
                        "region": viewport_region,
                        "window": context.window,
                        "view_layer": context.view_layer,
                    }
                    if viewport_space:
                        override_kwargs["space_data"] = viewport_space

                    with bpy.context.temp_override(**override_kwargs):
                        exec(
                            self.execution_state.execution_content,
                            safe_globals,
                        )
                else:
                    logger.warning(
                        "No 3D viewport found, executing without context override"
                    )
                    exec(
                        self.execution_state.execution_content,
                        safe_globals,
                    )

            finally:

                sys.stdout = original_stdout

            context.view_layer.update()
            if context.screen:
                for area in context.screen.areas:
                    area.tag_redraw()

            logger.info("Code executed successfully")
            return True, None

        except Exception as e:

            error_traceback = traceback.format_exc()
            frames = [f for f in traceback.extract_tb(e.__traceback__) if f.filename == "<string>"]
            error_msg = f"{type(e).__name__}: {e}"
            if frames:
                line = frames[-1].lineno
                lines = self.execution_state.execution_content.splitlines()
                if 0 < line <= len(lines):
                    error_msg = f"Line {line} · {error_msg}\n{lines[line-1].strip()}"

            self.execution_state.error_info = {
                "error": error_msg,
                "traceback": error_traceback,
                "execution_id": self.execution_state.execution_id,
            }

            logger.error(f"Code execution failed: {error_msg}")
            logger.debug(f"Full traceback: {error_traceback}")

            return self._handle_execution_error(context, error_msg, error_traceback)

    def _create_snapshot(self):
        """Create snapshot of current Blender state with optimization."""
        try:
            logger.debug("Creating execution snapshot with optimization")

            # Check if we should use lightweight mode for large scenes
            use_lightweight = snapshot_optimizer.should_use_lightweight_mode(
                bpy.context
            )
            if use_lightweight:
                logger.info("Using lightweight snapshot mode for large scene")

            # Record metrics
            start_time = time.time()
            object_count = len(bpy.data.objects)
            material_count = len(bpy.data.materials)

            self.execution_state.scene_snapshot = {
                "active_object": (
                    bpy.context.active_object.name
                    if bpy.context.active_object
                    else None
                ),
                "selected_objects": [obj.name for obj in bpy.context.selected_objects],
                "cursor_location": bpy.context.scene.cursor.location.copy(),
                "frame_current": bpy.context.scene.frame_current,
            }

            # Names can change during a failed script. Track datablocks by session ID.
            self.execution_state.existing_data = {
                kind: {item.session_uid for item in getattr(bpy.data, kind)}
                for kind in ("objects", "meshes", "curves", "lights", "cameras",
                             "materials", "textures", "images")
            }
            self.execution_state.objects_snapshot = {
                obj.session_uid: {
                    "name": obj.name,
                    "location": obj.location.copy(),
                    "rotation_euler": obj.rotation_euler.copy(),
                    "scale": obj.scale.copy(),
                    "hide_viewport": obj.hide_viewport,
                    "hide_render": obj.hide_render,
                }
                for obj in bpy.data.objects if obj.is_editable
            }

            # Update optimizer metrics
            creation_time = time.time() - start_time
            snapshot_optimizer.metrics.creation_time = creation_time
            snapshot_optimizer.metrics.objects_count = object_count
            snapshot_optimizer.metrics.materials_count = material_count

            # Validate snapshot integrity
            snapshot_data = {
                "scene_snapshot": self.execution_state.scene_snapshot,
                "objects_snapshot": self.execution_state.objects_snapshot,
                "existing_data": self.execution_state.existing_data,
            }
            if not snapshot_optimizer.validate_snapshot_integrity(snapshot_data):
                logger.warning(
                    "Snapshot integrity validation failed, but proceeding anyway"
                )

            logger.info(
                f"Snapshot created successfully in {creation_time:.3f}s ({object_count} objects, {material_count} materials)"
            )

            # Provide optimization recommendations if scene is large
            if use_lightweight:
                recommendations = snapshot_optimizer.get_optimization_recommendations()
                for rec in recommendations:
                    logger.info(f"Snapshot optimization: {rec}")

        except Exception as e:
            logger.error(f"Failed to create snapshot: {str(e)}")
            # Report to error recovery system
            error_recovery.handle_error(
                e,
                context={
                    "component": "code_executor",
                    "operation": "create_snapshot",
                    "object_count": len(bpy.data.objects) if bpy and bpy.data else 0,
                },
                severity=ErrorSeverity.HIGH,
                category=ErrorCategory.TOOL_EXECUTION,
            )
            raise

    def _rollback_changes(self, context) -> bool:
        """Rollback changes to snapshot state."""
        try:
            start_time = time.time()
            logger.debug("Rolling back changes")

            if (
                not self.execution_state.scene_snapshot
                or not self.execution_state.existing_data
            ):
                logger.warning("No snapshot available for rollback")
                return False

            existing_data = self.execution_state.existing_data

            complete = True
            for kind, existing in existing_data.items():
                collection = getattr(bpy.data, kind)
                for item in list(collection):
                    if item.session_uid in existing or (kind != "objects" and item.users):
                        continue
                    try:
                        collection.remove(item, do_unlink=True)
                    except Exception as exc:
                        complete = False
                        logger.warning(f"Could not remove new {kind} datablock: {exc}")

            remaining = {obj.session_uid: obj for obj in bpy.data.objects}
            if existing_data["objects"] - remaining.keys():
                complete = False
            for uid, obj_state in self.execution_state.objects_snapshot.items():
                obj = remaining.get(uid)
                if obj is not None:
                    if obj.name != obj_state["name"]:
                        obj.name = obj_state["name"]
                    obj.location = obj_state["location"]
                    obj.rotation_euler = obj_state["rotation_euler"]
                    obj.scale = obj_state["scale"]
                    obj.hide_viewport = obj_state["hide_viewport"]
                    obj.hide_render = obj_state["hide_render"]

            scene_state = self.execution_state.scene_snapshot

            context.scene.cursor.location = scene_state["cursor_location"]

            context.scene.frame_current = scene_state["frame_current"]

            for obj in bpy.data.objects:
                try:
                    obj.select_set(False)
                except Exception:
                    pass
            for obj_name in scene_state["selected_objects"]:
                if obj_name in bpy.data.objects:
                    try:
                        bpy.data.objects[obj_name].select_set(True)
                    except Exception:
                        pass

            if (
                scene_state["active_object"]
                and scene_state["active_object"] in bpy.data.objects
            ):
                try:
                    context.view_layer.objects.active = bpy.data.objects[
                        scene_state["active_object"]
                    ]
                except Exception:
                    pass

            context.view_layer.update()

            try:
                for area in context.screen.areas if context.screen else ():
                    area.tag_redraw()
            except Exception:
                pass

            # Update rollback metrics
            rollback_time = time.time() - start_time
            snapshot_optimizer.metrics.rollback_time = rollback_time

            logger.info(f"Rollback finished in {rollback_time:.3f}s")
            return complete

        except Exception as e:
            logger.error(f"Rollback failed: {str(e)}")
            # Report to error recovery system
            error_recovery.handle_error(
                e,
                context={
                    "component": "code_executor",
                    "operation": "rollback",
                    "execution_id": self.execution_state.execution_id,
                },
                severity=ErrorSeverity.HIGH,
                category=ErrorCategory.TOOL_EXECUTION,
            )
            return False

    def _prepare_safe_globals(self) -> Dict[str, Any]:
        """Prepare safe globals for code execution."""
        safe_globals = self.restricted_globals.copy()

        def safe_import(name, globals=None, locals=None, fromlist=(), level=0):
            """Custom import function that blocks dangerous imports."""
            try:

                base_module = name.split(".")[0]
                if base_module in script_guard.dangerous_imports:
                    logger.warning(f"Blocked dangerous import attempt: {name}")
                    raise ImportError(
                        f"Import of '{name}' is not allowed for security reasons"
                    )

                logger.debug(f"Allowing safe import: {name}")

                return __import__(name, globals, locals, fromlist, level)

            except ImportError as e:

                raise
            except Exception as e:

                logger.error(f"Unexpected error during import of '{name}': {str(e)}")
                raise ImportError(f"Failed to import '{name}': {str(e)}")

        if isinstance(safe_globals["__builtins__"], dict):
            safe_globals["__builtins__"] = safe_globals["__builtins__"].copy()
            safe_globals["__builtins__"]["__import__"] = safe_import
        else:

            import builtins

            safe_builtins_dict = {}
            for attr in dir(builtins):
                if not attr.startswith("_") or attr in ["__name__", "__doc__"]:
                    if attr == "__import__":
                        safe_builtins_dict[attr] = safe_import
                    elif attr not in {"eval", "exec", "compile", "open", "input"}:
                        safe_builtins_dict[attr] = getattr(builtins, attr)
            safe_globals["__builtins__"] = safe_builtins_dict

        try:
            import bmesh

            safe_globals["bmesh"] = bmesh
        except ImportError:
            pass

        try:
            import mathutils

            safe_globals["mathutils"] = mathutils
        except ImportError:
            pass

        safe_modules = [
            "math",
            "random",
            "time",
            "datetime",
            "json",
            "re",
            "collections",
            "itertools",
            "functools",
            "operator",
            "copy",
            "string",
            "textwrap",
            "struct",
            "array",
            "heapq",
            "bisect",
            "weakref",
            "types",
        ]

        for module_name in safe_modules:
            if module_name not in script_guard.dangerous_imports:
                try:
                    module = __import__(module_name)
                    safe_globals[module_name] = module
                except ImportError:
                    pass

        return safe_globals

    def _generate_execution_id(self) -> str:
        """Generate unique execution ID."""
        import time

        return f"exec_{int(time.time() * 1000)}"

    def _handle_execution_error(
        self, context, error_msg: str, traceback_str: str
    ) -> Tuple[bool, Optional[str]]:
        """
        Handle execution error by rolling back changes and reporting the error.

        Args:
            context: Blender context
            error_msg: Error message
            traceback_str: Full traceback string

        Returns:
            Tuple of (success, error_message)
        """
        try:

            snippet = self.execution_state.execution_content[:200]
            rollback_success = self._rollback_changes(context)
            self.execution_state.clear()
            context.scene.kiln_console_output = ""
            try:
                error_learning.record_error(error_msg, snippet)
            except Exception as exc:
                logger.warning(f"Could not record execution failure: {exc}")
            if rollback_success:
                note = ("Rollback ran for new objects and transforms. Existing geometry, "
                        "materials and settings may still have changed.")
            else:
                note = "Rollback incomplete. Check the scene before retrying."
            return False, f"{error_msg}\n{note}"
        except Exception as exc:
            return False, f"{error_msg}\nRollback error: {exc}"

    def accept_execution(self, context) -> bool:
        """
        Accept the execution results and clear state.

        Args:
            context: Blender context

        Returns:
            True if accepted successfully
        """
        try:
            if not self.execution_state.is_executing:
                logger.warning("No execution to accept")
                return False

            logger.info(
                f"Accepting execution (ID: {self.execution_state.execution_id})"
            )

            self.execution_state.clear()

            context.scene.kiln_final_code = ""
            context.scene.kiln_last_error = ""
            context.scene.kiln_console_output = ""
            context.scene.kiln_prompt = ""

            for area in bpy.context.screen.areas:
                if area.type == "VIEW_3D":
                    area.tag_redraw()

            logger.info("Execution accepted successfully")
            return True

        except Exception as e:
            logger.error(f"Failed to accept execution: {str(e)}")
            return False

    def reject_execution(self, context) -> bool:
        """
        Reject the execution and rollback changes.

        Args:
            context: Blender context

        Returns:
            True if rollback successful
        """
        try:
            if not self.execution_state.is_executing:
                logger.warning("No execution to reject")
                return False

            logger.info(
                f"Rejecting execution (ID: {self.execution_state.execution_id})"
            )

            rollback_success = self._rollback_changes(context)

            if not rollback_success:
                logger.error("Rollback failed during rejection")
                return False

            self.execution_state.clear()

            context.scene.kiln_final_code = ""
            context.scene.kiln_last_error = ""
            context.scene.kiln_console_output = ""
            context.scene.kiln_execution_pending = False
            context.scene.kiln_prompt = ""

            for area in bpy.context.screen.areas:
                if area.type == "VIEW_3D":
                    area.tag_redraw()

            logger.info("Execution rejected and changes rolled back successfully")
            return True

        except Exception as e:
            logger.error(f"Failed to reject execution: {str(e)}")
            return False


code_executor = CodeExecutor()
