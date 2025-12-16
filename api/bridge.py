"""
Blender-side IPC bridge for Chainlit communication.

This module provides a server that listens for commands from the Chainlit application
and executes them in Blender, returning results.
"""

import json
import threading
import socketserver
import http.server
import queue
from typing import Dict, Any, Optional, Callable
from urllib.parse import urlparse, parse_qs

import bpy

from ..utils.logger import logger
from ..utils.json_utils import BlenderJSONEncoder
from ..engine.tools import tools_manager


class BridgeRequestHandler(http.server.BaseHTTPRequestHandler):
    """HTTP request handler for the bridge server."""

    def do_OPTIONS(self):
        """Handle CORS preflight requests."""
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'POST, GET, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()

    def do_POST(self):
        """Handle POST requests with JSON commands."""
        try:
            content_length = int(self.headers.get('Content-Length', 0))
            if content_length == 0:
                self._send_error(400, "No content provided")
                return

            body = self.rfile.read(content_length)
            try:
                request_data = json.loads(body.decode('utf-8'))
            except json.JSONDecodeError as e:
                self._send_error(400, f"Invalid JSON: {str(e)}")
                return

            command = request_data.get('command')
            if not command:
                self._send_error(400, "Missing 'command' field")
                return

            logger.info(f"Bridge received command: {command}")

            response = self._handle_command(command, request_data.get('args', {}))

            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            self.wfile.write(json.dumps(response, cls=BlenderJSONEncoder).encode('utf-8'))

        except Exception as e:
            logger.error(f"Error handling bridge request: {e}")
            self._send_error(500, f"Internal error: {str(e)}")

    def do_GET(self):
        """Handle GET requests (health check, ping)."""
        parsed_path = urlparse(self.path)
        if parsed_path.path == '/ping' or parsed_path.path == '/health':
            response = {
                'status': 'ok',
                'blender_version': '.'.join(map(str, bpy.app.version)),
                'bridge_version': '1.0.0'
            }
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            self.wfile.write(json.dumps(response).encode('utf-8'))
        else:
            self._send_error(404, "Not found")

    def _handle_command(self, command: str, args: Dict[str, Any]) -> Dict[str, Any]:
        """Handle a command from Chainlit."""
        try:
            if command == 'ping':
                return {'status': 'success', 'result': 'pong', 'blender_version': '.'.join(map(str, bpy.app.version))}

            elif command == 'hello':
                return {
                    'status': 'success',
                    'result': f'Hello from Blender {bpy.app.version_string}!'
                }

            elif command == 'exec':
                code = args.get('code', '')
                if not code:
                    return {'status': 'error', 'result': 'No code provided'}

                result_queue = queue.Queue()

                def execute_on_main_thread():
                    try:
                        from ..engine.executor import CodeExecutor
                        executor = CodeExecutor()
                        prepare_success, prepare_error = executor.prepare_execution(code)
                        if not prepare_success:
                            result_queue.put({'status': 'error', 'result': prepare_error or 'Code preparation failed'})
                            return None

                        success, error = executor.execute_code(bpy.context)
                        if success:
                            console_output = getattr(bpy.context.scene, 'vibe4d_console_output', '')
                            if console_output:
                                result_queue.put({'status': 'success', 'result': console_output})
                            else:
                                result_queue.put({'status': 'success', 'result': 'Code executed successfully'})
                        else:
                            result_queue.put({'status': 'error', 'result': error or 'Code execution failed'})
                    except Exception as e:
                        logger.error(f"Error executing code: {e}")
                        result_queue.put({'status': 'error', 'result': str(e)})
                    return None

                bpy.app.timers.register(execute_on_main_thread, first_interval=0.0)

                try:
                    result = result_queue.get(timeout=30.0)
                    return result
                except queue.Empty:
                    return {'status': 'error', 'result': 'Execution timeout'}

            elif command == 'tool_call':
                tool_name = args.get('tool_name')
                tool_args = args.get('arguments', {})
                
                if not tool_name:
                    return {'status': 'error', 'result': 'No tool_name provided'}

                result_queue = queue.Queue()

                def execute_tool_on_main_thread():
                    try:
                        success, result_data = tools_manager.handle_tool_call(
                            tool_name, tool_args, bpy.context
                        )
                        result_queue.put({
                            'status': 'success' if success else 'error',
                            'result': result_data
                        })
                    except Exception as e:
                        logger.error(f"Error executing tool '{tool_name}': {e}")
                        result_queue.put({'status': 'error', 'result': str(e)})
                    return None

                bpy.app.timers.register(execute_tool_on_main_thread, first_interval=0.0)

                try:
                    result = result_queue.get(timeout=30.0)
                    return result
                except queue.Empty:
                    return {'status': 'error', 'result': 'Tool execution timeout'}

            elif command == 'get_context':
                result_queue = queue.Queue()

                def get_context_on_main_thread():
                    try:
                        success, result_data = tools_manager.handle_tool_call(
                            'scene_context', {}, bpy.context
                        )
                        result_queue.put({
                            'status': 'success' if success else 'error',
                            'result': result_data
                        })
                    except Exception as e:
                        logger.error(f"Error getting context: {e}")
                        result_queue.put({'status': 'error', 'result': str(e)})
                    return None

                bpy.app.timers.register(get_context_on_main_thread, first_interval=0.0)

                try:
                    result = result_queue.get(timeout=10.0)
                    return result
                except queue.Empty:
                    return {'status': 'error', 'result': 'Context gathering timeout'}

            elif command == 'get_settings':
                result_queue = queue.Queue()

                def get_settings_on_main_thread():
                    try:
                        from ..utils.storage import secure_storage
                        context = bpy.context
                        
                        model = getattr(context.scene, 'vibe4d_model', 'gpt-4o-mini')
                        custom_instruction = getattr(context.scene, 'vibe4d_custom_instruction', '')
                        api_key = secure_storage.load_openrouter_api_key() or ''
                        
                        result_queue.put({
                            'status': 'success',
                            'result': {
                                'model': model,
                                'custom_instruction': custom_instruction,
                                'openrouter_api_key': api_key
                            }
                        })
                    except Exception as e:
                        logger.error(f"Error getting settings: {e}")
                        result_queue.put({'status': 'error', 'result': str(e)})
                    return None

                bpy.app.timers.register(get_settings_on_main_thread, first_interval=0.0)

                try:
                    result = result_queue.get(timeout=5.0)
                    return result
                except queue.Empty:
                    return {'status': 'error', 'result': 'Settings gathering timeout'}

            elif command == 'save_settings':
                settings = args.get('settings', {})
                if not settings:
                    return {'status': 'error', 'result': 'No settings provided'}

                result_queue = queue.Queue()

                def save_settings_on_main_thread():
                    try:
                        from ..utils.storage import secure_storage
                        from ..utils.settings_manager import settings_manager
                        context = bpy.context
                        
                        model = settings.get('model')
                        custom_instruction = settings.get('custom_instruction', '')
                        api_key = settings.get('openrouter_api_key', '')
                        
                        if model:
                            context.scene.vibe4d_model = model
                            settings_manager.save_settings(context)
                        
                        if custom_instruction is not None:
                            context.scene.vibe4d_custom_instruction = custom_instruction
                            from ..utils.instructions_manager import instruction_manager
                            instruction_manager.save_instruction(context)
                        
                        if api_key is not None:
                            if api_key.strip():
                                secure_storage.save_openrouter_api_key(api_key.strip())
                            else:
                                secure_storage.clear_openrouter_api_key()
                        
                        result_queue.put({'status': 'success', 'result': 'Settings saved'})
                    except Exception as e:
                        logger.error(f"Error saving settings: {e}")
                        result_queue.put({'status': 'error', 'result': str(e)})
                    return None

                bpy.app.timers.register(save_settings_on_main_thread, first_interval=0.0)

                try:
                    result = result_queue.get(timeout=5.0)
                    return result
                except queue.Empty:
                    return {'status': 'error', 'result': 'Settings save timeout'}

            elif command == 'save_custom_instruction':
                instruction = args.get('instruction', '')
                if instruction is None:
                    instruction = ''

                result_queue = queue.Queue()

                def save_instruction_on_main_thread():
                    try:
                        from ..utils.instructions_manager import instruction_manager
                        context = bpy.context
                        
                        context.scene.vibe4d_custom_instruction = instruction
                        success = instruction_manager.save_instruction(context)
                        
                        if success:
                            result_queue.put({'status': 'success', 'result': 'Custom instruction saved'})
                        else:
                            result_queue.put({'status': 'error', 'result': 'Failed to save custom instruction'})
                    except Exception as e:
                        logger.error(f"Error saving custom instruction: {e}")
                        result_queue.put({'status': 'error', 'result': str(e)})
                    return None

                bpy.app.timers.register(save_instruction_on_main_thread, first_interval=0.0)

                try:
                    result = result_queue.get(timeout=5.0)
                    return result
                except queue.Empty:
                    return {'status': 'error', 'result': 'Instruction save timeout'}

            elif command == 'create_snapshot':
                message_id = args.get('message_id', '')
                description = args.get('description', '')
                
                if not message_id:
                    return {'status': 'error', 'result': 'No message_id provided'}

                result_queue = queue.Queue()

                def create_snapshot_on_main_thread():
                    try:
                        from ..utils.snapshot_manager import snapshot_manager
                        snapshot_id = snapshot_manager.create_snapshot(message_id, description)
                        
                        if snapshot_id:
                            metadata = snapshot_manager.get_snapshot_info(snapshot_id)
                            result_queue.put({
                                'status': 'success',
                                'result': {
                                    'snapshot_id': snapshot_id,
                                    'metadata': metadata
                                }
                            })
                        else:
                            result_queue.put({'status': 'error', 'result': 'Failed to create snapshot'})
                    except Exception as e:
                        logger.error(f"Error creating snapshot: {e}")
                        result_queue.put({'status': 'error', 'result': str(e)})
                    return None

                bpy.app.timers.register(create_snapshot_on_main_thread, first_interval=0.0)

                try:
                    result = result_queue.get(timeout=30.0)
                    return result
                except queue.Empty:
                    return {'status': 'error', 'result': 'Snapshot creation timeout'}

            elif command == 'restore_snapshot':
                snapshot_id = args.get('snapshot_id', '')
                
                if not snapshot_id:
                    return {'status': 'error', 'result': 'No snapshot_id provided'}

                result_queue = queue.Queue()

                def restore_snapshot_on_main_thread():
                    try:
                        from ..utils.snapshot_manager import snapshot_manager
                        success, error_msg = snapshot_manager.restore_snapshot(snapshot_id)
                        
                        if success:
                            result_queue.put({'status': 'success', 'result': 'Snapshot restored'})
                        else:
                            result_queue.put({'status': 'error', 'result': error_msg or 'Failed to restore snapshot'})
                    except Exception as e:
                        logger.error(f"Error restoring snapshot: {e}")
                        result_queue.put({'status': 'error', 'result': str(e)})
                    return None

                bpy.app.timers.register(restore_snapshot_on_main_thread, first_interval=0.0)

                try:
                    result = result_queue.get(timeout=30.0)
                    return result
                except queue.Empty:
                    return {'status': 'error', 'result': 'Snapshot restoration timeout'}

            elif command == 'list_snapshots':
                limit = args.get('limit', 50)
                
                result_queue = queue.Queue()

                def list_snapshots_on_main_thread():
                    try:
                        from ..utils.snapshot_manager import snapshot_manager
                        snapshots = snapshot_manager.list_snapshots(limit=limit)
                        result_queue.put({'status': 'success', 'result': snapshots})
                    except Exception as e:
                        logger.error(f"Error listing snapshots: {e}")
                        result_queue.put({'status': 'error', 'result': str(e)})
                    return None

                bpy.app.timers.register(list_snapshots_on_main_thread, first_interval=0.0)

                try:
                    result = result_queue.get(timeout=10.0)
                    return result
                except queue.Empty:
                    return {'status': 'error', 'result': 'List snapshots timeout'}

            elif command == 'delete_snapshot':
                snapshot_id = args.get('snapshot_id', '')
                
                if not snapshot_id:
                    return {'status': 'error', 'result': 'No snapshot_id provided'}

                result_queue = queue.Queue()

                def delete_snapshot_on_main_thread():
                    try:
                        from ..utils.snapshot_manager import snapshot_manager
                        success = snapshot_manager.delete_snapshot(snapshot_id)
                        
                        if success:
                            result_queue.put({'status': 'success', 'result': 'Snapshot deleted'})
                        else:
                            result_queue.put({'status': 'error', 'result': 'Failed to delete snapshot'})
                    except Exception as e:
                        logger.error(f"Error deleting snapshot: {e}")
                        result_queue.put({'status': 'error', 'result': str(e)})
                    return None

                bpy.app.timers.register(delete_snapshot_on_main_thread, first_interval=0.0)

                try:
                    result = result_queue.get(timeout=10.0)
                    return result
                except queue.Empty:
                    return {'status': 'error', 'result': 'Delete snapshot timeout'}

            elif command == 'get_snapshot_info':
                snapshot_id = args.get('snapshot_id', '')
                
                if not snapshot_id:
                    return {'status': 'error', 'result': 'No snapshot_id provided'}

                result_queue = queue.Queue()

                def get_snapshot_info_on_main_thread():
                    try:
                        from ..utils.snapshot_manager import snapshot_manager
                        metadata = snapshot_manager.get_snapshot_info(snapshot_id)
                        
                        if metadata:
                            result_queue.put({'status': 'success', 'result': metadata})
                        else:
                            result_queue.put({'status': 'error', 'result': 'Snapshot not found'})
                    except Exception as e:
                        logger.error(f"Error getting snapshot info: {e}")
                        result_queue.put({'status': 'error', 'result': str(e)})
                    return None

                bpy.app.timers.register(get_snapshot_info_on_main_thread, first_interval=0.0)

                try:
                    result = result_queue.get(timeout=5.0)
                    return result
                except queue.Empty:
                    return {'status': 'error', 'result': 'Get snapshot info timeout'}

            else:
                return {'status': 'error', 'result': f'Unknown command: {command}'}

        except Exception as e:
            logger.error(f"Error handling command '{command}': {e}")
            return {'status': 'error', 'result': str(e)}

    def _send_error(self, code: int, message: str):
        """Send an error response."""
        response = {'status': 'error', 'result': message}
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(json.dumps(response).encode('utf-8'))

    def log_message(self, format, *args):
        """Override to use our logger instead of stderr."""
        logger.debug(f"Bridge HTTP: {format % args}")


class BridgeServer:
    """Blender-side bridge server for Chainlit communication."""

    def __init__(self, host: str = 'localhost', port: int = 8765):
        self.host = host
        self.port = port
        self.server: Optional[socketserver.TCPServer] = None
        self.server_thread: Optional[threading.Thread] = None
        self.is_running = False

    def start(self) -> bool:
        """Start the bridge server in a background thread."""
        if self.is_running:
            logger.warning("Bridge server is already running")
            return False

        # Check if port is already in use before attempting to start
        import socket
        try:
            test_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            test_socket.settimeout(1)
            result = test_socket.connect_ex((self.host, self.port))
            test_socket.close()
            if result == 0:
                error_msg = f"Port {self.port} is already in use. Another process may be using it."
                logger.error(error_msg)
                return False
        except Exception as e:
            logger.warning(f"Could not check port availability: {e}")

        # Clean up any stale server state
        if self.server is not None:
            try:
                self.server.server_close()
            except:
                pass
            self.server = None

        try:
            self.server = socketserver.TCPServer((self.host, self.port), BridgeRequestHandler)
            self.server.allow_reuse_address = True

            def run_server():
                try:
                    self.is_running = True
                    logger.info(f"Bridge server starting on {self.host}:{self.port}")
                    self.server.serve_forever()
                except OSError as e:
                    if e.errno == 98:  # Address already in use (Linux)
                        logger.error(f"Bridge server: Port {self.port} is already in use (errno 98)")
                    elif e.errno == 48:  # Address already in use (macOS)
                        logger.error(f"Bridge server: Port {self.port} is already in use (errno 48)")
                    elif e.errno == 13:  # Permission denied
                        logger.error(f"Bridge server: Permission denied binding to {self.host}:{self.port}")
                    else:
                        logger.error(f"Bridge server OSError: {e} (errno {e.errno})")
                    self.is_running = False
                except Exception as e:
                    logger.error(f"Bridge server error: {e}")
                    import traceback
                    logger.error(traceback.format_exc())
                    self.is_running = False

            self.server_thread = threading.Thread(target=run_server, daemon=True)
            self.server_thread.start()
            
            # Give it time to start and verify it's actually running
            import time
            max_wait = 2.0
            wait_interval = 0.1
            waited = 0.0
            
            while waited < max_wait:
                if self.is_running:
                    # Verify server is actually listening by trying to connect
                    try:
                        verify_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                        verify_socket.settimeout(0.5)
                        verify_result = verify_socket.connect_ex((self.host, self.port))
                        verify_socket.close()
                        if verify_result == 0:
                            logger.info(f"Bridge server started successfully on {self.host}:{self.port}")
                            return True
                    except Exception as e:
                        logger.debug(f"Verification check failed: {e}")
                
                time.sleep(wait_interval)
                waited += wait_interval
            
            # If we get here, server didn't start properly
            if not self.is_running:
                error_msg = f"Bridge server thread started but failed to bind to {self.host}:{self.port} within {max_wait}s"
                logger.error(error_msg)
                # Clean up
                try:
                    if self.server:
                        self.server.shutdown()
                        self.server.server_close()
                except:
                    pass
                self.server = None
                return False
            else:
                # is_running is True but we couldn't connect - might be a firewall issue
                logger.warning(f"Bridge server reports running but could not verify connection to {self.host}:{self.port}")
                logger.info(f"Bridge server may be running on {self.host}:{self.port} (connection verification failed)")
                return True

        except OSError as e:
            if e.errno == 98:  # Address already in use (Linux)
                error_msg = f"Port {self.port} is already in use. Another process may be using it."
            elif e.errno == 48:  # Address already in use (macOS)
                error_msg = f"Port {self.port} is already in use. Another process may be using it."
            elif e.errno == 13:  # Permission denied
                error_msg = f"Permission denied binding to {self.host}:{self.port}. Try using a port >= 1024 or run with appropriate permissions."
            else:
                error_msg = f"Failed to start bridge server: {e} (errno {e.errno})"
            logger.error(error_msg)
            return False
        except Exception as e:
            error_msg = f"Failed to start bridge server: {e}"
            logger.error(error_msg)
            import traceback
            logger.error(traceback.format_exc())
            return False

    def stop(self):
        """Stop the bridge server."""
        if not self.is_running or not self.server:
            return

        try:
            logger.info("Stopping bridge server...")
            self.server.shutdown()
            self.server.server_close()
            self.is_running = False
            logger.info("Bridge server stopped")
        except Exception as e:
            logger.error(f"Error stopping bridge server: {e}")

    def get_url(self) -> str:
        """Get the server URL."""
        return f"http://{self.host}:{self.port}"

    def check_port_available(self):
        """Check if the port is available. Returns (is_available, error_message)."""
        import socket
        try:
            test_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            test_socket.settimeout(1)
            result = test_socket.connect_ex((self.host, self.port))
            test_socket.close()
            if result == 0:
                return False, f"Port {self.port} is already in use"
            return True, None
        except Exception as e:
            return False, f"Could not check port: {e}"


bridge_server = BridgeServer()

