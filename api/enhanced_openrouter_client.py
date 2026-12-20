"""OpenAI-compatible provider discovery and Blender turn dispatch."""

import json
import queue
import threading
from typing import Dict, Any, Optional

from .optimized_client import optimized_http_client
from .turn import Turn
from ..utils.logger import logger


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

    # Pause interval. Turn also enforces a separate cumulative call cap.
    MAX_TOOL_ROUNDS = 48

    def __init__(
        self,
        enable_compression: bool = True,
        enable_caching: bool = True,
        connection_pool_size: int = 10,
        cache_size: int = 100,
    ):
        self._active = None
        self.timeout = None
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
            "argument_recoveries": 0,
        }
        self._metrics_lock = threading.Lock()

    def _get_provider_config(self) -> Dict[str, Any]:
        from ..utils.storage import config_storage

        return config_storage.load_provider_config()

    def _resolve_base_url(self, provider: Optional[Dict[str, Any]] = None) -> str:
        """Resolve the OpenAI-compatible base URL from the provider config."""
        provider = provider or self._get_provider_config()
        base = (provider.get("base_url") or "").strip().rstrip("/")
        if not base:
            raise ValueError("Provider URL missing")
        return base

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
            else (provider.get("api_key") or "")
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
        return self._active is None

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
        request_data,
        on_progress=None,
        on_complete=None,
        on_error=None,
        on_review=None,
        on_activity=None,
        on_reasoning=None,
        on_pause=None,
    ):
        """Own one turn until its terminal event or explicit cancellation."""
        import bpy

        if self._active is not None:
            return False
        provider = self._get_provider_config()
        if provider["type"] == "openrouter" and not provider["api_key"]:
            raise ValueError("OpenRouter API key missing")
        turn = Turn(request_data, provider)
        from ..engine.refinement import BestFrame

        best = BestFrame()
        scene = bpy.context.scene
        chat = getattr(scene, "kiln_current_chat_id", "")
        response = StreamingResponse()
        self._active = turn
        reviewed_details = None
        reviewing = None
        job = None
        paused = None
        round_limit = self.MAX_TOOL_ROUNDS

        def pause_before_round(text, calls):
            nonlocal paused
            token = paused = object()

            def resume():
                nonlocal paused, round_limit
                if self._active is turn and paused is token:
                    paused = None
                    round_limit += self.MAX_TOOL_ROUNDS
                    # The next tick checks the scene and chat again before dispatch.
                    turn.emit("tools", (text, calls))

            on_pause(turn.rounds, resume)

        def request_review(key, details):
            nonlocal reviewing, reviewed_details
            if on_review is None:
                raise ValueError("This action needs approval in Kiln chat.")
            _, name, raw = key
            args = json.loads(raw)
            if name == "execute":
                from ..engine.script_guard import script_guard

                title = "Review Python"
                content = script_guard.extract_python_code(args["code"])
                if not content.strip():
                    raise ValueError("Empty Python request")
                if turn.python_reason:
                    content = f"# Model request: {turn.python_reason}\n\n{content}"
            else:
                from ..engine.registry import REGISTRY

                title = REGISTRY[name].review
                if name == "render_still" and details.get("send_preview_to"):
                    title = "Render and share preview?"
                content = json.dumps(details, indent=2, ensure_ascii=False)
            reviewed_details = details
            reviewing = key

            def decide(approved):
                nonlocal reviewing
                if self._active is not turn or reviewing != key:
                    return
                reviewing = None
                if approved:
                    turn.approved = key
                else:
                    turn.cancel()
                    finish("Request declined. Remaining steps stopped.")

            on_review(title, content, decide)

        def finish(error=None):
            if self._active is not turn:
                return
            self._active = None
            response.is_complete = True
            response.success = error is None
            response.error = error
            if error:
                if on_error:
                    on_error(error)
            elif on_complete:
                on_complete(response)

        def progress(status=None, call=None):
            response.current_tool_status = status
            response.tool_call_started = status == "started"
            response.current_tool_skipped = (
                turn.batch_failed and response.tool_call_started
            )
            response.tool_call_completed = status == "completed"
            if call:
                response.current_tool_name = call["function"]["name"]
                response.current_tool_call_id = call["id"]
                response.current_tool_arguments = call["function"]["arguments"]
            if on_progress:
                on_progress(response)

        def launch():
            if on_activity:
                on_activity("connecting")
            threading.Thread(
                target=turn.read, args=(self._open_response,), daemon=True
            ).start()

        def share_target():
            if not turn.refine or turn.preview_count >= turn.preview_limit:
                return None
            current = self._get_provider_config()
            if (
                current.get("render_review_target") != turn.review_target
                or current.get("type") != "openai_compat"
            ):
                turn.refine = False
                return None
            return turn.review_target

        def tick():
            nonlocal job
            if self._active is not turn:
                return None
            try:
                if (
                    bpy.context.scene != scene
                    or getattr(scene, "kiln_current_chat_id", "") != chat
                ):
                    turn.cancel()
                    finish("Scene or chat changed. Generation stopped.")
                    return None
                if paused is not None:
                    return 0.1
                if turn.pending:
                    from ..engine.tools import tools_manager

                    if reviewing:
                        return 0.1
                    key = turn.review_key(turn.pending[0])
                    preflight_error = None
                    if job is not None:
                        if not job.ready:
                            return 0.1
                    elif key:
                        from ..engine.scene_ops import review_details
                        from ..engine.build_tools import validate, TOOLS

                        try:
                            _, name, raw = key
                            args = json.loads(raw)
                            if not isinstance(args, dict):
                                raise ValueError("Expected an object of arguments")
                            if name in TOOLS:
                                validate(name, args, bpy.context)
                            if name == "reference_mesh":
                                from ..engine.reference_mesh import review, MeshJob

                                details, uri = review(request_data, args)
                            elif name == "render_still":
                                from ..engine.still_job import describe, StillJob

                                automatic = key[0] == turn.preview_id
                                share = share_target()
                                if automatic and not share:
                                    raise ValueError("Camera review has been disabled")
                                details = describe(bpy.context, args, automatic, share)
                                if automatic:
                                    details.update(
                                        samples=turn.samples,
                                        angle=(
                                            turn.preview_angle()
                                            if turn.framed_subject
                                            else 0
                                        ),
                                        quality=turn.quality,
                                    )
                                    if details["angle"]:
                                        from ..engine.still_job import orbit_pose

                                        details["orbit"] = orbit_pose(
                                            bpy.context,
                                            turn.framed_subject,
                                            details["angle"],
                                        )
                            else:
                                details = review_details(name, args, bpy.context)
                        except (ValueError, TypeError, OSError, KeyError) as exc:
                            preflight_error = str(exc)
                        else:
                            if turn.approved != key or details != reviewed_details:
                                turn.approved = None
                                request_review(key, details)
                                return 0.05
                            if (
                                name == "reference_mesh"
                                and (name, json.dumps(args, sort_keys=True))
                                not in turn.failed_calls
                            ):
                                try:
                                    job = MeshJob(uri, args)
                                    if on_activity:
                                        on_activity("reconstructing")
                                    return 0.05
                                except Exception as exc:
                                    job = None
                                    preflight_error = str(exc)
                            if (
                                name == "render_still"
                                and (name, json.dumps(args, sort_keys=True))
                                not in turn.failed_calls
                            ):
                                try:
                                    from ..engine.still_job import projected_bounds, BOX_KEY

                                    job = StillJob(scene, details)
                                    job.start()
                                    if share:
                                        boxes = projected_bounds(
                                            bpy.context, turn.framed_subject
                                        )
                                        if boxes:
                                            job.info[BOX_KEY] = boxes
                                            for lamp in scene.objects:
                                                host = lamp.get("kiln_studio_target")
                                                base = lamp.get("kiln_base_watts")
                                                if lamp.type == "LIGHT" and base and getattr(host, "name", None) in boxes:
                                                    job.info["studio"] = dict(target=host.name, power_ratio=round(lamp.data.energy / base, 3))
                                                    break
                                    if on_activity:
                                        on_activity("rendering")
                                    return 0.1
                                except Exception as exc:
                                    job = None
                                    preflight_error = str(exc)

                    def dispatch(name, args):
                        if name == "render_still":
                            if job is None:
                                raise ValueError("Render requires a reviewed job")
                            share = bool(
                                job.info.get("send_preview_to") and share_target()
                            )
                            info, uri = job.collect(share)
                            if uri:
                                automatic = call["id"] == turn.preview_id
                                if (
                                    automatic
                                    and not info.get("angle")
                                    and turn.framed_subject
                                ):
                                    try:
                                        info["framing"] = best.record(
                                            bpy.context, turn.framed_subject
                                        )
                                    except (
                                        RuntimeError,
                                        ValueError,
                                        ReferenceError,
                                    ) as exc:
                                        info["checkpoint_error"] = str(exc)
                                turn.attach_render(uri, automatic, info.get("angle", 0))
                            return True, info
                        from ..engine.assets import project

                        title = str(
                            args.get("name") or args.get("target") or "Scene assets"
                        )[:42]
                        with project(chat, title, revising=turn.preview_count > 0):
                            if name == "reference_mesh":
                                if job is None:
                                    raise ValueError("No approved image job")
                                with job.stage():
                                    return tools_manager.handle_tool_call(
                                        name, args, bpy.context
                                    )
                            return tools_manager.handle_tool_call(
                                name, args, bpy.context
                            )

                    call = turn.pending.pop(0)
                    success, body = turn.execute(
                        call,
                        dispatch,
                        preflight_error=preflight_error,
                    )
                    job = None
                    if turn.recovered_arguments:
                        self._update_metrics(
                            "argument_recoveries", turn.recovered_arguments
                        )
                        turn.recovered_arguments = 0
                    response.current_tool_success = success
                    response.current_tool_result = body
                    self._update_metrics("tool_calls_executed", 1)
                    progress("completed", call)
                    preview = (
                        turn.queue_preview(round_limit)
                        if not turn.stop_reason and turn.preview_due and share_target()
                        else None
                    )
                    if preview:
                        response.tool_calls.append(preview)
                    if turn.pending:
                        progress("started", turn.pending[0])
                    elif turn.stop_reason:
                        finish(turn.stop_reason)
                        return None
                    elif self._active is turn:
                        turn.prepare_continuation()
                        launch()
                    return 0.02

                # A tool start gets its own frame
                # before execution so Stop can still invalidate the action.
                chunks = []
                reasoning = []
                event = None
                for _ in range(256):
                    try:
                        kind, value = turn.events.get_nowait()
                    except queue.Empty:
                        break
                    if kind == "reasoning":
                        reasoning.append(value)
                        continue
                    if kind == "activity":
                        if on_activity:
                            on_activity(value)
                        continue
                    if kind != "text":
                        event = kind, value
                        break
                    if not chunks and on_activity:
                        on_activity("text")
                    chunks.append(value)
                if reasoning and on_reasoning:
                    on_reasoning("".join(reasoning))
                if chunks:
                    if response.tool_call_completed and response.output_content:
                        response.output_content += "\n\n"
                    response.output_content += "".join(chunks)
                    progress()
                if event:
                    kind, value = event
                    if kind == "error":
                        finish(value)
                        return None
                    self._update_metrics("requests_successful", 1)
                    if kind == "done":
                        finish()
                        return None
                    text, calls = value
                    if (
                        turn.rounds >= round_limit
                        and on_pause
                        and len(turn.ids) + len(calls) <= turn.call_limit
                    ):
                        pause_before_round(text, calls)
                        return 0.1
                    turn.begin_tools(text, calls, round_limit)
                    response.tool_calls.extend(calls)
                    progress("started", calls[0])
                return 0.025
            except Exception as exc:
                turn.cancel()
                finish(str(exc))
                return None

        try:
            bpy.app.timers.register(tick, first_interval=0.01, persistent=True)
            launch()
            return True
        except Exception:
            self.close()
            raise

    def _open_response(self, turn):
        self._update_metrics("requests_total", 1)
        provider = turn.provider
        result = optimized_http_client.request(
            method="POST",
            url=self._resolve_base_url(provider) + "/chat/completions",
            headers=self._build_headers(
                provider, api_key_override=provider.get("api_key") or ""
            ),
            data=json.dumps(turn.request, allow_nan=False).encode(),
            use_cache=False,
            timeout=self._resolve_timeout(provider),
            stream=True,
        )
        if not result["success"]:
            self._update_metrics("requests_failed", 1)
            raise RuntimeError(result.get("error") or "Model request failed")
        return result["response_obj"]

    def close(self):
        turn, self._active = self._active, None
        if turn is not None:
            turn.cancel()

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
                "argument_recoveries": 0,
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

    def validate_api_key(self, api_key=None, *, provider=None):
        ok, models, error = self.fetch_models(api_key, provider=provider)
        if ok and not models:
            return False, "Connected, but no models loaded"
        return ok, error

    def fetch_models(
        self, api_key: Optional[str] = None, *, provider=None
    ) -> tuple[bool, list, str]:
        """Fetch available models from the resolved provider's /models endpoint.

        Works for OpenRouter and any OpenAI-compatible server (Ollama, LM
        Studio, llama.cpp, vLLM). Local servers do not advertise tool support,
        so openai_compat models get supports_tools=None ("unknown") unless a
        field explicitly enables it — the picker must still show them.
        """
        try:
            provider = provider or self._get_provider_config()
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
                "GET", url, headers=headers, use_cache=False, timeout=probe_timeout
            )

            if not result["success"]:
                status = result.get("status_code")
                if status in (401, 403):
                    return False, [], "API key required or rejected"
                if status == 404:
                    return (
                        False,
                        [],
                        "Models endpoint missing. Check /v1 or enter a model ID.",
                    )
                return False, [], result.get("error") or "Server unavailable"

            # Parse models from response
            data = result["data"]
            models = []

            if isinstance(data, dict) and "data" in data:
                model_list = data["data"]
            elif isinstance(data, list):
                model_list = data
            else:
                return False, [], "Unexpected response format"

            if not isinstance(model_list, list):
                return False, [], "Invalid model list. Check the base URL."
            for model in model_list:
                if not isinstance(model, dict):
                    continue

                model_id = model.get("id", "")
                if not isinstance(model_id, str) or not model_id.strip():
                    continue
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

                # Missing metadata is common on local servers.
                if not supports_tools and not isinstance(supported_parameters, list):
                    if not any(
                        model.get(k) is False
                        for k in (
                            "supports_tools",
                            "function_calling",
                            "supports_function_calling",
                        )
                    ):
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
