"""
Optimized API client with connection pooling, compression, and enhanced error handling.

This module provides high-performance HTTP client capabilities for OpenRouter API
with features like connection pooling, request compression, intelligent caching,
and robust error handling with automatic retry mechanisms.
"""

import json
import gzip
import time
import hashlib
import threading
from typing import Dict, Any, Callable, Optional, List, Tuple
from urllib.request import Request, urlopen, HTTPSHandler, build_opener
from urllib.error import HTTPError, URLError
from http.client import HTTPConnection, HTTPSConnection
from collections import OrderedDict
import ssl

from ..utils.logger import logger

# Defined in the addon root __init__ before `from . import api`, so this is
# safe during package import; fallback covers standalone/dev imports.
try:
    from .. import KILN_VERSION
except ImportError:
    KILN_VERSION = "0.3.0"


class ConnectionPool:
    """HTTP connection pool for efficient connection reuse."""

    def __init__(self, max_connections: int = 10, keep_alive_timeout: int = 30):
        self.max_connections = max_connections
        self.keep_alive_timeout = keep_alive_timeout
        self._connections = OrderedDict()
        self._lock = threading.Lock()
        self._connection_counter = 0

    def get_connection(
        self, host: str, port: int = 443, use_ssl: bool = True
    ) -> Optional[HTTPSConnection]:
        """Get a reusable connection from the pool."""
        with self._lock:
            key = f"{host}:{port}:{use_ssl}"

            # Check for existing connections
            if key in self._connections:
                connections = self._connections[key]
                current_time = time.time()

                # Find a healthy connection
                while connections:
                    conn_info = connections.pop(0)
                    conn, created_time = conn_info

                    # Check if connection is still alive and not timed out
                    if (current_time - created_time) < self.keep_alive_timeout:
                        try:
                            # Test connection health with a simple request
                            conn.settimeout(2.0)  # Short timeout for health check
                            conn.request("HEAD", "/")
                            response = conn.getresponse()
                            response.read()  # Consume response

                            if (
                                response.status < 500
                            ):  # Server errors might be temporary
                                conn.settimeout(None)  # Reset timeout
                                return conn
                        except Exception:
                            # Connection is unhealthy, close it and try next
                            try:
                                conn.close()
                            except:
                                pass
                            continue

                    # Connection timed out or unhealthy, close it
                    try:
                        conn.close()
                    except:
                        pass

                # Remove empty connection list
                if not connections:
                    del self._connections[key]

            return None

    def return_connection(
        self, host: str, port: int, use_ssl: bool, connection: HTTPSConnection
    ):
        """Return a connection to the pool for reuse."""
        with self._lock:
            key = f"{host}:{port}:{use_ssl}"
            current_time = time.time()

            if key not in self._connections:
                self._connections[key] = []

            # Add connection to the pool
            self._connections[key].append((connection, current_time))

            # Limit pool size per host
            if len(self._connections[key]) > self.max_connections:
                # Remove oldest connection
                oldest_conn, _ = self._connections[key].pop(0)
                try:
                    oldest_conn.close()
                except:
                    pass

    def close_all(self):
        """Close all connections in the pool."""
        with self._lock:
            for connections in self._connections.values():
                for conn, _ in connections:
                    try:
                        conn.close()
                    except:
                        pass
            self._connections.clear()


class RequestCache:
    """Intelligent request caching with TTL and size management."""

    def __init__(self, max_size: int = 100, default_ttl: int = 300):
        self.max_size = max_size
        self.default_ttl = default_ttl
        self._cache = OrderedDict()
        self._lock = threading.Lock()

    def _generate_key(
        self, method: str, url: str, headers: Dict[str, str], data: bytes
    ) -> str:
        """Generate cache key from request components."""
        key_data = f"{method}:{url}:{json.dumps(headers, sort_keys=True)}:{data}"
        return hashlib.sha256(key_data.encode()).hexdigest()

    def get(
        self, method: str, url: str, headers: Dict[str, str], data: bytes
    ) -> Optional[Dict[str, Any]]:
        """Get cached response if available and not expired."""
        with self._lock:
            key = self._generate_key(method, url, headers, data)

            if key in self._cache:
                entry = self._cache[key]
                current_time = time.time()

                # Check if cache entry is expired
                if current_time < entry["expires_at"]:
                    # Move to end (LRU)
                    self._cache.move_to_end(key)
                    logger.debug(f"Cache hit for {method} {url}")
                    return entry["response"]
                else:
                    # Remove expired entry
                    del self._cache[key]

            return None

    def set(
        self,
        method: str,
        url: str,
        headers: Dict[str, str],
        data: bytes,
        response: Dict[str, Any],
        ttl: Optional[int] = None,
    ):
        """Cache response with TTL."""
        with self._lock:
            key = self._generate_key(method, url, headers, data)
            ttl = ttl or self.default_ttl

            # Remove oldest entries if cache is full
            while len(self._cache) >= self.max_size:
                self._cache.popitem(last=False)

            self._cache[key] = {
                "response": response,
                "expires_at": time.time() + ttl,
                "created_at": time.time(),
            }

            logger.debug(f"Cached response for {method} {url} (TTL: {ttl}s)")

    def clear(self):
        """Clear all cached entries."""
        with self._lock:
            self._cache.clear()


class RetryManager:
    """Automatic retry with exponential backoff and circuit breaker."""

    def __init__(
        self,
        max_retries: int = 3,
        base_delay: float = 1.0,
        max_delay: float = 60.0,
        circuit_breaker_threshold: int = 5,
    ):
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.circuit_breaker_threshold = circuit_breaker_threshold

        self._failure_counts = {}
        self._circuit_breakers = {}
        self._lock = threading.Lock()

    def should_retry(self, error: Exception, url: str) -> bool:
        """Determine if request should be retried based on error type."""
        if isinstance(error, HTTPError):
            # Don't retry client errors (4xx)
            if 400 <= error.code < 500:
                return False
            # Retry server errors (5xx) and rate limits (429)
            return error.code >= 500 or error.code == 429

        if isinstance(error, (URLError, ConnectionError, TimeoutError)):
            return True

        return False

    def get_retry_delay(self, attempt: int, url: str) -> float:
        """Calculate retry delay with exponential backoff and jitter."""
        import random

        # Check circuit breaker
        with self._lock:
            if url in self._circuit_breakers:
                if time.time() < self._circuit_breakers[url]:
                    logger.warning(f"Circuit breaker active for {url}")
                    return -1  # Don't retry

        # Exponential backoff with jitter
        delay = min(self.base_delay * (2**attempt), self.max_delay)
        jitter = random.uniform(0.5, 1.5)
        return delay * jitter

    def record_failure(self, url: str):
        """Record failure for circuit breaker logic."""
        with self._lock:
            self._failure_counts[url] = self._failure_counts.get(url, 0) + 1

            if self._failure_counts[url] >= self.circuit_breaker_threshold:
                # Open circuit breaker for 5 minutes
                self._circuit_breakers[url] = time.time() + 300
                logger.warning(f"Circuit breaker opened for {url}")

    def record_success(self, url: str):
        """Record success to reset failure counters."""
        with self._lock:
            if url in self._failure_counts:
                del self._failure_counts[url]
            if url in self._circuit_breakers:
                del self._circuit_breakers[url]


class OptimizedHTTPClient:
    """Optimized HTTP client with connection pooling, compression, and caching."""

    def __init__(self, max_connections: int = 10, cache_size: int = 100):
        self.connection_pool = ConnectionPool(max_connections)
        self.request_cache = RequestCache(cache_size)
        self.retry_manager = RetryManager()
        self._opener = self._build_opener()

        # Performance metrics
        self._metrics = {
            "requests_total": 0,
            "requests_cached": 0,
            "requests_compressed": 0,
            "connection_reuses": 0,
            "retries_total": 0,
            "errors_total": 0,
        }
        self._metrics_lock = threading.Lock()

    def _build_opener(self) -> object:
        """Build urllib opener with custom HTTPS handler."""

        class PooledHTTPSHandler(HTTPSHandler):
            def __init__(self, connection_pool):
                super().__init__()
                self.connection_pool = connection_pool

            def https_open(self, req):
                return self.do_open(self._make_connection, req)

            def _make_connection(self, host, port=None, *args, **kwargs):
                # Try to get pooled connection first
                conn = self.connection_pool.get_connection(host, port or 443)
                if conn:
                    return conn

                # Create new connection
                return HTTPSConnection(host, port or 443, *args, **kwargs)

        return build_opener(PooledHTTPSHandler(self.connection_pool))

    def _should_compress(self, data: bytes, url: str = "") -> bool:
        """Determine if request data should be compressed.

        Note: Most APIs (including OpenRouter) don't support Content-Encoding on requests,
        so we disable compression by default. Only enable for specific endpoints that support it.
        """
        return False  # Disabled - most APIs don't support compressed request bodies

    def _compress_data(self, data: bytes) -> Tuple[bytes, Dict[str, str]]:
        """Compress data and return compression headers."""
        if not self._should_compress(data):
            return data, {}

        try:
            compressed = gzip.compress(data)
            if (
                len(compressed) < len(data) * 0.9
            ):  # Only use if compression is effective
                with self._metrics_lock:
                    self._metrics["requests_compressed"] += 1
                return compressed, {
                    "Content-Encoding": "gzip",
                    "Content-Length": str(len(compressed)),
                }
        except Exception as e:
            logger.warning(f"Compression failed: {e}")

        return data, {}

    def _update_metrics(self, metric: str, increment: int = 1):
        """Update performance metrics."""
        with self._metrics_lock:
            self._metrics[metric] += increment

    def request(
        self,
        method: str,
        url: str,
        headers: Dict[str, str] = None,
        data: bytes = None,
        use_cache: bool = True,
        timeout: int = 30,
        stream: bool = False,
    ) -> Dict[str, Any]:
        """Make optimized HTTP request with caching, compression, and retry logic.

        Args:
            method: HTTP method
            url: Request URL
            headers: Request headers
            data: Request body data
            use_cache: Whether to use cache
            timeout: Request timeout
            stream: If True, return response object for streaming instead of reading all data
        """

        self._update_metrics("requests_total")

        # Normalize headers
        headers = headers or {}
        headers.setdefault("User-Agent", f"Kiln-Blender-Addon/{KILN_VERSION}")

        # Check cache first (for GET requests, and not streaming)
        if use_cache and method.upper() == "GET" and not stream:
            cached_response = self.request_cache.get(method, url, headers, data or b"")
            if cached_response:
                self._update_metrics("requests_cached")
                logger.debug(f"Cache hit for {method} {url}")
                return cached_response

        # Compress data if applicable
        if data:
            data, compression_headers = self._compress_data(data)
            headers.update(compression_headers)

        # Prepare request
        req = Request(url, data=data, headers=headers, method=method)

        # Attempt request with retry logic
        last_error = None
        for attempt in range(self.retry_manager.max_retries + 1):
            try:
                logger.debug(f"Attempting {method} {url} (attempt {attempt + 1})")

                start_time = time.time()
                response = self._opener.open(req, timeout=timeout)

                # For streaming responses, return the response object immediately
                # (Note: urllib doesn't raise HTTPError for streaming, we check status manually)
                if stream:
                    # Check if response is an error
                    if hasattr(response, "status") and response.status >= 400:
                        # Read error response to get actual error message
                        try:
                            error_data = response.read()
                            error_msg = self._extract_error_message(
                                response.status, error_data
                            )
                            response.close()
                        except:
                            error_msg = f"HTTP Error {response.status}"

                        # For 4xx errors, don't retry
                        if 400 <= response.status < 500:
                            error_msg = f"HTTP Error {response.status}: {error_msg}"
                            logger.error(f"Client error: {error_msg}")
                            return {
                                "success": False,
                                "error": error_msg,
                                "status_code": response.status,
                            }

                    return {
                        "success": True,
                        "status_code": (
                            response.status if hasattr(response, "status") else 200
                        ),
                        "response_obj": response,
                        "response_time": time.time() - start_time,
                    }

                # Read response for non-streaming
                response_data = response.read()
                response_time = time.time() - start_time

                logger.debug(
                    f"Request completed in {response_time:.3f}s, status: {response.status}"
                )

                # Parse JSON response
                try:
                    result = json.loads(response_data.decode("utf-8"))
                except json.JSONDecodeError:
                    result = {"data": response_data.decode("utf-8")}

                # Record success
                self.retry_manager.record_success(url)

                # Build response wrapper
                response_wrapper = {
                    "success": True,
                    "status_code": response.status,
                    "data": result,
                    "response_time": response_time,
                }

                # Cache successful GET responses (cache the full wrapper, not just result)
                if use_cache and method.upper() == "GET" and response.status == 200:
                    self.request_cache.set(
                        method, url, headers, data or b"", response_wrapper
                    )

                return response_wrapper

            except HTTPError as e:
                last_error = e
                self._update_metrics("errors_total")

                # Read error response body from HTTPError
                error_msg = None
                error_body_str = None
                try:
                    error_data = e.read()
                    error_body_str = error_data.decode("utf-8", errors="ignore")
                    # Always log error response body for debugging (use error level so it shows up)
                    logger.error(
                        f"OpenRouter API error response (status {e.code}): {error_body_str[:1000]}"
                    )
                    error_msg = self._extract_error_message(e.code, error_data)
                    logger.error(f"Extracted error message: {error_msg}")
                except Exception as read_error:
                    logger.error(
                        f"Failed to read error response: {read_error}, exception: {type(read_error).__name__}"
                    )
                    error_msg = str(e.reason) if hasattr(e, "reason") else str(e)
                    error_body_str = error_msg

                # For 4xx errors, don't retry - return immediately with detailed error
                if 400 <= e.code < 500:
                    # Use the extracted error message, or fall back to the raw body, or generic message
                    if error_msg and error_msg != "Bad Request (status 400)":
                        final_error = f"HTTP Error {e.code}: {error_msg}"
                    elif error_body_str and len(error_body_str) > 0:
                        final_error = f"HTTP Error {e.code}: {error_body_str[:200]}"
                    else:
                        final_error = f"HTTP Error {e.code}: Bad Request"

                    logger.error(f"Client error (4xx): {final_error}")
                    return {
                        "success": False,
                        "error": final_error,
                        "status_code": e.code,
                    }

                # Check if we should retry
                if (
                    attempt < self.retry_manager.max_retries
                    and self.retry_manager.should_retry(e, url)
                ):
                    delay = self.retry_manager.get_retry_delay(attempt, url)
                    if delay > 0:
                        self._update_metrics("retries_total")
                        logger.warning(
                            f"Request failed (attempt {attempt + 1}), retrying in {delay:.1f}s: {error_msg}"
                        )
                        time.sleep(delay)
                        continue

                # Don't retry or can't retry
                self.retry_manager.record_failure(url)
                break

            except Exception as e:
                last_error = e
                self._update_metrics("errors_total")

                # Check if we should retry
                if (
                    attempt < self.retry_manager.max_retries
                    and self.retry_manager.should_retry(e, url)
                ):
                    delay = self.retry_manager.get_retry_delay(attempt, url)
                    if delay > 0:
                        self._update_metrics("retries_total")
                        logger.warning(
                            f"Request failed (attempt {attempt + 1}), retrying in {delay:.1f}s: {e}"
                        )
                        time.sleep(delay)
                        continue

                # Don't retry or can't retry
                self.retry_manager.record_failure(url)
                break

        # All attempts failed
        error_msg = f"Request failed after {self.retry_manager.max_retries + 1} attempts: {last_error}"
        logger.error(error_msg)

        return {
            "success": False,
            "error": error_msg,
            "status_code": (
                getattr(last_error, "code", None)
                if hasattr(last_error, "code")
                else None
            ),
        }

    def _extract_error_message(self, status_code: int, error_data: bytes) -> str:
        """Extract error message from error response body."""
        try:
            error_json = json.loads(error_data.decode("utf-8"))
            if isinstance(error_json, dict):
                # Try common error message fields
                for field in ["error", "message", "detail", "error_message"]:
                    if field in error_json:
                        error_value = error_json[field]
                        if isinstance(error_value, dict) and "message" in error_value:
                            return error_value["message"]
                        elif isinstance(error_value, str):
                            return error_value
                # Return the whole error object as string if no message field
                return str(error_json)
        except (json.JSONDecodeError, UnicodeDecodeError):
            pass

        # Fallback to status code message
        return (
            error_data.decode("utf-8", errors="ignore")[:200]
            or f"Bad Request (status {status_code})"
        )

    def get_metrics(self) -> Dict[str, Any]:
        """Get performance metrics."""
        with self._metrics_lock:
            return self._metrics.copy()

    def close(self):
        """Close all pooled connections."""
        self.connection_pool.close_all()


# Global optimized client instance
optimized_http_client = OptimizedHTTPClient()
