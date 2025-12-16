"""
Operators for managing the Chainlit bridge server.
"""

import bpy
import subprocess
import webbrowser
import os
import sys
from pathlib import Path
from bpy.props import IntProperty, StringProperty
from bpy.types import Operator

from ..api.bridge import bridge_server
from ..utils.logger import logger


class VIBE4D_OT_start_bridge(Operator):
    """Start the Chainlit bridge server."""
    bl_idname = "vibe4d.start_bridge"
    bl_label = "Start Chainlit Bridge"
    bl_description = "Start the bridge server for Chainlit communication"
    bl_options = {'REGISTER'}

    port: IntProperty(
        name="Port",
        description="Port to run the bridge server on",
        default=8765,
        min=1024,
        max=65535
    )

    host: StringProperty(
        name="Host",
        description="Host to bind the bridge server to",
        default="localhost"
    )

    def execute(self, context):
        try:
            if bridge_server.is_running:
                self.report({'WARNING'}, "Bridge server is already running")
                return {'CANCELLED'}

            bridge_server.host = self.host
            bridge_server.port = self.port

            if bridge_server.start():
                self.report({'INFO'}, f"Bridge server started on {self.host}:{self.port}")
                return {'FINISHED'}
            else:
                # The bridge_server.start() method now handles port checking internally
                # and provides detailed error messages, so we just need to report a generic error
                # with instructions to check the console
                error_msg = (
                    f"Failed to start bridge server on {self.host}:{self.port}.\n"
                    f"Common causes:\n"
                    f"  - Port {self.port} is already in use\n"
                    f"  - Permission denied (try a port >= 1024)\n"
                    f"  - Firewall blocking the port\n\n"
                    f"Check the Blender console (Window > Toggle System Console) for detailed error messages."
                )
                self.report({'ERROR'}, error_msg)
                logger.error(error_msg)
                return {'CANCELLED'}

        except Exception as e:
            logger.error(f"Error starting bridge: {e}")
            self.report({'ERROR'}, f"Error: {str(e)}")
            return {'CANCELLED'}


class VIBE4D_OT_stop_bridge(Operator):
    """Stop the Chainlit bridge server."""
    bl_idname = "vibe4d.stop_bridge"
    bl_label = "Stop Chainlit Bridge"
    bl_description = "Stop the bridge server"
    bl_options = {'REGISTER'}

    def execute(self, context):
        try:
            if not bridge_server.is_running:
                self.report({'WARNING'}, "Bridge server is not running")
                return {'CANCELLED'}

            bridge_server.stop()
            self.report({'INFO'}, "Bridge server stopped")
            return {'FINISHED'}

        except Exception as e:
            logger.error(f"Error stopping bridge: {e}")
            self.report({'ERROR'}, f"Error: {str(e)}")
            return {'CANCELLED'}


class VIBE4D_OT_launch_chainlit(Operator):
    """Launch Chainlit UI and open browser."""
    bl_idname = "vibe4d.launch_chainlit"
    bl_label = "Open Vibe4D AI Assistant"
    bl_description = "Start bridge server, launch Chainlit UI, and open browser"
    bl_options = {'REGISTER'}

    def execute(self, context):
        try:
            if not bridge_server.is_running:
                bridge_server.host = "localhost"
                bridge_server.port = 8765
                if not bridge_server.start():
                    self.report({'ERROR'}, "Failed to start bridge server")
                    return {'CANCELLED'}
                self.report({'INFO'}, "Bridge server started")

            # Try multiple possible locations for chainlit_app
            possible_paths = []
            
            # Resolve __file__ first to follow symlinks (for development installs)
            # __file__ = operators/bridge.py
            # parent = operators/
            # parent.parent = vibe4d/ (addon root) or repo root if symlinked
            file_path = Path(__file__).resolve()
            
            # Repository root (when symlinked, this is the actual repo)
            repo_root = file_path.parent.parent
            possible_paths.append(repo_root / "chainlit_app")
            
            # Also try parent of repo_root (in case addon is in a subdirectory)
            if repo_root.parent.exists():
                possible_paths.append(repo_root.parent / "chainlit_app")
            
            # Try relative to unresolved addon path (for non-symlinked installs)
            addon_path = Path(__file__).parent.parent.parent
            if not addon_path.is_symlink():
                possible_paths.append(addon_path / "chainlit_app")
            
            # In user's home directory
            home_chainlit = Path.home() / "chainlit_app"
            possible_paths.append(home_chainlit)
            
            # Check if CHAINLIT_APP_PATH environment variable is set
            env_path = os.getenv("CHAINLIT_APP_PATH")
            if env_path:
                possible_paths.append(Path(env_path).expanduser().resolve())
            
            # Remove duplicates while preserving order
            seen = set()
            unique_paths = []
            for path in possible_paths:
                path_str = str(path)
                if path_str not in seen:
                    seen.add(path_str)
                    unique_paths.append(path)
            
            chainlit_app_path = None
            for path in unique_paths:
                if path.exists() and (path / "app.py").exists():
                    chainlit_app_path = path
                    break
            
            if not chainlit_app_path:
                error_msg = (
                    "Chainlit app not found. Tried:\n"
                    + "\n".join([f"  - {p}" for p in unique_paths])
                    + "\n\n"
                    + "Please either:\n"
                    + "1. Use development install: python dev_clean_install.py --reinstall\n"
                    + "2. Set CHAINLIT_APP_PATH environment variable\n"
                    + "3. Place chainlit_app in one of the locations above"
                )
                self.report({'ERROR'}, error_msg)
                logger.error(error_msg)
                return {'CANCELLED'}

            app_py = chainlit_app_path / "app.py"
            if not app_py.exists():
                self.report({'ERROR'}, f"app.py not found at {app_py}")
                return {'CANCELLED'}

            # Check if chainlit is available
            # First try to find chainlit command in PATH (for pipx/system installs)
            import shutil
            chainlit_cmd = shutil.which("chainlit")
            
            # If not in PATH, try importing as module (for pip installs in Blender's Python)
            chainlit_available = False
            use_chainlit_cmd = False
            python_exe = sys.executable
            
            if chainlit_cmd:
                chainlit_available = True
                use_chainlit_cmd = True
            else:
                try:
                    import chainlit
                    chainlit_available = True
                    use_chainlit_cmd = False
                except ImportError:
                    chainlit_available = False

            if not chainlit_available:
                self.report({'ERROR'}, 
                    "Chainlit not found. Please install it:\n"
                    f"Option 1 (pipx - recommended): pipx install chainlit\n"
                    f"Option 2 (pip): {python_exe} -m pip install chainlit")
                return {'CANCELLED'}

            os.chdir(str(chainlit_app_path))
            
            chainlit_port = 8000
            chainlit_url = f"http://localhost:{chainlit_port}"

            def launch_chainlit():
                process = None
                try:
                    # If chainlit command is available, use it directly; otherwise use python -m chainlit
                    if use_chainlit_cmd and chainlit_cmd:
                        cmd = [chainlit_cmd, "run", "app.py", "--port", str(chainlit_port)]
                    else:
                        cmd = [python_exe, "-m", "chainlit", "run", "app.py", "--port", str(chainlit_port)]
                    
                    logger.info(f"Launching Chainlit with command: {' '.join(cmd)}")
                    logger.info(f"Working directory: {chainlit_app_path}")
                    print(f"Launching Chainlit: {' '.join(cmd)}")
                    print(f"Working directory: {chainlit_app_path}")
                    
                    # Launch Chainlit process - capture stderr to see errors
                    process = subprocess.Popen(
                        cmd,
                        cwd=str(chainlit_app_path),
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        text=True,
                        bufsize=1
                    )
                    
                    # Wait a bit and check if process is still running
                    import time
                    import select
                    
                    # Check immediately and after short delay
                    time.sleep(1)
                    if process.poll() is not None:
                        # Process exited immediately, get error output
                        stdout, stderr = process.communicate()
                        error_msg = f"Chainlit process exited immediately (exit code: {process.returncode})"
                        logger.error(error_msg)
                        logger.error(f"STDOUT: {stdout}")
                        logger.error(f"STDERR: {stderr}")
                        print(f"ERROR: {error_msg}")
                        print(f"STDOUT:\n{stdout}")
                        print(f"STDERR:\n{stderr}")
                        return
                    
                    # Process is running, wait a bit more
                    time.sleep(2)
                    
                    # Check again
                    if process.poll() is not None:
                        stdout, stderr = process.communicate()
                        error_msg = f"Chainlit process exited (exit code: {process.returncode})"
                        logger.error(error_msg)
                        logger.error(f"STDOUT: {stdout}")
                        logger.error(f"STDERR: {stderr}")
                        print(f"ERROR: {error_msg}")
                        print(f"STDOUT:\n{stdout}")
                        print(f"STDERR:\n{stderr}")
                        return
                    
                    logger.info(f"Chainlit process started (PID: {process.pid})")
                    print(f"Chainlit started successfully (PID: {process.pid})")
                    
                    # Wait a bit more for server to be ready
                    time.sleep(2)
                    
                    # Try to open browser
                    try:
                        webbrowser.open(chainlit_url)
                        logger.info(f"Opened browser to {chainlit_url}")
                        print(f"Opened browser to {chainlit_url}")
                        print(f"If the page doesn't load, wait a few seconds and try refreshing.")
                    except Exception as e:
                        logger.warning(f"Could not open browser automatically: {e}")
                        print(f"Please open browser manually to: {chainlit_url}")
                        
                except Exception as e:
                    error_msg = f"Error launching Chainlit: {e}"
                    logger.error(error_msg)
                    import traceback
                    logger.error(traceback.format_exc())
                    print(f"ERROR: {error_msg}")
                    traceback.print_exc()
                    if process:
                        try:
                            process.terminate()
                        except:
                            pass

            import threading
            thread = threading.Thread(target=launch_chainlit, daemon=True)
            thread.start()

            self.report({'INFO'}, f"Launching Chainlit UI at {chainlit_url}")
            return {'FINISHED'}

        except Exception as e:
            logger.error(f"Error launching Chainlit: {e}")
            self.report({'ERROR'}, f"Error: {str(e)}")
            return {'CANCELLED'}


classes = [
    VIBE4D_OT_start_bridge,
    VIBE4D_OT_stop_bridge,
    VIBE4D_OT_launch_chainlit,
]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        try:
            bpy.utils.unregister_class(cls)
        except RuntimeError:
            pass

