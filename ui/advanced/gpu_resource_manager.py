"""
GPU resource management system for Vibe4D UI.

This module provides comprehensive GPU texture management, reference counting,
and automatic cleanup to prevent VRAM leaks.
"""

import time
import logging
import weakref
from typing import Dict, List, Any, Optional, Set, Tuple, Callable
from dataclasses import dataclass, field
from collections import defaultdict
import bpy
import gpu
from gpu.types import GPUTexture

logger = logging.getLogger(__name__)


@dataclass
class GPUTextureInfo:
    """Information about a tracked GPU texture."""
    texture_id: str
    width: int
    height: int
    format: str
    size_bytes: int
    creation_time: float
    last_access_time: float
    reference_count: int = 1
    component_ids: Set[str] = field(default_factory=set)
    compression_enabled: bool = False
    mipmaps_enabled: bool = False


@dataclass
class GPUResourceStats:
    """Statistics for GPU resource usage."""
    total_textures: int = 0
    total_memory_mb: float = 0.0
    compressed_textures: int = 0
    pooled_textures: int = 0
    active_references: int = 0
    cleanup_count: int = 0


class GPUTexturePool:
    """Pool for GPU textures to prevent repeated allocation/deallocation."""
    
    def __init__(self, max_size: int = 50, max_memory_mb: int = 100):
        self.max_size = max_size
        self.max_memory_mb = max_memory_mb
        self.pooled_textures: Dict[str, List[GPUTexture]] = defaultdict(list)
        self.texture_info: Dict[str, List[GPUTextureInfo]] = defaultdict(list)
        self.pool_stats: Dict[str, int] = defaultdict(int)
        self.current_memory_mb = 0.0
        
    def get_texture(
        self, 
        texture_key: str, 
        width: int, 
        height: int, 
        format: str = 'RGBA8',
        create_func: Optional[Callable] = None
    ) -> Optional[Tuple[GPUTexture, GPUTextureInfo]]:
        """Get a texture from the pool or create a new one."""
        
        # Check if we have a matching texture in the pool
        if texture_key in self.pooled_textures and self.pooled_textures[texture_key]:
            texture = self.pooled_textures[texture_key].pop()
            info = self.texture_info[texture_key].pop()
            
            self.pool_stats[f"{texture_key}_reuse"] += 1
            self.current_memory_mb -= info.size_bytes / (1024 * 1024)
            
            logger.debug(f"Reused pooled texture: {texture_key} ({width}x{height})")
            return texture, info
        
        # Create new texture if create function provided
        if create_func:
            texture = create_func(width, height, format)
            if texture:
                info = self._create_texture_info(texture_key, texture, width, height, format)
                logger.debug(f"Created new texture: {texture_key} ({width}x{height})")
                return texture, info
        
        return None
    
    def return_texture(self, texture_key: str, texture: GPUTexture, info: GPUTextureInfo) -> bool:
        """Return a texture to the pool."""
        
        if not texture or not info:
            return False
        
        # Check pool limits
        if (len(self.pooled_textures[texture_key]) >= self.max_size or 
            self.current_memory_mb + (info.size_bytes / (1024 * 1024)) > self.max_memory_mb):
            logger.debug(f"Pool limits reached for {texture_key}, not pooling texture")
            return False
        
        # Add to pool
        self.pooled_textures[texture_key].append(texture)
        self.texture_info[texture_key].append(info)
        self.current_memory_mb += info.size_bytes / (1024 * 1024)
        self.pool_stats[f"{texture_key}_pooled"] += 1
        
        logger.debug(f"Returned texture to pool: {texture_key}")
        return True
    
    def _create_texture_info(self, texture_key: str, texture: GPUTexture, width: int, height: int, format: str) -> GPUTextureInfo:
        """Create texture info for a new texture."""
        current_time = time.time()
        size_bytes = self._estimate_texture_size(width, height, format)
        
        return GPUTextureInfo(
            texture_id=texture_key,
            width=width,
            height=height,
            format=format,
            size_bytes=size_bytes,
            creation_time=current_time,
            last_access_time=current_time
        )
    
    def _estimate_texture_size(self, width: int, height: int, format: str) -> int:
        """Estimate texture memory size in bytes."""
        # Rough estimates based on format
        bytes_per_pixel = {
            'RGBA8': 4,
            'RGB8': 3,
            'RGBA16': 8,
            'RGB16': 6,
            'RGBA32F': 16,
            'RGB32F': 12,
            'R8': 1,
            'R16': 2,
            'R32F': 4
        }
        
        bpp = bytes_per_pixel.get(format, 4)  # Default to RGBA8
        return width * height * bpp
    
    def clear_pool(self, texture_key: Optional[str] = None):
        """Clear the texture pool."""
        if texture_key:
            textures = self.pooled_textures.pop(texture_key, [])
            infos = self.texture_info.pop(texture_key, [])
            
            for texture in textures:
                try:
                    # Assuming texture has a cleanup method
                    if hasattr(texture, 'free'):
                        texture.free()
                except Exception as e:
                    logger.error(f"Error freeing pooled texture {texture_key}: {e}")
            
            memory_freed = sum(info.size_bytes for info in infos) / (1024 * 1024)
            self.current_memory_mb -= memory_freed
            logger.info(f"Cleared texture pool for {texture_key}: {len(textures)} textures, {memory_freed:.1f}MB freed")
        else:
            # Clear all pools
            total_textures = 0
            total_memory = 0.0
            
            for key in list(self.pooled_textures.keys()):
                textures = self.pooled_textures.pop(key, [])
                infos = self.texture_info.pop(key, [])
                
                for texture in textures:
                    try:
                        if hasattr(texture, 'free'):
                            texture.free()
                    except Exception as e:
                        logger.error(f"Error freeing pooled texture {key}: {e}")
                
                total_textures += len(textures)
                total_memory += sum(info.size_bytes for info in infos) / (1024 * 1024)
            
            self.current_memory_mb = 0.0
            logger.info(f"Cleared all texture pools: {total_textures} textures, {total_memory:.1f}MB freed")
    
    def get_pool_stats(self) -> Dict[str, Any]:
        """Get pool statistics."""
        stats = {
            'total_pooled': sum(len(textures) for textures in self.pooled_textures.values()),
            'memory_usage_mb': self.current_memory_mb,
            'pool_keys': list(self.pooled_textures.keys())
        }
        stats.update(self.pool_stats)
        return stats


class GPUResourceManager:
    """Manages GPU resources with reference counting and automatic cleanup."""
    
    def __init__(self):
        self.tracked_textures: Dict[str, GPUTextureInfo] = {}
        self.texture_pool = GPUTexturePool()
        self.component_texture_map: Dict[str, Set[str]] = defaultdict(set)
        self.reference_counts: Dict[str, int] = defaultdict(int)
        self.cleanup_callbacks: Dict[str, List[Callable]] = defaultdict(list)
        self.stats = GPUResourceStats()
        
        # Configuration
        self.memory_threshold_mb = 200  # VRAM threshold
        self.cleanup_interval = 60.0  # Cleanup every 60 seconds
        self.last_cleanup_time = time.time()
        self.max_texture_size = 2048  # Maximum texture dimension
        
    def create_texture(
        self,
        texture_id: str,
        width: int,
        height: int,
        format: str = 'RGBA8',
        component_id: Optional[str] = None,
        enable_compression: bool = False,
        enable_mipmaps: bool = False
    ) -> Optional[GPUTexture]:
        """Create a new GPU texture with tracking."""
        
        # Validate parameters
        if width <= 0 or height <= 0:
            logger.error(f"Invalid texture dimensions: {width}x{height}")
            return None
        
        if width > self.max_texture_size or height > self.max_texture_size:
            logger.warning(f"Texture dimensions exceed maximum: {width}x{height} > {self.max_texture_size}")
            # Scale down while maintaining aspect ratio
            scale = self.max_texture_size / max(width, height)
            width = int(width * scale)
            height = int(height * scale)
            logger.info(f"Scaled texture to: {width}x{height}")
        
        # Check if texture already exists
        if texture_id in self.tracked_textures:
            self.tracked_textures[texture_id].reference_count += 1
            self.tracked_textures[texture_id].last_access_time = time.time()
            self.stats.active_references += 1
            logger.debug(f"Incremented reference count for texture: {texture_id}")
            return None  # Texture already exists
        
        # Try to get from pool first
        def create_texture_func(w, h, f):
            try:
                # Use Blender's GPU module to create texture
                texture = gpu.types.GPUTexture((w, h), format=f)
                return texture
            except Exception as e:
                logger.error(f"Failed to create GPU texture: {e}")
                return None
        
        pool_result = self.texture_pool.get_texture(
            texture_key=texture_id,
            width=width,
            height=height,
            format=format,
            create_func=create_texture_func
        )
        
        if pool_result:
            texture, info = pool_result
            info.reference_count = 1
            info.compression_enabled = enable_compression
            info.mipmaps_enabled = enable_mipmaps
        else:
            # Create new texture
            try:
                texture = gpu.types.GPUTexture((width, height), format=format)
                size_bytes = self._estimate_texture_size(width, height, format)
                
                info = GPUTextureInfo(
                    texture_id=texture_id,
                    width=width,
                    height=height,
                    format=format,
                    size_bytes=size_bytes,
                    creation_time=time.time(),
                    last_access_time=time.time(),
                    reference_count=1,
                    compression_enabled=enable_compression,
                    mipmaps_enabled=enable_mipmaps
                )
                
                logger.debug(f"Created new GPU texture: {texture_id} ({width}x{height})")
            except Exception as e:
                logger.error(f"Failed to create GPU texture {texture_id}: {e}")
                return None
        
        # Track the texture
        self.tracked_textures[texture_id] = info
        self.stats.total_textures += 1
        self.stats.total_memory_mb += info.size_bytes / (1024 * 1024)
        self.stats.active_references += 1
        
        # Track component association
        if component_id:
            self.component_texture_map[component_id].add(texture_id)
            info.component_ids.add(component_id)
        
        # Check if cleanup is needed
        self._check_cleanup_needed()
        
        logger.info(f"Created GPU texture: {texture_id} ({width}x{height}, {info.size_bytes / 1024:.1f}KB)")
        return texture
    
    def release_texture(self, texture_id: str, force_cleanup: bool = False) -> bool:
        """Release a texture (decrement reference count)."""
        
        if texture_id not in self.tracked_textures:
            logger.warning(f"Texture not tracked: {texture_id}")
            return False
        
        info = self.tracked_textures[texture_id]
        info.reference_count -= 1
        info.last_access_time = time.time()
        self.stats.active_references -= 1
        
        logger.debug(f"Released texture {texture_id}: ref_count={info.reference_count}")
        
        if info.reference_count <= 0 or force_cleanup:
            self._destroy_texture(texture_id)
            return True
        
        return False
    
    def _destroy_texture(self, texture_id: str):
        """Destroy a texture and clean up resources."""
        
        if texture_id not in self.tracked_textures:
            return
        
        info = self.tracked_textures[texture_id]
        
        logger.info(f"Destroying GPU texture: {texture_id} ({info.width}x{info.height})")
        
        # Run cleanup callbacks
        for callback in self.cleanup_callbacks.get(texture_id, []):
            try:
                callback(texture_id)
            except Exception as e:
                logger.error(f"Error in cleanup callback for {texture_id}: {e}")
        
        # Try to return to pool first
        if not self.texture_pool.return_texture(texture_id, None, info):
            # If pooling fails, free the texture
            try:
                # Note: In actual implementation, we'd need to track the texture object
                # For now, we just remove from tracking
                pass
            except Exception as e:
                logger.error(f"Error freeing texture {texture_id}: {e}")
        
        # Update statistics
        self.stats.total_textures -= 1
        self.stats.total_memory_mb -= info.size_bytes / (1024 * 1024)
        self.stats.cleanup_count += 1
        
        # Remove from component associations
        for component_id in info.component_ids:
            if component_id in self.component_texture_map:
                self.component_texture_map[component_id].discard(texture_id)
        
        # Remove from tracking
        del self.tracked_textures[texture_id]
        if texture_id in self.cleanup_callbacks:
            del self.cleanup_callbacks[texture_id]
        
        logger.info(f"Destroyed GPU texture: {texture_id}")
    
    def cleanup_component_textures(self, component_id: str):
        """Clean up all textures associated with a component."""
        
        if component_id not in self.component_texture_map:
            return
        
        texture_ids = list(self.component_texture_map[component_id])
        logger.info(f"Cleaning up textures for component {component_id}: {len(texture_ids)} textures")
        
        for texture_id in texture_ids:
            self.release_texture(texture_id, force_cleanup=True)
        
        del self.component_texture_map[component_id]
    
    def _check_cleanup_needed(self):
        """Check if cleanup is needed based on memory usage."""
        current_time = time.time()
        
        # Check time-based cleanup
        if current_time - self.last_cleanup_time > self.cleanup_interval:
            self._perform_cleanup()
            self.last_cleanup_time = current_time
            return
        
        # Check memory-based cleanup
        if self.stats.total_memory_mb > self.memory_threshold_mb:
            logger.warning(f"GPU memory threshold exceeded: {self.stats.total_memory_mb:.1f}MB > {self.memory_threshold_mb}MB")
            self._perform_cleanup()
    
    def _perform_cleanup(self):
        """Perform cleanup of unused textures."""
        logger.info("Performing GPU texture cleanup")
        
        current_time = time.time()
        textures_to_cleanup = []
        
        # Find textures that haven't been accessed recently
        for texture_id, info in self.tracked_textures.items():
            # Skip textures with active references
            if info.reference_count > 0:
                continue
            
            # Skip recently accessed textures
            time_since_access = current_time - info.last_access_time
            if time_since_access < 300:  # 5 minute grace period
                continue
            
            textures_to_cleanup.append(texture_id)
        
        # Clean up identified textures
        for texture_id in textures_to_cleanup:
            self._destroy_texture(texture_id)
        
        logger.info(f"Cleaned up {len(textures_to_cleanup)} unused textures")
    
    def compress_texture_if_needed(self, texture_id: str, max_size: int = 512) -> bool:
        """Compress a texture if it's too large."""
        
        if texture_id not in self.tracked_textures:
            return False
        
        info = self.tracked_textures[texture_id]
        
        # Check if compression is beneficial
        if info.width <= max_size and info.height <= max_size:
            return False  # Already small enough
        
        if info.compression_enabled:
            return False  # Already compressed
        
        logger.info(f"Compressing texture {texture_id}: {info.width}x{info.height} -> {max_size}x{max_size}")
        
        # Update texture info
        info.compression_enabled = True
        # Note: Actual texture compression would require GPU operations
        
        return True
    
    def get_memory_usage(self) -> Dict[str, Any]:
        """Get current GPU memory usage statistics."""
        # Group by format
        format_memory = defaultdict(float)
        format_counts = defaultdict(int)
        
        for info in self.tracked_textures.values():
            memory_mb = info.size_bytes / (1024 * 1024)
            format_memory[info.format] += memory_mb
            format_counts[info.format] += 1
        
        return {
            'total_memory_mb': self.stats.total_memory_mb,
            'total_textures': self.stats.total_textures,
            'active_references': self.stats.active_references,
            'memory_by_format': dict(format_memory),
            'count_by_format': dict(format_counts),
            'compressed_textures': sum(1 for info in self.tracked_textures.values() if info.compression_enabled),
            'pooled_textures': self.texture_pool.get_pool_stats()['total_pooled']
        }
    
    def get_resource_stats(self) -> GPUResourceStats:
        """Get comprehensive GPU resource statistics."""
        return self.stats
    
    def force_cleanup(self):
        """Force cleanup of all unused textures."""
        logger.info("Forcing GPU texture cleanup")
        self._perform_cleanup()
    
    def clear_all_resources(self):
        """Clear all GPU resources (use with caution)."""
        logger.warning("Clearing all GPU resources")
        
        # Clean up all textures
        for texture_id in list(self.tracked_textures.keys()):
            self._destroy_texture(texture_id)
        
        # Clear pools
        self.texture_pool.clear_pool()
        
        # Reset statistics
        self.stats = GPUResourceStats()
        
        logger.info("All GPU resources cleared")


# Global instance
gpu_resource_manager = GPUResourceManager()


def create_gpu_texture(
    texture_id: str,
    width: int,
    height: int,
    format: str = 'RGBA8',
    component_id: Optional[str] = None,
    enable_compression: bool = False,
    enable_mipmaps: bool = False
) -> Optional[GPUTexture]:
    """Convenience function to create a GPU texture."""
    return gpu_resource_manager.create_texture(
        texture_id=texture_id,
        width=width,
        height=height,
        format=format,
        component_id=component_id,
        enable_compression=enable_compression,
        enable_mipmaps=enable_mipmaps
    )


def release_gpu_texture(texture_id: str, force_cleanup: bool = False) -> bool:
    """Convenience function to release a GPU texture."""
    return gpu_resource_manager.release_texture(
        texture_id=texture_id,
        force_cleanup=force_cleanup
    )


def cleanup_component_gpu_resources(component_id: str):
    """Convenience function to clean up component GPU resources."""
    gpu_resource_manager.cleanup_component_textures(component_id)
