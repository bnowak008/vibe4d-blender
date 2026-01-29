"""
Async compatibility layer for Blender Python environment.

Provides async/await support and thread-safe operations for Blender context access.
"""

import asyncio
import threading
import functools
import bpy
import bpy.app
from typing import Any, Callable, Optional, Union, Awaitable
from concurrent.futures import ThreadPoolExecutor
import logging

logger = logging.getLogger(__name__)

# Global async loop management
_async_loop: Optional[asyncio.AbstractEventLoop] = None
_loop_thread: Optional[threading.Thread] = None
_executor: Optional[ThreadPoolExecutor] = None

# Blender main thread reference
_main_thread_id: Optional[int] = None


def init_async_system():
    """Initialize the async compatibility system."""
    global _async_loop, _loop_thread, _executor, _main_thread_id
    
    if _async_loop is not None:
        return  # Already initialized
    
    _main_thread_id = threading.get_ident()
    _executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="vibe4d_async")
    
    # Create new event loop for async operations
    _async_loop = asyncio.new_event_loop()
    
    # Start background thread for async loop
    def run_loop():
        asyncio.set_event_loop(_async_loop)
        _async_loop.run_forever()
    
    _loop_thread = threading.Thread(target=run_loop, daemon=True, name="vibe4d_async_loop")
    _loop_thread.start()
    
    logger.info("Async compatibility system initialized")


def shutdown_async_system():
    """Shutdown the async compatibility system."""
    global _async_loop, _loop_thread, _executor
    
    if _async_loop is None:
        return
    
    # Stop the async loop
    _async_loop.call_soon_threadsafe(_async_loop.stop)
    
    # Wait for thread to finish
    if _loop_thread and _loop_thread.is_alive():
        _loop_thread.join(timeout=5.0)
    
    # Shutdown executor
    if _executor:
        _executor.shutdown(wait=True, timeout=10.0)
    
    _async_loop = None
    _loop_thread = None
    _executor = None
    
    logger.info("Async compatibility system shutdown")


def is_main_thread() -> bool:
    """Check if current thread is Blender's main thread."""
    return threading.get_ident() == _main_thread_id


def run_in_main_thread(func: Callable, *args, **kwargs) -> Awaitable[Any]:
    """
    Run function in Blender's main thread.
    
    Args:
        func: Function to execute
        *args: Positional arguments
        **kwargs: Keyword arguments
        
    Returns:
        Awaitable result of the function
    """
    if is_main_thread():
        # Already in main thread, execute directly
        try:
            result = func(*args, **kwargs)
            return asyncio.coroutine(lambda: result)()
        except Exception as e:
            future = asyncio.Future()
            future.set_exception(e)
            return future
    
    # Schedule in main thread using Blender's timer system
    future = asyncio.Future()
    
    def wrapper():
        try:
            result = func(*args, **kwargs)
            if _async_loop and not _async_loop.is_closed():
                _async_loop.call_soon_threadsafe(future.set_result, result)
        except Exception as e:
            if _async_loop and not _async_loop.is_closed():
                _async_loop.call_soon_threadsafe(future.set_exception, e)
        return None  # Timer should not repeat
    
    # Schedule timer in main thread
    bpy.app.timers.register(wrapper, first_interval=0.001, persistent=False)
    
    return future


def run_async(coro: Awaitable) -> Any:
    """
    Run async coroutine in the background thread.
    
    Args:
        coro: Coroutine to run
        
    Returns:
        Task handle for the coroutine
    """
    if _async_loop is None or _async_loop.is_closed():
        logger.error("Async loop not available")
        return None
    
    return asyncio.run_coroutine_threadsafe(coro, _async_loop)


def await_in_main(coro: Awaitable, timeout: Optional[float] = None) -> Any:
    """
    Await async coroutine result in main thread context.
    
    Args:
        coro: Coroutine to await
        timeout: Optional timeout in seconds
        
    Returns:
        Result of the coroutine
    """
    if _async_loop is None or _async_loop.is_closed():
        raise RuntimeError("Async system not initialized")
    
    future = asyncio.run_coroutine_threadsafe(coro, _async_loop)
    
    # Use polling approach to avoid blocking main thread
    start_time = asyncio.get_event_loop().time() if timeout else None
    
    while not future.done():
        if timeout and (asyncio.get_event_loop().time() - start_time) > timeout:
            future.cancel()
            raise TimeoutError(f"Operation timed out after {timeout} seconds")
        
        # Process Blender events
        if hasattr(bpy.context, 'window_manager'):
            bpy.context.window_manager.progress_update(0)  # Keep UI responsive
        
        # Small delay to prevent busy waiting
        import time
        time.sleep(0.001)
    
    return future.result()


def async_callback(func: Callable) -> Callable:
    """
    Decorator to make function async-compatible.
    
    Args:
        func: Function to make async-compatible
        
    Returns:
        Async-compatible function
    """
    @functools.wraps(func)
    async def wrapper(*args, **kwargs):
        if asyncio.iscoroutinefunction(func):
            return await func(*args, **kwargs)
        else:
            # Run sync function in executor
            if _executor is None:
                raise RuntimeError("Async system not initialized")
            
            loop = asyncio.get_event_loop()
            return await loop.run_in_executor(_executor, func, *args, **kwargs)
    
    return wrapper


class AsyncBlenderContext:
    """Thread-safe Blender context access wrapper."""
    
    @staticmethod
    async def get_scene():
        """Get current scene in thread-safe manner."""
        return await run_in_main_thread(lambda: bpy.context.scene)
    
    @staticmethod
    async def get_selected_objects():
        """Get selected objects in thread-safe manner."""
        return await run_in_main_thread(lambda: bpy.context.selected_objects)
    
    @staticmethod
    async def get_active_object():
        """Get active object in thread-safe manner."""
        return await run_in_main_thread(lambda: bpy.context.active_object)
    
    @staticmethod
    async def execute_operator(operator_id: str, **kwargs) -> dict:
        """Execute Blender operator in main thread."""
        def execute():
            try:
                result = bpy.ops.__getattribute__(operator_id)(**kwargs)
                return {"success": True, "result": result}
            except Exception as e:
                return {"success": False, "error": str(e)}
        
        return await run_in_main_thread(execute)


class AsyncTaskManager:
    """Manager for async tasks with proper lifecycle management."""
    
    def __init__(self):
        self._tasks: dict[str, asyncio.Task] = {}
        self._lock = threading.Lock()
    
    def create_task(self, coro: Awaitable, task_id: str) -> asyncio.Task:
        """Create and track async task."""
        if _async_loop is None or _async_loop.is_closed():
            raise RuntimeError("Async system not initialized")
        
        task = asyncio.run_coroutine_threadsafe(coro, _async_loop)
        
        with self._lock:
            self._tasks[task_id] = task
        
        # Add cleanup callback
        def cleanup(future):
            with self._lock:
                self._tasks.pop(task_id, None)
        
        task.add_done_callback(cleanup)
        
        return task
    
    def cancel_task(self, task_id: str) -> bool:
        """Cancel specific task."""
        with self._lock:
            task = self._tasks.get(task_id)
            if task and not task.done():
                task.cancel()
                return True
        return False
    
    def cancel_all(self):
        """Cancel all tracked tasks."""
        with self._lock:
            for task in self._tasks.values():
                if not task.done():
                    task.cancel()
            self._tasks.clear()
    
    def get_active_tasks(self) -> list[str]:
        """Get list of active task IDs."""
        with self._lock:
            return [task_id for task_id, task in self._tasks.items() 
                   if not task.done()]


# Global task manager instance
task_manager = AsyncTaskManager()


def cleanup_async_resources():
    """Cleanup all async resources."""
    # Cancel all active tasks
    task_manager.cancel_all()
    
    # Shutdown async system
    shutdown_async_system()


# Initialize on module import
init_async_system()
