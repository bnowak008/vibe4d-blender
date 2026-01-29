"""
Thread-safe UI update system for Blender's main thread context.

Provides safe mechanisms for updating UI components from any thread,
with proper synchronization and Blender context validation.
"""

import threading
import asyncio
import bpy
import bpy.app
import bpy.types
from typing import Any, Callable, Optional, Dict, List, Union
from collections import deque
import time
import weakref

from ...utils.async_compat import run_in_main_thread, is_main_thread, task_manager
from ...utils.logger import get_logger

logger = get_logger(__name__)


class ThreadSafeUIUpdater:
    """Manages thread-safe UI updates for Blender context."""
    
    def __init__(self):
        self._update_queue: deque = deque()
        self._queue_lock = threading.Lock()
        self._is_processing = False
        self._update_callbacks: Dict[str, List[Callable]] = {}
        self._component_registry: Dict[str, weakref.ref] = {}
        self._update_batch_size = 10  # Process updates in batches
        self._update_interval = 0.016  # ~60 FPS max update rate
        self._last_update_time = 0.0
        
        # Blender context validation
        self._context_validators = {
            'scene': self._validate_scene_context,
            'area': self._validate_area_context,
            'region': self._validate_region_context,
            'window': self._validate_window_context
        }
        
        logger.info("ThreadSafeUIUpdater initialized")
    
    def register_component(self, component_id: str, component_ref):
        """Register UI component for thread-safe updates."""
        self._component_registry[component_id] = weakref.ref(component_ref, 
                                                           self._on_component_destroyed)
        logger.debug(f"Registered component: {component_id}")
    
    def unregister_component(self, component_id: str):
        """Unregister UI component."""
        if component_id in self._component_registry:
            del self._component_registry[component_id]
            logger.debug(f"Unregistered component: {component_id}")
    
    def _on_component_destroyed(self, weakref_obj):
        """Callback when component is garbage collected."""
        # Clean up any pending updates for destroyed component
        with self._queue_lock:
            self._update_queue = deque(
                update for update in self._update_queue 
                if update.get('component_id') != weakref_obj
            )
    
    def queue_update(self, update_func: Callable, component_id: Optional[str] = None,
                    priority: int = 0, context_type: str = 'scene') -> str:
        """
        Queue UI update for execution in main thread.
        
        Args:
            update_func: Function to execute in main thread
            component_id: Optional component identifier
            priority: Update priority (higher = more important)
            context_type: Blender context type required
            
        Returns:
            Update ID for tracking
        """
        update_id = f"update_{threading.current_thread().ident}_{time.time()}"
        
        update_info = {
            'id': update_id,
            'func': update_func,
            'component_id': component_id,
            'priority': priority,
            'context_type': context_type,
            'timestamp': time.time(),
            'attempts': 0
        }
        
        with self._queue_lock:
            # Insert based on priority (higher priority first)
            if priority > 0:
                # Find insertion point for priority
                for i, existing_update in enumerate(self._update_queue):
                    if existing_update['priority'] < priority:
                        self._update_queue.insert(i, update_info)
                        break
                else:
                    self._update_queue.append(update_info)
            else:
                self._update_queue.append(update_info)
        
        # Schedule processing if not already running
        self._schedule_processing()
        
        logger.debug(f"Queued UI update: {update_id} (priority: {priority})")
        return update_id
    
    def queue_component_update(self, component_id: str, update_type: str, 
                             update_data: Dict[str, Any], priority: int = 0):
        """
        Queue component-specific update.
        
        Args:
            component_id: Component identifier
            update_type: Type of update (e.g., 'state_change', 'render', 'layout')
            update_data: Update data/parameters
            priority: Update priority
        """
        def update_func():
            component_ref = self._component_registry.get(component_id)
            if component_ref:
                component = component_ref()
                if component and hasattr(component, 'handle_update'):
                    component.handle_update(update_type, update_data)
                    return True
            return False
        
        return self.queue_update(update_func, component_id, priority)
    
    def _schedule_processing(self):
        """Schedule UI update processing in main thread."""
        if not self._is_processing and bpy.app.timers.is_registered(self._process_updates):
            # Timer already registered, will process soon
            return
        
        # Register timer for main thread processing
        bpy.app.timers.register(
            self._process_updates,
            first_interval=self._update_interval,
            persistent=False
        )
    
    def _process_updates(self) -> Optional[float]:
        """
        Process queued updates in main thread.
        
        Returns:
            Next timer interval if more updates pending, None to stop
        """
        if self._is_processing:
            return None  # Already processing
        
        current_time = time.time()
        
        # Rate limiting
        if current_time - self._last_update_time < self._update_interval:
            return self._update_interval  # Check again soon
        
        self._is_processing = True
        self._last_update_time = current_time
        
        try:
            with self._queue_lock:
                if not self._update_queue:
                    self._is_processing = False
                    return None  # No more updates
                
                # Get batch of updates
                batch = []
                for _ in range(min(self._update_batch_size, len(self._update_queue))):
                    if self._update_queue:
                        batch.append(self._update_queue.popleft())
            
            # Process batch
            failed_updates = []
            
            for update_info in batch:
                try:
                    # Validate context before executing
                    if not self._validate_context(update_info['context_type']):
                        update_info['attempts'] += 1
                        if update_info['attempts'] < 3:  # Retry limit
                            failed_updates.append(update_info)
                        else:
                            logger.warning(f"Update {update_info['id']} failed context validation after 3 attempts")
                        continue
                    
                    # Execute update
                    result = update_info['func']()
                    
                    # Notify callbacks
                    self._notify_callbacks(update_info['id'], True, result)
                    
                    logger.debug(f"UI update completed: {update_info['id']}")
                    
                except Exception as e:
                    logger.error(f"UI update failed: {update_info['id']} - {e}")
                    
                    # Retry failed updates
                    update_info['attempts'] += 1
                    if update_info['attempts'] < 3:
                        failed_updates.append(update_info)
                    
                    # Notify callbacks of failure
                    self._notify_callbacks(update_info['id'], False, str(e))
            
            # Re-queue failed updates
            if failed_updates:
                with self._queue_lock:
                    # Insert at front with higher priority
                    for failed_update in reversed(failed_updates):
                        failed_update['priority'] += 1  # Increase priority
                        self._update_queue.appendleft(failed_update)
            
            # Check if more updates pending
            with self._queue_lock:
                has_more = len(self._update_queue) > 0
            
            if has_more:
                return self._update_interval  # Continue processing
            else:
                return None  # Stop timer
        
        finally:
            self._is_processing = False
    
    def _validate_context(self, context_type: str) -> bool:
        """Validate Blender context is available and valid."""
        try:
            validator = self._context_validators.get(context_type)
            if validator:
                return validator()
            return True  # No specific validation required
        except Exception as e:
            logger.error(f"Context validation failed for {context_type}: {e}")
            return False
    
    def _validate_scene_context(self) -> bool:
        """Validate scene context."""
        try:
            return hasattr(bpy.context, 'scene') and bpy.context.scene is not None
        except:
            return False
    
    def _validate_area_context(self) -> bool:
        """Validate area context."""
        try:
            return hasattr(bpy.context, 'area') and bpy.context.area is not None
        except:
            return False
    
    def _validate_region_context(self) -> bool:
        """Validate region context."""
        try:
            return hasattr(bpy.context, 'region') and bpy.context.region is not None
        except:
            return False
    
    def _validate_window_context(self) -> bool:
        """Validate window context."""
        try:
            return hasattr(bpy.context, 'window') and bpy.context.window is not None
        except:
            return False
    
    def add_update_callback(self, update_id: str, callback: Callable):
        """Add callback for update completion."""
        if update_id not in self._update_callbacks:
            self._update_callbacks[update_id] = []
        self._update_callbacks[update_id].append(callback)
    
    def _notify_callbacks(self, update_id: str, success: bool, result: Any):
        """Notify callbacks of update completion."""
        callbacks = self._update_callbacks.get(update_id, [])
        for callback in callbacks:
            try:
                callback(success, result)
            except Exception as e:
                logger.error(f"Update callback failed: {e}")
        
        # Clean up callbacks
        if update_id in self._update_callbacks:
            del self._update_callbacks[update_id]
    
    def get_queue_stats(self) -> Dict[str, Any]:
        """Get queue statistics."""
        with self._queue_lock:
            return {
                'queued_updates': len(self._update_queue),
                'registered_components': len(self._component_registry),
                'is_processing': self._is_processing,
                'last_update_time': self._last_update_time
            }
    
    def clear_queue(self):
        """Clear all pending updates."""
        with self._queue_lock:
            self._update_queue.clear()
        logger.info("UI update queue cleared")
    
    def cleanup(self):
        """Cleanup resources."""
        self.clear_queue()
        self._component_registry.clear()
        self._update_callbacks.clear()
        logger.info("ThreadSafeUIUpdater cleaned up")


# Global UI updater instance
ui_updater = ThreadSafeUIUpdater()


class ThreadSafeComponent:
    """Base class for thread-safe UI components."""
    
    def __init__(self, component_id: str):
        self.component_id = component_id
        self._state_lock = threading.Lock()
        self._update_queue = deque()
        self._pending_updates = {}
        
        # Register with UI updater
        ui_updater.register_component(component_id, self)
        
        logger.debug(f"ThreadSafeComponent initialized: {component_id}")
    
    def __del__(self):
        """Cleanup component registration."""
        ui_updater.unregister_component(self.component_id)
    
    def handle_update(self, update_type: str, update_data: Dict[str, Any]) -> bool:
        """
        Handle component update in main thread.
        
        Args:
            update_type: Type of update
            update_data: Update parameters
            
        Returns:
            True if update handled successfully
        """
        try:
            # Validate update can be processed
            if not self._can_process_update(update_type, update_data):
                return False
            
            # Process update based on type
            if update_type == 'state_change':
                return self._handle_state_change(update_data)
            elif update_type == 'render':
                return self._handle_render_update(update_data)
            elif update_type == 'layout':
                return self._handle_layout_update(update_data)
            else:
                return self._handle_custom_update(update_type, update_data)
        
        except Exception as e:
            logger.error(f"Component update failed: {self.component_id} - {e}")
            return False
    
    def _can_process_update(self, update_type: str, update_data: Dict[str, Any]) -> bool:
        """Check if update can be processed."""
        # Override in subclasses for specific validation
        return True
    
    def _handle_state_change(self, update_data: Dict[str, Any]) -> bool:
        """Handle state change update."""
        # Override in subclasses
        logger.debug(f"State change update: {update_data}")
        return True
    
    def _handle_render_update(self, update_data: Dict[str, Any]) -> bool:
        """Handle render update."""
        # Override in subclasses
        logger.debug(f"Render update: {update_data}")
        return True
    
    def _handle_layout_update(self, update_data: Dict[str, Any]) -> bool:
        """Handle layout update."""
        # Override in subclasses
        logger.debug(f"Layout update: {update_data}")
        return True
    
    def _handle_custom_update(self, update_type: str, update_data: Dict[str, Any]) -> bool:
        """Handle custom update types."""
        # Override in subclasses
        logger.debug(f"Custom update: {update_type} - {update_data}")
        return True
    
    def queue_state_change(self, new_state: Dict[str, Any], priority: int = 0):
        """Queue state change update."""
        return ui_updater.queue_component_update(
            self.component_id, 'state_change', new_state, priority
        )
    
    def queue_render_update(self, render_data: Dict[str, Any], priority: int = 1):
        """Queue render update."""
        return ui_updater.queue_component_update(
            self.component_id, 'render', render_data, priority
        )
    
    def queue_layout_update(self, layout_data: Dict[str, Any], priority: int = 0):
        """Queue layout update."""
        return ui_updater.queue_component_update(
            self.component_id, 'layout', layout_data, priority
        )
    
    def get_state(self) -> Dict[str, Any]:
        """Get current component state."""
        with self._state_lock:
            # Override in subclasses to return actual state
            return {'component_id': self.component_id}
    
    def set_state(self, new_state: Dict[str, Any]):
        """Set component state."""
        with self._state_lock:
            # Override in subclasses to handle state changes
            pass


class AsyncUIUpdate:
    """Context manager for batched UI updates."""
    
    def __init__(self, component_id: str, priority: int = 0):
        self.component_id = component_id
        self.priority = priority
        self.updates = []
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        if not exc_type:  # Only apply updates if no exception
            self.apply_updates()
    
    def add_state_change(self, state_data: Dict[str, Any]):
        """Add state change to batch."""
        self.updates.append(('state_change', state_data))
    
    def add_render_update(self, render_data: Dict[str, Any]):
        """Add render update to batch."""
        self.updates.append(('render', render_data))
    
    def add_layout_update(self, layout_data: Dict[str, Any]):
        """Add layout update to batch."""
        self.updates.append(('layout', layout_data))
    
    def apply_updates(self):
        """Apply all batched updates."""
        for update_type, update_data in self.updates:
            ui_updater.queue_component_update(
                self.component_id, update_type, update_data, self.priority
            )


def cleanup_thread_safe_ui():
    """Cleanup all thread-safe UI resources."""
    ui_updater.cleanup()
    logger.info("Thread-safe UI system cleaned up")


# Convenience functions for common operations
def queue_ui_update(update_func: Callable, component_id: Optional[str] = None,
                   priority: int = 0, context_type: str = 'scene') -> str:
    """Queue UI update for main thread execution."""
    return ui_updater.queue_update(update_func, component_id, priority, context_type)


def queue_component_update(component_id: str, update_type: str,
                         update_data: Dict[str, Any], priority: int = 0):
    """Queue component-specific update."""
    return ui_updater.queue_component_update(component_id, update_type, update_data, priority)


def register_thread_safe_component(component_id: str, component_ref):
    """Register component for thread-safe updates."""
    ui_updater.register_component(component_id, component_ref)


def get_ui_queue_stats() -> Dict[str, Any]:
    """Get UI update queue statistics."""
    return ui_updater.get_queue_stats()
