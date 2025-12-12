import json
import threading
import time
from typing import Dict, Any, Callable, Optional, List
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

from ..utils.logger import logger
from .websocket_client import StreamingResponse


class OpenRouterClient:
    """Client for OpenRouter API with SSE streaming support."""
    
    BASE_URL = "https://openrouter.ai/api/v1"
    
    def __init__(self):
        self.api_key = None
        self.timeout = 120
        self._is_connecting = False
        self._is_connected = False
        self._current_request_thread = None
        self._should_cancel = False
        self._pending_tool_results = []  # Store tool results for continuation
        self._original_messages = []  # Store original messages for continuation
        
    def set_api_key(self, api_key: str):
        """Set the OpenRouter API key."""
        self.api_key = api_key
        
    def is_ready_for_new_request(self) -> bool:
        """Check if client is ready for a new request."""
        return not self._is_connecting and not self._is_connected
        
    def send_prompt_request(
        self,
        request_data: Dict[str, Any],
        on_progress: Optional[Callable[[StreamingResponse], None]] = None,
        on_complete: Optional[Callable[[StreamingResponse], None]] = None,
        on_error: Optional[Callable[[str], None]] = None
    ) -> bool:
        """
        Send a prompt request to OpenRouter API with streaming.
        
        Args:
            request_data: Request data in OpenRouter format (model, messages, tools, stream)
            on_progress: Callback for streaming updates
            on_complete: Callback when request completes
            on_error: Callback for errors
            
        Returns:
            True if request started successfully
        """
        if not self.api_key:
            if on_error:
                on_error("OpenRouter API key not set")
            return False
            
        if self._is_connecting or self._is_connected:
            logger.warning("OpenRouter client is busy")
            return False
            
        self._is_connecting = True
        self._should_cancel = False
        
        self.on_progress_callback = on_progress
        self.on_complete_callback = on_complete
        self.on_error_callback = on_error
        
        self.response = StreamingResponse()
        
        # Start request in background thread
        request_thread = threading.Thread(
            target=self._make_request,
            args=(request_data,),
            daemon=True
        )
        request_thread.start()
        self._current_request_thread = request_thread
        
        return True
        
    def _make_request(self, request_data: Dict[str, Any]):
        """Make the HTTP request to OpenRouter API."""
        try:
            self._is_connected = True
            self._is_connecting = False
            
            url = f"{self.BASE_URL}/chat/completions"
            
            # Prepare request
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "HTTP-Referer": "https://github.com/vibe4d/blender-addon",
                "X-Title": "Vibe4D Blender Addon"
            }
            
            # Ensure stream is True
            request_data = request_data.copy()
            request_data["stream"] = True
            
            json_data = json.dumps(request_data).encode('utf-8')
            
            req = Request(url, data=json_data, headers=headers, method='POST')
            
            logger.debug(f"Sending request to OpenRouter: {url}")
            
            with urlopen(req, timeout=self.timeout) as response:
                self._handle_streaming_response(response)
                
        except HTTPError as e:
            error_msg = self._handle_http_error(e)
            self._is_connected = False
            self._is_connecting = False
            if self.on_error_callback:
                self.on_error_callback(error_msg)
        except URLError as e:
            error_msg = f"Network error: {str(e)}"
            logger.error(error_msg)
            self._is_connected = False
            self._is_connecting = False
            if self.on_error_callback:
                self.on_error_callback(error_msg)
        except Exception as e:
            error_msg = f"Unexpected error: {str(e)}"
            logger.error(error_msg)
            self._is_connected = False
            self._is_connecting = False
            if self.on_error_callback:
                self.on_error_callback(error_msg)
        finally:
            self._is_connected = False
            self._is_connecting = False
            
    def _handle_streaming_response(self, response):
        """Handle SSE streaming response from OpenRouter."""
        buffer = ""
        accumulated_content = ""
        tool_calls_accumulator = {}
        current_tool_call_index = None
        
        for line in response:
            if self._should_cancel:
                break
                
            line = line.decode('utf-8')
            buffer += line
            
            # Process complete SSE lines
            while '\n' in buffer:
                line, buffer = buffer.split('\n', 1)
                line = line.strip()
                
                if not line:
                    continue
                    
                # Parse SSE line
                if line.startswith('data: '):
                    data_str = line[6:]
                    
                    if data_str == '[DONE]':
                        # Stream complete
                        self.response.is_complete = True
                        self.response.output_content = accumulated_content
                        
                        if not self.response.final_code and accumulated_content:
                            self.response.final_code = accumulated_content
                            
                        if self.on_complete_callback:
                            self.on_complete_callback(self.response)
                        return
                        
                    try:
                        data = json.loads(data_str)
                        self._process_stream_chunk(data, accumulated_content, tool_calls_accumulator)
                        
                        # Update accumulated content
                        if 'choices' in data and len(data['choices']) > 0:
                            delta = data['choices'][0].get('delta', {})
                            if 'content' in delta:
                                accumulated_content += delta['content']
                                
                    except json.JSONDecodeError as e:
                        logger.warning(f"Failed to parse SSE data: {e}, data: {data_str}")
                        
    def _process_stream_chunk(
        self,
        data: Dict[str, Any],
        accumulated_content: str,
        tool_calls_accumulator: Dict[str, Any]
    ):
        """Process a single chunk from the streaming response."""
        if 'choices' not in data or len(data['choices']) == 0:
            return
            
        choice = data['choices'][0]
        delta = choice.get('delta', {})
        
        # Handle content delta
        if 'content' in delta and delta['content']:
            content = delta['content']
            self.response.output_content += content
            
            if self.on_progress_callback:
                self.on_progress_callback(self.response)
                
        # Handle tool calls
        if 'tool_calls' in delta and delta['tool_calls']:
            for tool_call_delta in delta['tool_calls']:
                index = tool_call_delta.get('index')
                
                if index not in tool_calls_accumulator:
                    tool_calls_accumulator[index] = {
                        'id': '',
                        'type': 'function',
                        'function': {'name': '', 'arguments': ''}
                    }
                    
                tool_call = tool_calls_accumulator[index]
                
                if 'id' in tool_call_delta:
                    tool_call['id'] = tool_call_delta['id']
                if 'function' in tool_call_delta:
                    func_delta = tool_call_delta['function']
                    if 'name' in func_delta:
                        tool_call['function']['name'] = func_delta['name']
                    if 'arguments' in func_delta:
                        tool_call['function']['arguments'] += func_delta['arguments']
                        
        # Check if tool calls are complete (when finish_reason is 'tool_calls')
        finish_reason = choice.get('finish_reason')
        if finish_reason == 'tool_calls':
            # All tool calls for this chunk are complete
            self._handle_complete_tool_calls(tool_calls_accumulator, accumulated_content)
            tool_calls_accumulator.clear()
            
    def _handle_complete_tool_calls(
        self,
        tool_calls_accumulator: Dict[str, Any],
        accumulated_content: str
    ):
        """Handle complete tool calls from the stream."""
        tool_calls = []
        for index in sorted(tool_calls_accumulator.keys()):
            tool_call = tool_calls_accumulator[index]
            tool_calls.append(tool_call)
            
        if not tool_calls:
            return
            
        # Process each tool call
        for tool_call in tool_calls:
            call_id = tool_call.get('id', '')
            function_name = tool_call.get('function', {}).get('name', '')
            arguments_str = tool_call.get('function', {}).get('arguments', '{}')
            
            try:
                arguments = json.loads(arguments_str)
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse tool arguments: {e}")
                arguments = {}
                
            # Update response state
            self.response.current_tool_call = {
                'tool_name': function_name,
                'call_id': call_id,
                'arguments': arguments
            }
            self.response.tool_call_started = True
            self.response.tool_call_completed = False
            self.response.current_tool_call_id = call_id
            self.response.current_tool_name = function_name
            self.response.current_tool_status = "requested"
            self.response.current_tool_arguments = arguments_str
            self.response.tool_calls.append(tool_call)
            
            if function_name == "execute" and "code" in arguments:
                self.response.final_code = arguments["code"]
                
            # Execute tool on main thread
            self._execute_tool_call(function_name, call_id, arguments)
            
    def _execute_tool_call(self, tool_name: str, call_id: str, arguments: Dict[str, Any]):
        """Execute a tool call on the main Blender thread."""
        import bpy
        
        def execute_on_main_thread():
            from ..engine.tools import tools_manager
            from ..ui.advanced.manager import ui_manager
            
            context = bpy.context
            
            try:
                # Track tool call
                tool_call_data = {
                    'call_id': call_id,
                    'tool_name': tool_name,
                    'arguments_json': json.dumps(arguments)
                }
                ui_manager.handle_external_tool_call(tool_call_data)
                
                # Track assistant message if we have content
                if self.response.output_content or self.response.message_id:
                    ui_manager._track_assistant_message(
                        self.response.message_id or f"msg_{int(time.time() * 1000)}",
                        self.response.output_content or ""
                    )
                    
                # Execute tool
                success, result_data = tools_manager.handle_tool_call(tool_name, arguments, context)
                
                if not success:
                    status = "error"
                    result_data["status"] = "error"
                else:
                    status = result_data.get("status", "success")
                    
                backend_result = result_data
                
                # Format UI message
                if status == "success":
                    tool_result = result_data.get("result", "")
                    if tool_name == "execute":
                        ui_status_message = tool_result.strip() if tool_result.strip() else "Code executed successfully"
                    elif tool_name in ["viewport", "see_viewport", "add_viewport_render", "see_render"]:
                        image_data_key = "data_uri" if "data_uri" in (
                            tool_result if isinstance(tool_result, dict) else {}) else "image_data"
                        if isinstance(tool_result, dict) and image_data_key in tool_result:
                            image_width = tool_result.get("width", 0)
                            image_height = tool_result.get("height", 0)
                            ui_status_message = f"Captured {image_width}x{image_height} image successfully"
                            
                            image_message_text = "[Render captured]" if tool_name == "see_render" else "[Viewport captured]"
                            backend_result["_image_data"] = {
                                'data_uri': tool_result[image_data_key],
                                'message': image_message_text
                            }
                        else:
                            ui_status_message = "Image capture failed"
                            status = "error"
                            backend_result["status"] = "error"
                    elif tool_name == "query":
                        if isinstance(tool_result, dict) and "count" in tool_result:
                            count = tool_result.get("count", 0)
                            ui_status_message = f"Found {count} results"
                        else:
                            ui_status_message = "Query executed successfully"
                    else:
                        ui_status_message = "Tool executed successfully"
                else:
                    error_message = result_data.get("result", "Tool execution failed")
                    ui_status_message = error_message
                    
            except Exception as e:
                logger.error(f"Error executing tool '{tool_name}' on main thread: {str(e)}")
                self.response.tool_call_completed = True
                backend_result = {
                    "status": "error",
                    "result": f"Tool call execution failed: {str(e)}"
                }
                ui_status_message = f"Tool call execution failed: {str(e)}"
            else:
                self.response.tool_call_completed = True
                
            try:
                # Handle tool response
                image_data = backend_result.get("_image_data")
                
                tool_response_data = {
                    'call_id': call_id,
                    'result_json': json.dumps(backend_result),
                    'success': backend_result.get("status") == "success",
                    'ui_status_message': ui_status_message,
                    'backend_result': backend_result,
                    'image_data': image_data
                }
                ui_manager.handle_external_tool_response(tool_response_data)
                
                if "_image_data" in backend_result:
                    del backend_result["_image_data"]
                    
                # Store tool result for continuation
                self._pending_tool_results.append({
                    'tool_call_id': call_id,
                    'result': backend_result
                })
                
                logger.info(f"Tool call completed: {tool_name} (call_id: {call_id})")
                
                if self.on_progress_callback:
                    self.on_progress_callback(self.response)
                
                # Check if all tool calls are complete and continue conversation
                self._check_and_continue_after_tools()
                    
            except Exception as e:
                logger.warning(f"Failed to handle tool response: {str(e)}")
                
            return None
            
        bpy.app.timers.register(execute_on_main_thread, first_interval=0.0)
        
    def _check_and_continue_after_tools(self):
        """Check if all tool calls are complete and continue the conversation."""
        # Wait a bit to ensure all tool calls complete
        import bpy
        
        def check_after_delay():
            # If we have pending tool results and the response indicates tool calls are done
            if (self._pending_tool_results and 
                hasattr(self.response, 'tool_calls') and 
                self.response.tool_calls and
                hasattr(self.response, 'tool_call_completed') and
                self.response.tool_call_completed):
                
                # Make a continuation request with tool results
                self._continue_with_tool_results()
            return None
            
        bpy.app.timers.register(check_after_delay, first_interval=0.5)
        
    def _continue_with_tool_results(self):
        """Continue the conversation by sending tool results."""
        if not self._pending_tool_results:
            return
            
        try:
            from ..llm.request_builder import LLMRequestBuilder
            import bpy
            
            context = bpy.context
            
            # Build continuation request with tool results
            # For OpenRouter, we send tool results and let LLM continue
            tool_results = [
                {
                    'tool_call_id': tr['tool_call_id'],
                    'result': tr['result']
                }
                for tr in self._pending_tool_results
            ]
            
            # Build request with tool results but no new user prompt
            # The request builder will append tool result messages
            request = LLMRequestBuilder.build_openrouter_request(
                context=context,
                prompt="",  # Empty prompt - just continuing after tools
                include_history=False,  # Don't include full history, just tool results
                tool_results=tool_results
            )
            
            # Clear pending results
            pending_count = len(self._pending_tool_results)
            self._pending_tool_results.clear()
            
            # Reset response for continuation
            self.response = StreamingResponse()
            
            # Make new request
            self._is_connecting = True
            self._is_connected = False
            
            request_thread = threading.Thread(
                target=self._make_request,
                args=(request,),
                daemon=True
            )
            request_thread.start()
            self._current_request_thread = request_thread
            
            logger.info(f"Continuing conversation after {pending_count} tool calls")
            
        except Exception as e:
            logger.error(f"Failed to continue after tool calls: {e}")
            if self.on_error_callback:
                self.on_error_callback(f"Failed to continue after tool calls: {str(e)}")
        
    def _handle_http_error(self, error: HTTPError) -> str:
        """Handle HTTP errors from OpenRouter API."""
        try:
            error_body = error.read().decode('utf-8')
            error_data = json.loads(error_body)
            error_message = error_data.get('error', {}).get('message', 'Unknown error')
            error_type = error_data.get('error', {}).get('type', '')
            
            if error.code == 401:
                return "Invalid API key. Please check your OpenRouter API key."
            elif error.code == 429:
                return "Rate limit exceeded. Please wait before making another request."
            elif error.code == 500:
                return "OpenRouter server error. Please try again later."
            else:
                return f"API error ({error.code}): {error_message}"
                
        except Exception as e:
            logger.error(f"Failed to parse error response: {e}")
            if error.code == 401:
                return "Invalid API key. Please check your OpenRouter API key."
            elif error.code == 429:
                return "Rate limit exceeded. Please wait before making another request."
            else:
                return f"HTTP error {error.code}: {str(error)}"
                
    def close(self):
        """Cancel any ongoing request."""
        self._should_cancel = True
        self._is_connected = False
        self._is_connecting = False

    def validate_api_key(self, api_key: str) -> tuple[bool, str]:
        """
        Validate an OpenRouter API key by making a simple API call.
        
        Args:
            api_key: The API key to validate
            
        Returns:
            Tuple of (is_valid, error_message)
        """
        try:
            url = f"{self.BASE_URL}/models"
            
            headers = {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "HTTP-Referer": "https://github.com/vibe4d/blender-addon",
                "X-Title": "Vibe4D Blender Addon"
            }
            
            req = Request(url, headers=headers, method='GET')
            
            with urlopen(req, timeout=10) as response:
                if response.status == 200:
                    data = json.loads(response.read().decode('utf-8'))
                    # If we get a valid response with models, key is valid
                    if isinstance(data, dict) and 'data' in data:
                        return True, ""
                    else:
                        return False, "Invalid API response"
                else:
                    return False, f"HTTP {response.status}"
                    
        except HTTPError as e:
            if e.code == 401:
                return False, "Invalid API key"
            elif e.code == 429:
                return False, "Rate limit exceeded"
            else:
                return False, f"HTTP {e.code}: {str(e)}"
        except URLError as e:
            return False, f"Network error: {str(e)}"
        except Exception as e:
            logger.error(f"Error validating API key: {e}")
            return False, f"Validation error: {str(e)}"


# Global instance
openrouter_client = OpenRouterClient()

