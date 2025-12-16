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
                # Run cleanup of old snapshots on startup
                def cleanup_snapshots():
                    try:
                        from ..utils.snapshot_manager import snapshot_manager
                        deleted = snapshot_manager.cleanup_old_snapshots(max_age_hours=48, max_count=100)
                        if deleted > 0:
                            logger.info(f"Cleaned up {deleted} old snapshots on bridge start")
                    except Exception as e:
                        logger.warning(f"Failed to cleanup snapshots on startup: {e}")
                    return None
                
                bpy.app.timers.register(cleanup_snapshots, first_interval=1.0)
                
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
            pipx_python = None
            
            # Detect if we're running in Flatpak (can't execute binaries outside sandbox)
            is_flatpak = os.path.exists("/.flatpak-info") or "flatpak" in sys.executable.lower()
            if is_flatpak:
                logger.info("Running in Flatpak environment")
            
            # Get home directory - try environment variable first (for Flatpak compatibility)
            home_dir_str = os.environ.get("HOME") or os.environ.get("USERPROFILE")
            if home_dir_str:
                home_dir = Path(home_dir_str)
            else:
                home_dir = Path.home()
            
            # If not in PATH, check common pipx locations (for Flatpak/isolated environments)
            if not chainlit_cmd:
                logger.info(f"Checking for chainlit in home directory: {home_dir}")
                
                # pipx venv paths
                pipx_venv_chainlit = home_dir / ".local" / "share" / "pipx" / "venvs" / "chainlit" / "bin" / "chainlit"
                pipx_venv_python = home_dir / ".local" / "share" / "pipx" / "venvs" / "chainlit" / "bin" / "python"
                
                # In Flatpak, we can't execute binaries from the host - need to run externally
                if is_flatpak:
                    # Check if pipx chainlit exists on host by checking the symlink target
                    home_bin = home_dir / ".local" / "bin" / "chainlit"
                    if home_bin.is_symlink() or pipx_venv_python.exists():
                        # Chainlit is installed via pipx, but we can't run it from Flatpak
                        # We need to launch it using the host's shell
                        logger.info("Chainlit detected (pipx install), will launch via host shell")
                        chainlit_cmd = "HOST_CHAINLIT"  # Special marker
                else:
                    # Non-Flatpak: prefer using pipx Python directly
                    if pipx_venv_python.exists():
                        try:
                            if os.access(pipx_venv_python, os.X_OK):
                                pipx_python = str(pipx_venv_python)
                                logger.info(f"Found pipx Python at: {pipx_python}")
                        except (OSError, PermissionError) as e:
                            logger.warning(f"Could not access pipx Python: {e}")
                    
                    # If pipx Python not available, try the chainlit binary
                    if not pipx_python:
                        if pipx_venv_chainlit.exists():
                            try:
                                resolved = pipx_venv_chainlit.resolve()
                                if resolved.exists() and os.access(resolved, os.X_OK):
                                    chainlit_cmd = str(resolved)
                                    logger.info(f"Found chainlit in pipx venv: {chainlit_cmd}")
                            except (OSError, RuntimeError, PermissionError) as e:
                                logger.warning(f"Could not access pipx venv chainlit: {e}")
                        
                        # Fallback to ~/.local/bin/chainlit symlink (resolve it)
                        if not chainlit_cmd:
                            home_bin = home_dir / ".local" / "bin" / "chainlit"
                            if home_bin.exists():
                                try:
                                    resolved = home_bin.resolve()
                                    if resolved.exists() and os.access(resolved, os.X_OK):
                                        chainlit_cmd = str(resolved)
                                        logger.info(f"Found chainlit (resolved from symlink): {chainlit_cmd}")
                                except (OSError, RuntimeError, PermissionError) as e:
                                    logger.warning(f"Could not resolve/access chainlit symlink: {e}")
            
            # If not in PATH, try importing as module (for pip installs in Blender's Python)
            chainlit_available = False
            use_chainlit_cmd = False
            use_flatpak_spawn = False
            python_exe = sys.executable
            
            if chainlit_cmd == "HOST_CHAINLIT":
                # Flatpak: launch via host shell
                chainlit_available = True
                use_flatpak_spawn = True
                logger.info("Will use flatpak-spawn to launch chainlit on host")
            elif chainlit_cmd:
                chainlit_available = True
                use_chainlit_cmd = True
            elif pipx_python:
                # Use pipx Python to run chainlit as module
                chainlit_available = True
                use_chainlit_cmd = False
                python_exe = pipx_python
                logger.info("Will use pipx Python to run chainlit as module")
            else:
                try:
                    import chainlit
                    chainlit_available = True
                    use_chainlit_cmd = False
                    logger.info("Found chainlit as importable module in Blender's Python")
                except ImportError:
                    chainlit_available = False
                    logger.warning("Chainlit not found in PATH or as importable module")
            
            if not chainlit_available:
                checked_paths = [
                    "PATH",
                    str(home_dir / ".local" / "bin" / "chainlit"),
                    str(home_dir / ".local" / "share" / "pipx" / "venvs" / "chainlit" / "bin" / "chainlit"),
                ]
                self.report({'ERROR'}, 
                    f"Chainlit not found. Checked paths:\n" +
                    "\n".join(f"  - {p}" for p in checked_paths) +
                    f"\n\nPlease install it:\n"
                    f"Option 1 (pipx - recommended): pipx install chainlit\n"
                    f"Option 2 (pip): {sys.executable} -m pip install chainlit")
                return {'CANCELLED'}

            os.chdir(str(chainlit_app_path))
            
            chainlit_port = 8000
            chainlit_url = f"http://localhost:{chainlit_port}"

            def launch_chainlit():
                process = None
                try:
                    # Build the command based on the environment
                    if use_flatpak_spawn:
                        # Use flatpak-spawn to run chainlit on the host system
                        # This allows Flatpak apps to execute host binaries
                        cmd = [
                            "flatpak-spawn", "--host",
                            "bash", "-c",
                            f"cd '{chainlit_app_path}' && chainlit run app.py --port {chainlit_port}"
                        ]
                    elif use_chainlit_cmd and chainlit_cmd:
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

