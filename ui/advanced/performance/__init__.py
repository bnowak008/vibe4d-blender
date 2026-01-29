"""
Performance optimization system for Vibe4D UI.
Provides intelligent redraw, component caching, and frame rate limiting.
"""

import time
import logging
from typing import Dict, List, Any, Optional, Callable
from dataclasses import dataclass
from collections import deque

logger = logging.getLogger(__name__)


@dataclass
class DirtyRegion:
    """Represents a rectangular region that needs redrawing."""
    x: int
    y: int
    width: int
    height: int
    priority: int = 1  # Higher priority = more important to redraw
    
    def intersects(self, other: 'DirtyRegion') -> bool:
        """Check if this region intersects with another region."""
        return not (self.x + self.width < other.x or 
                   other.x + other.width < self.x or 
                   self.y + self.height < other.y or 
                   other.y + other.height < self.y)
    
    def merge(self, other: 'DirtyRegion') -> 'DirtyRegion':
        """Merge this region with another region."""
        min_x = min(self.x, other.x)
        min_y = min(self.y, other.y)
        max_x = max(self.x + self.width, other.x + other.width)
        max_y = max(self.y + self.height, other.y + other.height)
        
        return DirtyRegion(
            x=min_x,
            y=min_y,
            width=max_x - min_x,
            height=max_y - min_y,
            priority=max(self.priority, other.priority)
        )


class FrameRateLimiter:
    """Frame rate limiter to prevent excessive redraws."""
    
    def __init__(self, target_fps: int = 30):
        self.target_fps = target_fps
        self.target_frame_time = 1.0 / target_fps
        self.last_frame_time = 0.0
        self.frame_times = deque(maxlen=60)  # Keep last 60 frames
        self._frame_count = 0
        self._fps_start_time = time.time()
        self.current_fps = 0.0
    
    def should_render_frame(self) -> bool:
        """Check if we should render a frame based on target FPS."""
        current_time = time.time()
        time_since_last = current_time - self.last_frame_time
        
        if time_since_last >= self.target_frame_time:
            self.last_frame_time = current_time
            self.frame_times.append(time_since_last)
            
            # Update FPS calculation
            self._frame_count += 1
            if self._frame_count >= 30:  # Update FPS every 30 frames
                elapsed = current_time - self._fps_start_time
                if elapsed > 0:
                    self.current_fps = self._frame_count / elapsed
                self._frame_count = 0
                self._fps_start_time = current_time
            
            return True
        
        return False
    
    def get_average_fps(self) -> float:
        """Get average FPS over the last 60 frames."""
        if not self.frame_times:
            return 0.0
        return 1.0 / (sum(self.frame_times) / len(self.frame_times))
    
    def get_current_fps(self) -> float:
        """Get current FPS."""
        return self.current_fps


class ComponentChangeTracker:
    """Tracks component changes for selective updates."""
    
    def __init__(self):
        self.component_states: Dict[str, Any] = {}
        self.dirty_components: set = set()
        self.change_callbacks: Dict[str, List[Callable]] = {}
    
    def track_component(self, component_id: str, state: Any) -> bool:
        """Track a component's state and detect if it changed."""
        old_state = self.component_states.get(component_id)
        self.component_states[component_id] = state
        
        if old_state != state:
            self.dirty_components.add(component_id)
            self._notify_change_listeners(component_id, old_state, state)
            return True
        
        return False
    
    def is_component_dirty(self, component_id: str) -> bool:
        """Check if a component is dirty (has changed)."""
        return component_id in self.dirty_components
    
    def get_dirty_components(self) -> List[str]:
        """Get list of dirty component IDs."""
        return list(self.dirty_components)
    
    def clear_dirty_component(self, component_id: str):
        """Clear a component's dirty state."""
        self.dirty_components.discard(component_id)
    
    def clear_all_dirty_components(self):
        """Clear all dirty components."""
        self.dirty_components.clear()
    
    def add_change_listener(self, component_id: str, callback: Callable):
        """Add a change listener for a specific component."""
        if component_id not in self.change_callbacks:
            self.change_callbacks[component_id] = []
        self.change_callbacks[component_id].append(callback)
    
    def remove_change_listener(self, component_id: str, callback: Callable):
        """Remove a change listener for a specific component."""
        if component_id in self.change_callbacks:
            self.change_callbacks[component_id].remove(callback)
            if not self.change_callbacks[component_id]:
                del self.change_callbacks[component_id]
    
    def _notify_change_listeners(self, component_id: str, old_state: Any, new_state: Any):
        """Notify all change listeners for a component."""
        if component_id in self.change_callbacks:
            for callback in self.change_callbacks[component_id]:
                try:
                    callback(component_id, old_state, new_state)
                except Exception as e:
                    logger.error(f"Error in change callback for {component_id}: {e}")


class IntelligentRedrawManager:
    """Manages intelligent redraw system with dirty region tracking."""
    
    def __init__(self):
        self.dirty_regions: List[DirtyRegion] = []
        self.change_tracker = ComponentChangeTracker()
        self.frame_rate_limiter = FrameRateLimiter(30)
        self._redraw_requested = False
        self._last_redraw_time = 0.0
        self._redraw_count = 0
    
    def mark_region_dirty(self, x: int, y: int, width: int, height: int, priority: int = 1):
        """Mark a region as needing redraw."""
        new_region = DirtyRegion(x, y, width, height, priority)
        
        # Check if this region intersects with existing regions
        merged = False
        for i, existing_region in enumerate(self.dirty_regions):
            if new_region.intersects(existing_region):
                self.dirty_regions[i] = existing_region.merge(new_region)
                merged = True
                break
        
        if not merged:
            self.dirty_regions.append(new_region)
        
        # Sort by priority (higher priority first)
        self.dirty_regions.sort(key=lambda r: r.priority, reverse=True)
    
    def mark_component_dirty(self, component_id: str, bounds: tuple, priority: int = 1):
        """Mark a component's bounds as dirty."""
        x, y, width, height = bounds
        self.mark_region_dirty(x, y, width, height, priority)
    
    def should_redraw(self) -> bool:
        """Check if we should perform a redraw."""
        if not self.dirty_regions:
            return False
        
        # Check frame rate limiter
        if not self.frame_rate_limiter.should_render_frame():
            return False
        
        return True
    
    def get_dirty_regions(self) -> List[DirtyRegion]:
        """Get list of dirty regions that need redrawing."""
        return self.dirty_regions.copy()
    
    def clear_dirty_regions(self):
        """Clear all dirty regions after redraw."""
        self.dirty_regions.clear()
        self.change_tracker.clear_all_dirty_components()
        self._redraw_requested = False
        self._last_redraw_time = time.time()
        self._redraw_count += 1
    
    def request_redraw(self):
        """Request a redraw (marks entire viewport as dirty)."""
        self._redraw_requested = True
    
    def is_redraw_requested(self) -> bool:
        """Check if a redraw has been explicitly requested."""
        return self._redraw_requested
    
    def get_performance_stats(self) -> Dict[str, Any]:
        """Get performance statistics."""
        return {
            'redraw_count': self._redraw_count,
            'current_fps': self.frame_rate_limiter.get_current_fps(),
            'average_fps': self.frame_rate_limiter.get_average_fps(),
            'dirty_regions_count': len(self.dirty_regions),
            'dirty_components_count': len(self.change_tracker.dirty_components),
            'last_redraw_time': self._last_redraw_time
        }


class GPUTexturePool:
    """Pool for GPU textures to prevent VRAM allocation/deallocation cycles."""
    
    def __init__(self, max_size: int = 100):
        self.max_size = max_size
        self.texture_pool: Dict[str, Any] = {}
        self.texture_usage: Dict[str, int] = {}
        self.last_cleanup_time = time.time()
        self.cleanup_interval = 30.0  # Cleanup every 30 seconds
    
    def get_texture(self, texture_key: str, create_func: Callable) -> Any:
        """Get a texture from the pool or create a new one."""
        self._cleanup_if_needed()
        
        if texture_key in self.texture_pool:
            self.texture_usage[texture_key] = self.texture_usage.get(texture_key, 0) + 1
            logger.debug(f"Reused texture from pool: {texture_key}")
            return self.texture_pool[texture_key]
        
        # Create new texture
        texture = create_func()
        
        # Add to pool if not at max size
        if len(self.texture_pool) < self.max_size:
            self.texture_pool[texture_key] = texture
            self.texture_usage[texture_key] = 1
            logger.debug(f"Created and cached texture: {texture_key}")
        else:
            logger.debug(f"Pool at max size, not caching texture: {texture_key}")
        
        return texture
    
    def return_texture(self, texture_key: str):
        """Return a texture to the pool (decrement usage count)."""
        if texture_key in self.texture_usage:
            self.texture_usage[texture_key] = max(0, self.texture_usage[texture_key] - 1)
    
    def clear_texture(self, texture_key: str):
        """Clear a specific texture from the pool."""
        if texture_key in self.texture_pool:
            try:
                # Assuming texture has cleanup method
                if hasattr(self.texture_pool[texture_key], 'cleanup'):
                    self.texture_pool[texture_key].cleanup()
            except Exception as e:
                logger.error(f"Error cleaning up texture {texture_key}: {e}")
            
            del self.texture_pool[texture_key]
            if texture_key in self.texture_usage:
                del self.texture_usage[texture_key]
    
    def clear_all_textures(self):
        """Clear all textures from the pool."""
        for texture_key in list(self.texture_pool.keys()):
            self.clear_texture(texture_key)
    
    def _cleanup_if_needed(self):
        """Perform cleanup if enough time has passed."""
        current_time = time.time()
        if current_time - self.last_cleanup_time > self.cleanup_interval:
            self._cleanup_unused_textures()
            self.last_cleanup_time = current_time
    
    def _cleanup_unused_textures(self):
        """Remove textures that haven't been used recently."""
        unused_keys = [
            key for key, usage in self.texture_usage.items() 
            if usage == 0 and key in self.texture_pool
        ]
        
        for key in unused_keys:
            self.clear_texture(key)
            logger.debug(f"Cleaned up unused texture: {key}")


class PerformanceMonitor:
    """Monitors and tracks performance metrics."""
    
    def __init__(self):
        self.metrics: Dict[str, List[float]] = {
            'frame_times': deque(maxlen=100),
            'redraw_times': deque(maxlen=100),
            'component_update_times': deque(maxlen=100),
            'memory_usage': deque(maxlen=100)
        }
        self.counters: Dict[str, int] = {
            'frame_count': 0,
            'redraw_count': 0,
            'component_updates': 0
        }
        self.start_time = time.time()
    
    def record_frame_time(self, frame_time: float):
        """Record frame rendering time."""
        self.metrics['frame_times'].append(frame_time)
        self.counters['frame_count'] += 1
    
    def record_redraw_time(self, redraw_time: float):
        """Record redraw time."""
        self.metrics['redraw_times'].append(redraw_time)
        self.counters['redraw_count'] += 1
    
    def record_component_update_time(self, update_time: float):
        """Record component update time."""
        self.metrics['component_update_times'].append(update_time)
        self.counters['component_updates'] += 1
    
    def record_memory_usage(self, memory_mb: float):
        """Record memory usage."""
        self.metrics['memory_usage'].append(memory_mb)
    
    def get_stats(self) -> Dict[str, Any]:
        """Get performance statistics."""
        stats = {
            'counters': self.counters.copy(),
            'runtime': time.time() - self.start_time
        }
        
        for metric_name, values in self.metrics.items():
            if values:
                stats[f'{metric_name}_avg'] = sum(values) / len(values)
                stats[f'{metric_name}_min'] = min(values)
                stats[f'{metric_name}_max'] = max(values)
            else:
                stats[f'{metric_name}_avg'] = 0.0
                stats[f'{metric_name}_min'] = 0.0
                stats[f'{metric_name}_max'] = 0.0
        
        return stats
    
    def reset(self):
        """Reset all metrics."""
        for metric_list in self.metrics.values():
            metric_list.clear()
        
        for counter in self.counters:
            self.counters[counter] = 0
        
        self.start_time = time.time()


# Global instances for easy access
intelligent_redraw_manager = IntelligentRedrawManager()
gpu_texture_pool = GPUTexturePool()
performance_monitor = PerformanceMonitor()


__all__ = [
    'DirtyRegion',
    'FrameRateLimiter',
    'ComponentChangeTracker',
    'IntelligentRedrawManager',
    'GPUTexturePool',
    'PerformanceMonitor',
    'intelligent_redraw_manager',
    'gpu_texture_pool',
    'performance_monitor'
]
