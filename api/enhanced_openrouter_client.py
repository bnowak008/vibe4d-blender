"""
Enhanced OpenRouter client with comprehensive performance optimizations.

This module provides an optimized version of the OpenRouter client that integrates:
- Connection pooling and HTTP optimization
- Chunk-based SSE parsing
- Request compression and caching
- Enhanced error handling with retry logic
- Performance monitoring and metrics
"""

import json
import time
import threading
from typing import Dict, Any, Callable, Optional, List
from urllib.error import HTTPError, URLError

from .optimized_client import optimized_http_client
from .streaming_parser import optimized_streaming_client, SSEStreamingParser
from ..utils.logger import logger
from ..utils.error_recovery import error_recovery, ErrorSeverity, ErrorCategory


class StreamingResponse:
    """Container for streaming response data."""

    def __init__(self):
        self.output_content = ""
        self.final_code = ""
        self.status_messages = []
        self.progress = 0
        self.stage = ""
        self.success = False
        self.error = None
        self.message_id = None
        self.request_id = None
        self.usage_info = {}
        self.is_complete = False
        self.tool_calls = []
        self.assistant_message_added = False
        self.current_tool_call = None
        self.tool_call_started = False
        self.tool_call_completed = False
        self.tool_events = []
        self.web_search_events = []
        self.current_tool_name = None
        self.current_tool_status = None
        self.current_tool_success = False
        self.current_search_query = None
        self.current_search_status = None
        self.current_search_success = False
        self.current_search_result_count = 0
        self.current_tool_call_id = None
        self.current_tool_arguments = None
        self.error_code = None
        self.error_retryable = False
        self.error_suggestions = []
        self.thinking_content = ""  # Added for thinking/reasoning content


class EnhancedOpenRouterClient:
    """Enhanced OpenAI-compatible client (OpenRouter + local LLM servers).

    Speaks the OpenAI HTTP dialect (/chat/completions, /models, SSE deltas).
    The endpoint, auth header and timeout are resolved per request from the
    saved provider config (utils/storage.load_provider_config), local-first:
    with nothing configured the client targets the local Ollama endpoint.
    """

    # Kept for reference/fallback only — the effective endpoint comes from the
    # provider config via _resolve_base_url().
    OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

    # Hard cap on tool-call continuation rounds per user turn. Prevents a
    # runaway agent loop if the model keeps calling tools without finishing.
    MAX_TOOL_ROUNDS = 12

    def __init__(
        self,
        enable_compression: bool = True,
        enable_caching: bool = True,
        connection_pool_size: int = 10,
        cache_size: int = 100,
    ):
        self.api_key = None
        # None = provider-aware default (openrouter 120s, local 300s — local
        # CPU models can exceed 120s to first token). Set an int to override.
        self.timeout = None
        self._is_connecting = False
        self._is_connected = False
        self._current_request_thread = None
        self._should_cancel = False
        self._pending_tool_results = []
        self._expected_tool_results = 0
        self._awaiting_tool_continuation = False
        # Per-turn conversation state, reused verbatim by tool continuations
        # so the model always sees the original prompt and all prior rounds.
        self._turn_messages = []
        self._turn_request_template = {}
        self._tool_round_count = 0

        # Performance optimization settings
        self.enable_compression = enable_compression
        self.enable_caching = enable_caching
        self.connection_pool_size = connection_pool_size
        self.cache_size = cache_size

        # Performance metrics
        self._metrics = {
            "requests_total": 0,
            "requests_successful": 0,
            "requests_failed": 0,
            "average_response_time": 0,
            "compression_ratio": 0,
            "cache_hit_rate": 0,
            "sse_events_processed": 0,
            "tool_calls_executed": 0,
        }
        self._metrics_lock = threading.Lock()

        # Streaming parser for SSE
        self.sse_parser = SSEStreamingParser(chunk_size=4096)

        logger.info(
            f"EnhancedOpenRouterClient initialized with compression={enable_compression}, "
            f"caching={enable_caching}, pool_size={connection_pool_size}"
        )

    def set_api_key(self, api_key: str):
        """Set the API key (OpenRouter; optional for local OpenAI-compatible servers)."""
        self.api_key = api_key
        logger.debug("API key set in EnhancedOpenRouterClient")

    # ------------------------------------------------------------------
    # Provider resolution (plan Phase 3.2)
    # ------------------------------------------------------------------

    def _get_provider_config(self) -> Dict[str, Any]:
        """Load the effective provider config (lazy import: storage is bpy-free
        but we keep module import order robust at addon load time)."""
        try:
            from ..utils.storage import config_storage

            return config_storage.load_provider_config()
        except Exception as e:
            logger.warning(
                f"Could not load provider config, using OpenRouter default: {e}"
            )
            return {
                "type": "openrouter",
                "base_url": self.OPENROUTER_BASE_URL,
                "api_key": None,
                "timeout": None,
                "requires_api_key": True,
            }

    def _resolve_base_url(self, provider: Optional[Dict[str, Any]] = None) -> str:
        """Resolve the OpenAI-compatible base URL from the provider config."""
        provider = provider or self._get_provider_config()
        base = (provider.get("base_url") or "").strip().rstrip("/")
        return base or self.OPENROUTER_BASE_URL

    def _resolve_timeout(self, provider: Optional[Dict[str, Any]] = None) -> int:
        """Effective request timeout: explicit override > provider config > per-type default."""
        if self.timeout:
            return self.timeout
        provider = provider or self._get_provider_config()
        if provider.get("timeout"):
            return provider["timeout"]
        from ..utils.storage import DEFAULT_PROVIDER_TIMEOUTS

        return DEFAULT_PROVIDER_TIMEOUTS.get(provider.get("type"), 120)

    def _build_headers(
        self,
        provider: Dict[str, Any],
        api_key_override: Optional[str] = None,
        for_stream: bool = True,
    ) -> Dict[str, str]:
        """Build auth + metadata headers for the resolved provider.

        Local OpenAI-compatible servers commonly run without auth — the
        Authorization header is simply omitted when no key is configured.
        OpenRouter-specific metadata headers are only sent to OpenRouter.
        """
        headers: Dict[str, str] = {
            "Content-Type": "application/json",
            "Accept": "text/event-stream" if for_stream else "application/json",
        }
        if for_stream:
            headers["Cache-Control"] = "no-cache"

        key = (
            api_key_override
            if api_key_override is not None
            else (self.api_key or provider.get("api_key") or "")
        ).strip()
        if key:
            if key.lower().startswith("bearer "):
                key = key[7:].strip()
            headers["Authorization"] = f"Bearer {key}"

        if provider.get("type") == "openrouter":
            headers["HTTP-Referer"] = "https://github.com/kiln/blender-addon"
            headers["X-Title"] = "Kiln Blender Addon"

        return headers

    def is_ready_for_new_request(self) -> bool:
        """Check if client is ready for a new request."""
        return not self._is_connecting and not self._is_connected

    def _update_metrics(self, metric: str, value: Any):
        """Update performance metrics."""
        with self._metrics_lock:
            if metric in self._metrics:
                if isinstance(value, (int, float)):
                    if metric == "average_response_time":
                        # Update running average
                        current_avg = self._metrics[metric]
                        total_requests = self._metrics["requests_total"]
                        if total_requests > 0:
                            self._metrics[metric] = (
                                current_avg * (total_requests - 1) + value
                            ) / total_requests
                    else:
                        self._metrics[metric] += value

    def send_prompt_request(
        self,
        request_data: Dict[str, Any],
        on_progress: Optional[Callable[[StreamingResponse], None]] = None,
        on_complete: Optional[Callable[[StreamingResponse], None]] = None,
        on_error: Optional[Callable[[str], None]] = None,
    ) -> bool:
        """
        Send a prompt request to the configured provider (OpenRouter or a
        local OpenAI-compatible server) with streaming and optimizations.
        """
        provider = self._get_provider_config()
        has_key = bool((self.api_key or provider.get("api_key") or "").strip())
        if provider.get("type") == "openrouter" and not has_key:
            if on_error:
                on_error("OpenRouter API key not set")
            return False

        if self._is_connecting or self._is_connected:
            logger.warning("EnhancedOpenRouter client is busy")
            return False

        self._is_connecting = True
        self._should_cancel = False
        self._pending_tool_results = []
        self._expected_tool_results = 0
        self._awaiting_tool_continuation = False
        self._tool_round_count = 0

        # Snapshot the turn so tool continuations reuse the exact conversation,
        # model and tool schemas instead of rebuilding with a "Continue" prompt
        # (which dropped history and caused repetitive tool-call loops).
        self._turn_messages = [dict(msg) for msg in request_data.get("messages", [])]
        self._turn_request_template = {
            "model": request_data.get("model"),
            "tools": request_data.get("tools"),
            "tool_choice": request_data.get("tool_choice"),
        }

        self.on_progress_callback = on_progress
        self.on_complete_callback = on_complete
        self.on_error_callback = on_error

        self.response = StreamingResponse()
        if not hasattr(self.response, "thinking_content"):
            self.response.thinking_content = ""

        # Start request in background thread
        request_thread = threading.Thread(
            target=self._make_optimized_request, args=(request_data,), daemon=True
        )
        request_thread.start()
        self._current_request_thread = request_thread

        return True

    def _make_optimized_request(self, request_data: Dict[str, Any]):
        """Make optimized HTTP request to OpenRouter API."""
        start_time = time.time()

        try:
            self._is_connected = True
            self._is_connecting = False
            self._update_metrics("requests_total", 1)

            provider = self._get_provider_config()
            url = f"{self._resolve_base_url(provider)}/chat/completions"

            # Prepare request headers (provider-aware auth; local servers often
            # run without any key)
            headers = self._build_headers(provider, for_stream=True)

            # Ensure stream is True
            request_data = request_data.copy()
            request_data["stream"] = True

            # Convert to JSON with proper encoding
            try:
                json_str = json.dumps(request_data, ensure_ascii=True, allow_nan=False)
                json_data = json_str.encode("utf-8")

                # Validate JSON can be parsed (sanity check)
                try:
                    json.loads(json_str)
                    logger.info(
                        f"✓ JSON validation passed, size: {len(json_data)} bytes"
                    )
                except json.JSONDecodeError as parse_err:
                    logger.error(f"✗ JSON validation FAILED: {parse_err}")
                    logger.error(f"JSON string (first 1000 chars): {json_str[:1000]}")
                    raise ValueError(f"Generated invalid JSON: {parse_err}")

                # Write JSON to debug file for inspection
                try:
                    import tempfile
                    import os

                    debug_path = os.path.join(
                        tempfile.gettempdir(), "kiln_last_request.json"
                    )
                    with open(debug_path, "w", encoding="utf-8") as f:
                        f.write(json_str)
                    logger.info(f"Debug: Wrote request JSON to {debug_path}")
                except Exception as write_err:
                    logger.warning(f"Could not write debug JSON: {write_err}")

            except (TypeError, ValueError) as e:
                error_msg = f"Failed to serialize request to JSON: {e}"
                logger.error(error_msg)
                # Log problematic data types
                for key, value in request_data.items():
                    logger.error(f"  {key}: type={type(value).__name__}")
                    if key == "messages" and isinstance(value, list):
                        for i, msg in enumerate(value):
                            logger.error(
                                f"    message[{i}]: {type(msg).__name__}, keys={list(msg.keys()) if isinstance(msg, dict) else 'N/A'}"
                            )
                self.response.success = False
                self.response.error = error_msg
                if self.on_error_callback:
                    self.on_error_callback(error_msg)
                return

            # Log request details
            model_name = request_data.get("model", "N/A")
            logger.info(
                f"Sending request to provider '{provider.get('type')}' ({self._resolve_base_url(provider)}) - "
                f"Model: {model_name}, Messages: {len(request_data.get('messages', []))}, Has tools: {bool(request_data.get('tools'))}"
            )

            # Make optimized HTTP request with streaming
            result = optimized_http_client.request(
                method="POST",
                url=url,
                headers=headers,
                data=json_data,
                use_cache=False,  # Don't cache streaming requests
                timeout=self._resolve_timeout(provider),
                stream=True,  # Enable streaming mode
            )

            if not result["success"]:
                error_msg = result.get("error", "Unknown error")
                logger.error(f"Optimized request failed: {error_msg}")
                self.response.success = False
                self.response.error = error_msg
                self._update_metrics("requests_failed", 1)

                # Report error to recovery system
                error_recovery.handle_error(
                    Exception(error_msg),
                    context={
                        "component": "openrouter_client",
                        "operation": "api_request",
                        "request_data": request_data,
                    },
                    severity=ErrorSeverity.HIGH,
                    category=ErrorCategory.API,
                )

                if self.on_error_callback:
                    self.on_error_callback(error_msg)
                return

            # Handle streaming response
            self._handle_optimized_streaming_response(result)

            # Update success metrics
            response_time = time.time() - start_time
            self._update_metrics("requests_successful", 1)
            self._update_metrics("average_response_time", response_time)

            logger.info(f"Request completed successfully in {response_time:.3f}s")

        except HTTPError as e:
            error_msg = self._handle_http_error(e)
            logger.error(f"HTTP error in optimized request: {error_msg}")
            self.response.success = False
            self.response.error = error_msg
            self._update_metrics("requests_failed", 1)

            # Report error to recovery system
            error_recovery.handle_error(
                e,
                context={
                    "component": "openrouter_client",
                    "operation": "http_request",
                    "error_message": error_msg,
                },
                severity=ErrorSeverity.HIGH,
                category=ErrorCategory.API,
            )

            if self.on_error_callback:
                self.on_error_callback(error_msg)

        except URLError as e:
            error_msg = f"Network error: {str(e)}"
            logger.error(f"Network error in optimized request: {error_msg}")
            self.response.success = False
            self.response.error = error_msg
            self._update_metrics("requests_failed", 1)

            # Report error to recovery system
            error_recovery.handle_error(
                e,
                context={
                    "component": "openrouter_client",
                    "operation": "network_request",
                    "error_message": error_msg,
                },
                severity=ErrorSeverity.HIGH,
                category=ErrorCategory.NETWORK,
            )

            if self.on_error_callback:
                self.on_error_callback(error_msg)

        except Exception as e:
            import traceback

            tb = traceback.format_exc()
            error_msg = f"Unexpected error in optimized request: {str(e) if e is not None else 'Unknown error'}"
            logger.error(f"{error_msg}\n{tb}")
            self.response.success = False
            self.response.error = error_msg
            self._update_metrics("requests_failed", 1)

            # Report error to recovery system
            error_recovery.handle_error(
                e,
                context={
                    "component": "openrouter_client",
                    "operation": "request",
                    "error_message": error_msg,
                    "traceback": tb,
                },
                severity=ErrorSeverity.CRITICAL,
                category=ErrorCategory.SYSTEM,
            )

            if self.on_error_callback:
                self.on_error_callback(error_msg)

        finally:
            self._is_connected = False
            self._is_connecting = False

    def _handle_optimized_streaming_response(self, http_result: Dict[str, Any]):
        """Handle streaming response with optimized SSE parsing."""
        try:
            # Get the response object from HTTP result
            response_obj = http_result.get("response_obj")
            if not response_obj:
                logger.error("No response object available for streaming")
                return

            accumulated_content = ""
            tool_calls_accumulator = {}
            chunk_count = 0

            logger.info("Starting optimized streaming response processing")

            # Process streaming response using optimized parser
            for chunk_data in self._read_stream_chunks(response_obj):
                if self._should_cancel:
                    break

                chunk_count += 1

                # Parse chunk using optimized SSE parser
                events = self.sse_parser.feed_data(chunk_data)

                for event_data in events:
                    if event_data:
                        self._process_stream_chunk(
                            event_data, accumulated_content, tool_calls_accumulator
                        )

                        # Update accumulated content
                        if "choices" in event_data and len(event_data["choices"]) > 0:
                            delta = event_data["choices"][0].get("delta", {})
                            content_text = self._extract_content_text(
                                delta.get("content")
                            )
                            if content_text:
                                accumulated_content += content_text

                # Update metrics
                self._update_metrics("sse_events_processed", len(events))

            # Handle completion
            if not self.response.is_complete and not self._should_cancel:
                logger.warning(
                    f"Stream ended without completion: {chunk_count} chunks processed"
                )
                if accumulated_content:
                    self.response.output_content = accumulated_content
                    self.response.is_complete = True
                    self.response.success = True
                    if self.on_complete_callback:
                        self.on_complete_callback(self.response)

            logger.info(
                f"Optimized streaming completed: {chunk_count} chunks, "
                f"{len(accumulated_content)} chars, events: {self._metrics['sse_events_processed']}"
            )

        except Exception as e:
            logger.error(f"Error in optimized streaming response: {e}")
            raise

    def _read_stream_chunks(self, response_obj) -> bytes:
        """Read chunks from streaming response."""
        chunk_size = 4096  # 4KB chunks for optimal performance

        while True:
            chunk = response_obj.read(chunk_size)
            if not chunk:
                break
            yield chunk

    def _process_stream_chunk(
        self,
        data: Dict[str, Any],
        accumulated_content: str,
        tool_calls_accumulator: Dict[str, Any],
    ):
        """Process a single chunk from the streaming response."""
        # This method is similar to the original but optimized
        if "choices" not in data or len(data["choices"]) == 0:
            return

        choice = data["choices"][0]
        delta = choice.get("delta", {})

        # Handle content delta
        content_text = self._extract_content_text(delta.get("content"))
        if content_text:
            self.response.output_content += content_text
            self._extract_thinking_from_content(content_text)

            if self.on_progress_callback:
                try:
                    self.on_progress_callback(self.response)
                except Exception as e:
                    logger.error(f"Error in progress callback: {e}")

        # Handle reasoning field
        if "reasoning" in delta and delta["reasoning"]:
            if not hasattr(self.response, "thinking_content"):
                self.response.thinking_content = ""
            self.response.thinking_content += delta["reasoning"]
            if self.on_progress_callback:
                self.on_progress_callback(self.response)

        # Handle tool calls (similar to original implementation but optimized)
        if "tool_calls" in delta and delta["tool_calls"]:
            self._process_tool_call_delta(delta["tool_calls"], tool_calls_accumulator)

        # Check for completion
        finish_reason = choice.get("finish_reason")
        if finish_reason == "tool_calls" or (
            finish_reason == "stop" and tool_calls_accumulator
        ):
            self._handle_complete_tool_calls(
                tool_calls_accumulator, accumulated_content
            )
            tool_calls_accumulator.clear()
        elif finish_reason == "stop":
            # Normal completion
            self.response.is_complete = True
            self.response.output_content = accumulated_content
            self.response.success = True

            if self._awaiting_tool_continuation:
                logger.info(
                    "Stream complete but awaiting tool continuation - deferring completion"
                )
                self._is_connected = False
                self._is_connecting = False
                return

            if self.on_complete_callback:
                self.on_complete_callback(self.response)

    def _extract_content_text(self, content_delta) -> str:
        """Normalize content deltas to plain string."""
        if content_delta is None:
            return ""
        if isinstance(content_delta, str):
            return content_delta
        if isinstance(content_delta, dict) and "text" in content_delta:
            return str(content_delta.get("text", ""))
        if isinstance(content_delta, list):
            parts = []
            for part in content_delta:
                if isinstance(part, dict):
                    if "text" in part:
                        parts.append(str(part.get("text", "")))
                    elif "content" in part:
                        nested = self._extract_content_text(part.get("content"))
                        if nested:
                            parts.append(nested)
                else:
                    parts.append(str(part))
            return "".join(parts)
        return str(content_delta)

    def _extract_thinking_from_content(self, content: str):
        """Extract thinking content from <thinking> tags."""
        import re

        if not hasattr(self.response, "thinking_content"):
            self.response.thinking_content = ""

        thinking_pattern = re.compile(r"<thinking>(.*?)</thinking>", re.DOTALL)
        matches = thinking_pattern.findall(content)
        if matches:
            for match in matches:
                self.response.thinking_content += match.strip() + "\n"

    def _process_tool_call_delta(self, tool_calls_delta: List[Dict], accumulator: Dict):
        """Process tool call delta from streaming response."""
        for tool_call_delta in tool_calls_delta:
            index = tool_call_delta.get("index", 0)

            if index not in accumulator:
                accumulator[index] = {
                    "id": "",
                    "type": "function",
                    "function": {"name": "", "arguments": ""},
                }

            tool_call = accumulator[index]

            if "id" in tool_call_delta:
                tool_call["id"] = tool_call_delta["id"]
            if "function" in tool_call_delta:
                func_delta = tool_call_delta["function"]
                if func_delta.get("name"):
                    tool_call["function"]["name"] = func_delta["name"]
                if func_delta.get("arguments") is not None:
                    tool_call["function"]["arguments"] += func_delta["arguments"]

    def _handle_complete_tool_calls(
        self, tool_calls_accumulator: Dict, accumulated_content: str
    ):
        """Handle complete tool calls from the stream."""
        logger.info(f"Processing {len(tool_calls_accumulator)} complete tool calls")

        tool_calls = []
        for index in sorted(tool_calls_accumulator.keys()):
            tool_call = tool_calls_accumulator[index]
            tool_calls.append(tool_call)

        if not tool_calls:
            logger.warning("No tool calls found in accumulator")
            return

        # Continuation only proceeds once every tool call of this round answered
        self._expected_tool_results = len(tool_calls)

        # Process each tool call
        for tool_call in tool_calls:
            call_id = tool_call.get("id", "")
            function_name = tool_call.get("function", {}).get("name", "")
            arguments_str = tool_call.get("function", {}).get("arguments", "{}")

            logger.debug(f"Tool call: id={call_id}, name={function_name}")

            # Handle empty arguments
            if not arguments_str or arguments_str.strip() == "":
                arguments_str = "{}"

            try:
                arguments = json.loads(arguments_str)
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse tool arguments: {e}")
                arguments = {}

            # Update response state
            self.response.current_tool_call = {
                "tool_name": function_name,
                "call_id": call_id,
                "arguments": arguments,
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
            self._awaiting_tool_continuation = True

            # Update metrics
            self._update_metrics("tool_calls_executed", 1)

    def _execute_tool_call(
        self, tool_name: str, call_id: str, arguments: Dict[str, Any]
    ):
        """Execute a tool call on the main Blender thread."""
        import bpy

        def execute_on_main_thread():
            from ..engine.tools import tools_manager

            context = bpy.context

            try:
                # Execute tool
                logger.info(f"Executing tool '{tool_name}' with args: {arguments}")
                success, result_data = tools_manager.handle_tool_call(
                    tool_name, arguments, context
                )

                logger.info(f"Tool {tool_name} returned: success={success}")

                # Ensure result_data is a dict
                if not isinstance(result_data, dict):
                    result_data = {
                        "result": str(result_data) if result_data else "No result",
                        "status": "success" if success else "error",
                    }

                if not success:
                    result_data["status"] = "error"

                backend_result = result_data

                # Format UI message (simplified for performance)
                if success:
                    if tool_name == "execute":
                        tool_result = result_data.get("result", "")
                        ui_status_message = (
                            tool_result
                            if isinstance(tool_result, str) and tool_result.strip()
                            else "Code executed successfully"
                        )
                    elif tool_name in [
                        "viewport",
                        "see_viewport",
                        "add_viewport_render",
                        "see_render",
                    ]:
                        ui_status_message = "Image captured successfully"
                    else:
                        ui_status_message = "Tool executed successfully"
                else:
                    ui_status_message = str(
                        result_data.get("result", "Tool execution failed")
                    )

            except Exception as e:
                logger.error(f"Error executing tool '{tool_name}': {e}")
                self.response.tool_call_completed = True
                backend_result = {
                    "status": "error",
                    "result": f"Tool call execution failed: {str(e)}",
                }
                ui_status_message = f"Tool call execution failed: {str(e)}"

                # Report tool execution error to recovery system
                error_recovery.handle_error(
                    e,
                    context={
                        "component": "tool_execution",
                        "operation": tool_name,
                        "arguments": arguments,
                        "tool_call_id": call_id,
                    },
                    severity=ErrorSeverity.HIGH,
                    category=ErrorCategory.TOOL_EXECUTION,
                )
            else:
                self.response.tool_call_completed = True

            try:
                # Handle tool response
                tool_response_data = {
                    "call_id": call_id,
                    "content": json.dumps(backend_result),
                    "success": backend_result.get("status") == "success",
                    "ui_message": ui_status_message,
                    "backend_result": backend_result,
                }

                # Send to UI manager
                try:
                    from ..ui.advanced.manager import ui_manager

                    ui_manager.handle_external_tool_response(tool_response_data)
                except ImportError:
                    logger.warning("Could not import ui_manager for tool response")

                # Store tool result for continuation
                tool_result = {"tool_call_id": call_id, "result": backend_result}
                self._pending_tool_results.append(tool_result)

                logger.info(f"Tool call completed: {tool_name} (call_id: {call_id})")

                if self.on_progress_callback:
                    self.on_progress_callback(self.response)

                # Check if all tool calls are complete and continue conversation
                self._check_and_continue_after_tools()

            except Exception as e:
                logger.warning(f"Failed to handle tool response: {e}")

            return None

        bpy.app.timers.register(execute_on_main_thread, first_interval=0.0)

    def _check_and_continue_after_tools(self):
        """Check if all tool calls are complete and continue the conversation."""
        import bpy

        def check_after_delay():
            if (
                self._pending_tool_results
                and len(self._pending_tool_results)
                >= max(self._expected_tool_results, 1)
                and hasattr(self.response, "tool_calls")
                and self.response.tool_calls
                and hasattr(self.response, "tool_call_completed")
                and self.response.tool_call_completed
            ):

                self._continue_with_tool_results()
                return None

            if self._pending_tool_results:
                return 0.5  # re-run after delay

            return None

        bpy.app.timers.register(check_after_delay, first_interval=0.5)

    def _continue_with_tool_results(self):
        """Continue the conversation by sending tool results.

        Reuses the turn state snapshotted in send_prompt_request (original
        messages, model, tool schemas) and appends this round's assistant +
        tool messages, so the model keeps the full conversation instead of
        receiving a bare "Continue" prompt with no history.
        """
        if not self._pending_tool_results:
            logger.debug("No pending tool results to continue with")
            return

        try:
            # --- Agent loop guard: hard cap on continuation rounds ---
            self._tool_round_count += 1
            if self._tool_round_count > self.MAX_TOOL_ROUNDS:
                logger.error(
                    f"Tool round limit ({self.MAX_TOOL_ROUNDS}) reached - finishing turn "
                    f"with {len(self._pending_tool_results)} unanswered tool result(s)"
                )
                self._pending_tool_results.clear()
                self._expected_tool_results = 0
                self._awaiting_tool_continuation = False

                limit_msg = (
                    f"I stopped after {self.MAX_TOOL_ROUNDS} tool steps without finishing "
                    "the task. The scene may be partially updated - please review it and "
                    "send a follow-up prompt if you want me to continue."
                )
                self.response = StreamingResponse()
                if not hasattr(self.response, "thinking_content"):
                    self.response.thinking_content = ""
                self.response.output_content = limit_msg
                self.response.is_complete = True
                self.response.success = True
                if self.on_complete_callback:
                    self.on_complete_callback(self.response)
                return

            if not self._turn_messages or not self._turn_request_template.get("model"):
                # Continuation without turn state (e.g. client re-created mid-turn)
                error_msg = (
                    "Conversation state lost - could not continue after tool calls"
                )
                logger.error(error_msg)
                self._pending_tool_results.clear()
                self._expected_tool_results = 0
                self._awaiting_tool_continuation = False
                if self.on_error_callback:
                    self.on_error_callback(error_msg)
                return

            messages = self._turn_messages

            # Add assistant message with this round's tool calls
            if hasattr(self.response, "tool_calls") and self.response.tool_calls:
                assistant_content = getattr(self.response, "output_content", "") or ""

                formatted_tool_calls = []
                for tc in self.response.tool_calls:
                    call_id = tc.get("id") or f"call_{int(time.time() * 1000)}"
                    formatted_tool_calls.append(
                        {
                            "id": call_id,
                            "type": "function",
                            "function": {
                                "name": tc.get("function", {}).get("name", ""),
                                "arguments": tc.get("function", {}).get(
                                    "arguments", "{}"
                                ),
                            },
                        }
                    )

                assistant_msg = {
                    "role": "assistant",
                    "content": assistant_content if assistant_content else None,
                    "tool_calls": formatted_tool_calls,
                }
                messages.append(assistant_msg)

            # Add tool response messages for every call made this round
            pending_count = len(self._pending_tool_results)
            for tr in self._pending_tool_results:
                tool_msg = {
                    "role": "tool",
                    "tool_call_id": tr["tool_call_id"],
                    "content": (
                        json.dumps(tr["result"])
                        if isinstance(tr["result"], dict)
                        else str(tr["result"])
                    ),
                }
                messages.append(tool_msg)

            # Clear per-round state
            self._pending_tool_results.clear()
            self._expected_tool_results = 0
            self._turn_messages = messages

            # Reset response for continuation
            self.response = StreamingResponse()
            if not hasattr(self.response, "thinking_content"):
                self.response.thinking_content = ""
            self._awaiting_tool_continuation = False

            # Make new request with the same model/tools as the original turn
            template = self._turn_request_template
            request = {"model": template["model"], "messages": messages, "stream": True}

            if template.get("tools"):
                request["tools"] = template["tools"]
                request["tool_choice"] = template.get("tool_choice", "auto")

            request_thread = threading.Thread(
                target=self._make_optimized_request, args=(request,), daemon=True
            )
            request_thread.start()
            self._current_request_thread = request_thread

            logger.info(
                f"Continuing conversation after {pending_count} tool calls "
                f"(round {self._tool_round_count}/{self.MAX_TOOL_ROUNDS})"
            )

        except Exception as e:
            logger.error(f"Failed to continue after tool calls: {e}")
            if self.on_error_callback:
                self.on_error_callback(f"Failed to continue after tool calls: {str(e)}")

    def _handle_http_error(self, error: HTTPError) -> str:
        """Handle HTTP errors with enhanced error messages."""
        try:
            error_body = error.read().decode("utf-8")
            logger.error(f"OpenRouter API error response: {error_body}")

            try:
                error_data = json.loads(error_body)
                error_message = error_data.get("error", {}).get(
                    "message", "Unknown error"
                )
                error_type = error_data.get("error", {}).get("type", "")
            except json.JSONDecodeError:
                error_message = error_body
                error_type = ""

            if error.code == 401:
                return "Invalid API key. Please check your OpenRouter API key."
            elif error.code == 429:
                return "Rate limit exceeded. Please wait before making another request."
            elif error.code == 500:
                return "OpenRouter server error. Please try again later."
            elif error.code == 503:
                return "OpenRouter service unavailable. Please try again later."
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
        """Cancel any ongoing request and cleanup resources."""
        self._should_cancel = True
        self._is_connected = False
        self._is_connecting = False

        # Close HTTP client connections
        optimized_http_client.close()

    def get_performance_metrics(self) -> Dict[str, Any]:
        """Get comprehensive performance metrics."""
        with self._metrics_lock:
            metrics = self._metrics.copy()

        # Add HTTP client metrics
        http_metrics = optimized_http_client.get_metrics()
        metrics.update(
            {
                "http_requests_total": http_metrics.get("requests_total", 0),
                "http_requests_cached": http_metrics.get("requests_cached", 0),
                "http_requests_compressed": http_metrics.get("requests_compressed", 0),
                "http_retries_total": http_metrics.get("retries_total", 0),
                "http_errors_total": http_metrics.get("errors_total", 0),
            }
        )

        # Add SSE parser metrics
        sse_stats = self.sse_parser.get_stats()
        metrics.update(
            {
                "sse_chunks_processed": sse_stats.get("chunks_processed", 0),
                "sse_events_parsed": sse_stats.get("events_parsed", 0),
                "sse_json_objects_extracted": sse_stats.get(
                    "json_objects_extracted", 0
                ),
                "sse_buffer_size_peak": sse_stats.get("buffer_size_peak", 0),
            }
        )

        # Calculate derived metrics
        if metrics["requests_total"] > 0:
            metrics["success_rate"] = (
                metrics["requests_successful"] / metrics["requests_total"]
            ) * 100
            metrics["cache_hit_rate"] = (
                (metrics["http_requests_cached"] / metrics["http_requests_total"]) * 100
                if metrics["http_requests_total"] > 0
                else 0
            )
            metrics["compression_ratio"] = (
                (metrics["http_requests_compressed"] / metrics["http_requests_total"])
                * 100
                if metrics["http_requests_total"] > 0
                else 0
            )

        return metrics

    def reset_performance_metrics(self):
        """Reset all performance metrics."""
        with self._metrics_lock:
            self._metrics = {
                "requests_total": 0,
                "requests_successful": 0,
                "requests_failed": 0,
                "average_response_time": 0,
                "compression_ratio": 0,
                "cache_hit_rate": 0,
                "sse_events_processed": 0,
                "tool_calls_executed": 0,
            }

        # Reset HTTP client metrics
        optimized_http_client._metrics = {
            "requests_total": 0,
            "requests_cached": 0,
            "requests_compressed": 0,
            "connection_reuses": 0,
            "retries_total": 0,
            "errors_total": 0,
        }

        # Reset SSE parser stats
        self.sse_parser.reset_stats()

    def validate_api_key(self, api_key: Optional[str] = None) -> tuple[bool, str]:
        """Validate connectivity/credentials against the resolved provider.

        OpenRouter: classic behavior — key required, 200 on /models, 401 = bad key.
        openai_compat (local-first): "server ok" is any reachable response with
        status < 500 on /models. Many local servers ignore auth entirely, so a
        401/403 without a key is NOT an error; only a server that rejects a key
        we actually sent counts as invalid.
        """
        try:
            provider = self._get_provider_config()
            provider_type = provider.get("type")

            # Normalize API key format
            key = (
                api_key if api_key is not None else provider.get("api_key") or ""
            ).strip()
            if (len(key) >= 2) and (
                (key[0] == '"' and key[-1] == '"') or (key[0] == "'" and key[-1] == "'")
            ):
                key = key[1:-1].strip()
            if key.lower().startswith("bearer "):
                key = key[7:].strip()
            if "=" in key and not key.lower().startswith("sk-"):
                left, right = key.split("=", 1)
                if left.strip().lower().endswith(
                    "api_key"
                ) or left.strip().lower().endswith("apikey"):
                    key = right.strip()

            if provider_type == "openrouter" and not key:
                return False, "Missing API key"

            url = f"{self._resolve_base_url(provider)}/models"
            headers = self._build_headers(
                provider, api_key_override=key, for_stream=False
            )

            # Local servers may be slow to answer while loading a model into
            # memory; give openai_compat a longer probe window.
            probe_timeout = 10 if provider_type == "openrouter" else 30
            result = optimized_http_client.request(
                "GET", url, headers=headers, timeout=probe_timeout
            )

            status = result.get("status_code")

            if provider_type != "openrouter":
                if status is not None and status < 500:
                    if status in (401, 403) and key:
                        return False, f"Server rejected the API key ({status})"
                    return True, ""
                if result.get("success"):
                    return True, ""
                error_msg = (
                    result.get("error")
                    or f"HTTP {status if status is not None else 'no response'}"
                )
                return False, f"Model server unreachable: {error_msg}"

            if result["success"] and status == 200:
                return True, ""
            else:
                error_msg = result.get(
                    "error", f"HTTP {status if status is not None else 'unknown'}"
                )
                if status == 401:
                    return False, "Unauthorized (401). Invalid API key."
                return False, error_msg

        except Exception as e:
            logger.error(f"Error validating API key: {e}")
            return False, f"Validation error: {str(e)}"

    def fetch_models(self, api_key: Optional[str] = None) -> tuple[bool, list, str]:
        """Fetch available models from the resolved provider's /models endpoint.

        Works for OpenRouter and any OpenAI-compatible server (Ollama, LM
        Studio, llama.cpp, vLLM). Local servers do not advertise tool support,
        so openai_compat models get supports_tools=None ("unknown") unless a
        field explicitly enables it — the picker must still show them.
        """
        try:
            provider = self._get_provider_config()
            provider_type = provider.get("type")

            # Normalize API key
            key = (
                api_key if api_key is not None else provider.get("api_key") or ""
            ).strip()
            if key.lower().startswith("bearer "):
                key = key[7:].strip()

            if provider_type == "openrouter" and not key:
                return False, [], "Missing API key"

            url = f"{self._resolve_base_url(provider)}/models"
            headers = self._build_headers(
                provider, api_key_override=key, for_stream=False
            )

            probe_timeout = 10 if provider_type == "openrouter" else 30
            result = optimized_http_client.request(
                "GET", url, headers=headers, timeout=probe_timeout
            )

            if not result["success"]:
                status = result.get("status_code")
                # A non-2xx local response still proves the server speaks to us;
                # only treat unreachable/5xx as fatal for openai_compat.
                if (
                    provider_type != "openrouter"
                    and status is not None
                    and status < 500
                    and not isinstance(result.get("data"), (dict, list))
                ):
                    return False, [], f"Model server responded with HTTP {status}"
                error_msg = result.get("error", "Unknown error")
                if status == 401:
                    return False, [], "Unauthorized (401). Invalid API key."
                return False, [], error_msg

            # Parse models from response
            data = result["data"]
            models = []

            if isinstance(data, dict) and "data" in data:
                model_list = data["data"]
            elif isinstance(data, list):
                model_list = data
            else:
                return False, [], "Unexpected response format"

            for model in model_list:
                if not isinstance(model, dict):
                    continue

                model_id = model.get("id", "")
                name = model.get("name", model_id)

                # Check if model supports function calling/tools
                supports_tools = False

                # Check various fields for tool support
                if model.get("function_calling", False):
                    supports_tools = True

                architecture = model.get("architecture", {})
                if isinstance(architecture, dict):
                    if architecture.get("function_calling", False) or architecture.get(
                        "tool_use", False
                    ):
                        supports_tools = True

                capabilities = model.get("capabilities", {})
                if isinstance(capabilities, dict):
                    if capabilities.get("function_calling", False) or capabilities.get(
                        "tool_use", False
                    ):
                        supports_tools = True

                if model.get("supports_function_calling", False) or model.get(
                    "supports_tools", False
                ):
                    supports_tools = True

                supported_parameters = model.get("supported_parameters") or model.get(
                    "supportedParams"
                )
                if isinstance(supported_parameters, list):
                    if any(
                        param.lower() == "tools"
                        for param in supported_parameters
                        if isinstance(param, str)
                    ):
                        supports_tools = True

                # Local servers never advertise tool support — None = unknown,
                # so the picker can show these models anyway (plan 3.2/3.3).
                if not supports_tools and provider_type != "openrouter":
                    supports_tools = None

                provider_name = ""
                if "/" in model_id:
                    provider_name = model_id.split("/")[0]

                models.append(
                    {
                        "id": model_id,
                        "name": name,
                        "provider": provider_name,
                        "supports_tools": supports_tools,
                    }
                )

            models.sort(key=lambda x: (x["provider"], x["id"]))

            return True, models, ""

        except Exception as e:
            logger.error(f"Error fetching models: {e}")
            return False, [], f"Error: {str(e)}"


# Global enhanced client instance
enhanced_openrouter_client = EnhancedOpenRouterClient()
