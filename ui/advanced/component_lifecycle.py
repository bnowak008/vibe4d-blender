"""
Component lifecycle management system for Vibe4D UI.

This module provides comprehensive component creation, destruction, and memory
management to prevent leaks and ensure proper cleanup.
"""

import time
import logging
import weakref
from typing import Dict, List, Any, Optional, Set, Type, Callable
from dataclasses import dataclass, field
from collections import defaultdict
import bpy

logger = logging.getLogger(__name__)


@dataclass
class ComponentInfo:
    """Information about a tracked component."""
    component_id: str
    component_type: str
    creation_time: float
    last_access_time: float
    reference_count: int = 1
    memory_usage: int = 0
    dependencies: Set[str] = field(default_factory=set)
    cleanup_callbacks: List[Callable] = field(default_factory=list)
    is_pooled: bool = False


class ComponentPool:
    """Pool for frequently created/destroyed components to reduce allocation overhead."""
    
    def __init__(self, max_size: int = 20):
        self.max_size = max_size
        self.pooled_components: Dict[str, List[Any]] = defaultdict(list)
        self.component_stats: Dict[str, int] = defaultdict(int)
        
    def get_component(self, component_type: Type, create_func: Callable, *args, **kwargs) -> Any:
        """Get a component from the pool or create a new one."""
        type_name = component_type.__name__
        
        if self.pooled_components[type_name]:
            component = self.pooled_components[type_name].pop()
            self.component_stats[f"{type_name}_reuse"] += 1
            logger.debug(f"Reused pooled component: {type_name}")
            
            # Reset component state
            if hasattr(component, 'reset_state'):
                component.reset_state()
            
            return component
        
        # Create new component
        component = create_func(*args, **kwargs)
        self.component_stats[f"{type_name}_created"] += 1
        logger.debug(f"Created new component: {type_name}")
        
        return component
    
    def return_component(self, component: Any) -> bool:
        """Return a component to the pool."""
        if not component:
            return False
            
        type_name = type(component).__name__
        
        # Check if pool is at capacity
        if len(self.pooled_components[type_name]) >= self.max_size:
            logger.debug(f"Pool at capacity for {type_name}, not pooling component")
            return False
        
        # Clean component before pooling
        if hasattr(component, 'cleanup_for_pooling'):
            component.cleanup_for_pooling()
        
        self.pooled_components[type_name].append(component)
        self.component_stats[f"{type_name}_pooled"] += 1
        logger.debug(f"Returned component to pool: {type_name}")
        
        return True
    
    def clear_pool(self, component_type: Optional[Type] = None):
        """Clear the component pool."""
        if component_type:
            type_name = component_type.__name__
            components = self.pooled_components.pop(type_name, [])
            for component in components:
                if hasattr(component, 'destroy'):
                    component.destroy()
            logger.info(f"Cleared pool for {type_name}: {len(components)} components")
        else:
            # Clear all pools
            total_cleared = 0
            for type_name, components in list(self.pooled_components.items()):
                for component in components:
                    if hasattr(component, 'destroy'):
                        component.destroy()
                total_cleared += len(components)
            self.pooled_components.clear()
            logger.info(f"Cleared all component pools: {total_cleared} components")
    
    def get_pool_stats(self) -> Dict[str, Any]:
        """Get pool statistics."""
        stats = {}
        for type_name, components in self.pooled_components.items():
            stats[f"{type_name}_pooled"] = len(components)
        stats.update(self.component_stats)
        return stats


class ComponentLifecycleManager:
    """Manages component lifecycle with proper cleanup and memory tracking."""
    
    def __init__(self):
        self.tracked_components: Dict[str, ComponentInfo] = {}
        self.component_pool = ComponentPool()
        self.dependency_graph: Dict[str, Set[str]] = defaultdict(set)
        self.cleanup_queue: List[str] = []
        self.memory_threshold_mb = 100  # Memory usage threshold
        self.cleanup_interval = 30.0  # Cleanup every 30 seconds
        self.last_cleanup_time = time.time()
        
    def track_component(
        self, 
        component: Any, 
        component_id: str, 
        dependencies: Optional[Set[str]] = None,
        cleanup_callback: Optional[Callable] = None
    ) -> str:
        """Track a new component."""
        
        component_type = type(component).__name__
        current_time = time.time()
        
        # Check if component already exists
        if component_id in self.tracked_components:
            self.tracked_components[component_id].reference_count += 1
            self.tracked_components[component_id].last_access_time = current_time
            logger.debug(f"Incremented reference count for {component_id}")
            return component_id
        
        # Create component info
        info = ComponentInfo(
            component_id=component_id,
            component_type=component_type,
            creation_time=current_time,
            last_access_time=current_time,
            dependencies=dependencies or set(),
            memory_usage=self._estimate_component_memory(component)
        )
        
        if cleanup_callback:
            info.cleanup_callbacks.append(cleanup_callback)
        
        self.tracked_components[component_id] = info
        
        # Track dependencies
        for dep_id in info.dependencies:
            self.dependency_graph[dep_id].add(component_id)
        
        logger.info(f"Tracked new component: {component_id} ({component_type})")
        
        # Check if cleanup is needed
        self._check_cleanup_needed()
        
        return component_id
    
    def untrack_component(self, component_id: str, force_cleanup: bool = False) -> bool:
        """Untrack a component and clean it up if needed."""
        
        if component_id not in self.tracked_components:
            logger.warning(f"Component not tracked: {component_id}")
            return False
        
        info = self.tracked_components[component_id]
        info.reference_count -= 1
        
        if info.reference_count <= 0 or force_cleanup:
            self._cleanup_component(component_id)
            return True
        
        logger.debug(f"Decremented reference count for {component_id}: {info.reference_count}")
        return False
    
    def _cleanup_component(self, component_id: str):
        """Clean up a component and its dependencies."""
        
        if component_id not in self.tracked_components:
            return
        
        info = self.tracked_components[component_id]
        
        logger.info(f"Cleaning up component: {component_id} ({info.component_type})")
        
        # Run cleanup callbacks
        for callback in info.cleanup_callbacks:
            try:
                callback(component_id)
            except Exception as e:
                logger.error(f"Error in cleanup callback for {component_id}: {e}")
        
        # Clean up dependencies first (recursive)
        dependents = list(self.dependency_graph.get(component_id, set()))
        for dependent_id in dependents:
            self._cleanup_component(dependent_id)
        
        # Try to pool the component
        component = self._get_component_by_id(component_id)
        if component and self.component_pool.return_component(component):
            logger.debug(f"Component {component_id} returned to pool")
        else:
            # Destroy component if not pooled
            if component and hasattr(component, 'destroy'):
                try:
                    component.destroy()
                except Exception as e:
                    logger.error(f"Error destroying component {component_id}: {e}")
        
        # Remove from tracking
        del self.tracked_components[component_id]
        if component_id in self.dependency_graph:
            del self.dependency_graph[component_id]
        
        logger.info(f"Cleaned up component: {component_id}")
    
    def _get_component_by_id(self, component_id: str) -> Any:
        """Get component object by ID (using weak references)."""
        # This would need to be implemented based on how components are stored
        # For now, we'll use a weak reference approach
        return None
    
    def _estimate_component_memory(self, component: Any) -> int:
        """Estimate memory usage of a component."""
        try:
            # Basic estimation based on component attributes
            memory_usage = 0
            
            if hasattr(component, '__dict__'):
                for attr_name, attr_value in component.__dict__.items():
                    if isinstance(attr_value, str):
                        memory_usage += len(attr_value) * 2  # Unicode strings
                    elif isinstance(attr_value, (list, tuple)):
                        memory_usage += len(attr_value) * 8  # Rough estimate
                    elif isinstance(attr_value, dict):
                        memory_usage += len(attr_value) * 16  # Key-value pairs
                    elif hasattr(attr_value, '__sizeof__'):
                        memory_usage += attr_value.__sizeof__()
            
            # Add base object size
            memory_usage += component.__sizeof__()
            
            return memory_usage
        except Exception as e:
            logger.error(f"Error estimating memory for component: {e}")
            return 1024  # Default 1KB estimate
    
    def _check_cleanup_needed(self):
        """Check if cleanup is needed based on memory usage."""
        current_time = time.time()
        
        # Check time-based cleanup
        if current_time - self.last_cleanup_time > self.cleanup_interval:
            self._perform_cleanup()
            self.last_cleanup_time = current_time
            return
        
        # Check memory-based cleanup
        total_memory = sum(info.memory_usage for info in self.tracked_components.values())
        total_memory_mb = total_memory / (1024 * 1024)
        
        if total_memory_mb > self.memory_threshold_mb:
            logger.warning(f"Memory threshold exceeded: {total_memory_mb:.1f}MB > {self.memory_threshold_mb}MB")
            self._perform_cleanup()
    
    def _perform_cleanup(self):
        """Perform cleanup of unused components."""
        logger.info("Performing component cleanup")
        
        current_time = time.time()
        components_to_cleanup = []
        
        # Find components that haven't been accessed recently
        for component_id, info in self.tracked_components.items():
            # Skip components with active references
            if info.reference_count > 0:
                continue
                
            # Skip recently accessed components
            time_since_access = current_time - info.last_access_time
            if time_since_access < 60:  # 1 minute grace period
                continue
            
            # Skip pooled components (they're managed separately)
            if info.is_pooled:
                continue
            
            components_to_cleanup.append(component_id)
        
        # Clean up identified components
        for component_id in components_to_cleanup:
            self._cleanup_component(component_id)
        
        logger.info(f"Cleaned up {len(components_to_cleanup)} unused components")
    
    def get_memory_usage(self) -> Dict[str, Any]:
        """Get current memory usage statistics."""
        total_memory = sum(info.memory_usage for info in self.tracked_components.values())
        total_memory_mb = total_memory / (1024 * 1024)
        
        # Group by component type
        type_memory = defaultdict(int)
        type_counts = defaultdict(int)
        
        for info in self.tracked_components.values():
            type_memory[info.component_type] += info.memory_usage
            type_counts[info.component_type] += 1
        
        return {
            'total_memory_mb': total_memory_mb,
            'total_components': len(self.tracked_components),
            'memory_by_type': dict(type_memory),
            'count_by_type': dict(type_counts),
            'pooled_components': self.component_pool.get_pool_stats()
        }
    
    def get_lifecycle_stats(self) -> Dict[str, Any]:
        """Get component lifecycle statistics."""
        return {
            'tracked_components': len(self.tracked_components),
            'dependency_count': sum(len(deps) for deps in self.dependency_graph.values()),
            'pool_stats': self.component_pool.get_pool_stats(),
            'memory_usage': self.get_memory_usage()
        }
    
    def force_cleanup(self):
        """Force cleanup of all unused components."""
        logger.info("Forcing component cleanup")
        self._perform_cleanup()
    
    def clear_all_components(self):
        """Clear all tracked components (use with caution)."""
        logger.warning("Clearing all tracked components")
        
        # Clean up all components
        for component_id in list(self.tracked_components.keys()):
            self._cleanup_component(component_id)
        
        # Clear pools
        self.component_pool.clear_pool()
        
        logger.info("All components cleared")


# Global instance
component_lifecycle_manager = ComponentLifecycleManager()


def track_component_lifecycle(
    component: Any,
    component_id: str,
    dependencies: Optional[Set[str]] = None,
    cleanup_callback: Optional[Callable] = None
) -> str:
    """Convenience function to track a component's lifecycle."""
    return component_lifecycle_manager.track_component(
        component=component,
        component_id=component_id,
        dependencies=dependencies,
        cleanup_callback=cleanup_callback
    )


def untrack_component_lifecycle(component_id: str, force_cleanup: bool = False) -> bool:
    """Convenience function to untrack a component."""
    return component_lifecycle_manager.untrack_component(
        component_id=component_id,
        force_cleanup=force_cleanup
    )
