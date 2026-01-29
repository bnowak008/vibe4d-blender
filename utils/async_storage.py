"""
Async-compatible storage system with compression, versioning, and thread safety.

Provides efficient file I/O, data compression, schema versioning, and
backward compatibility for long-term data persistence.
"""

import asyncio
import aiofiles
import json
import gzip
import lzma
import pickle
import time
import threading
import shutil
import tempfile
import hashlib
from pathlib import Path
from typing import Any, Dict, Optional, Union, List, Callable, AsyncGenerator
from dataclasses import dataclass, asdict
from enum import Enum
from collections import defaultdict
import logging

from .async_compat import run_in_main_thread, run_async, AsyncTaskManager
from .logger import get_logger

logger = get_logger(__name__)


class CompressionType(Enum):
    """Available compression types."""
    NONE = "none"
    GZIP = "gzip"
    LZMA = "lzma"


class StorageVersion(Enum):
    """Storage schema versions."""
    V1_0 = "1.0"  # Initial version
    V1_1 = "1.1"  # Added compression
    V1_2 = "1.2"  # Added versioning system
    V1_3 = "1.3"  # Current version with async support


@dataclass
class StorageMetadata:
    """Metadata for stored data."""
    version: str
    created_at: float
    updated_at: float
    compressed: bool
    compressed_size: int
    uncompressed_size: int
    compression_type: str
    checksum: str
    schema_version: str
    compatible_versions: List[str]


@dataclass
class StorageConfig:
    """Storage configuration."""
    base_path: str
    compression_threshold: int = 1024  # 1KB
    compression_type: CompressionType = CompressionType.GZIP
    enable_versioning: bool = True
    max_versions: int = 5
    backup_before_migrate: bool = True
    auto_cleanup: bool = True
    cleanup_interval: float = 3600  # 1 hour
    enable_caching: bool = True
    cache_ttl: float = 300  # 5 minutes
    max_cache_size: int = 100


class AsyncStorage:
    """Async-compatible storage system with compression and versioning."""
    
    def __init__(self, config: StorageConfig):
        self.config = config
        self._storage_path = Path(config.base_path)
        self._cache: Dict[str, tuple[float, Any]] = {}
        self._cache_lock = threading.Lock()
        
        # Thread safety
        self._file_locks: Dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
        self._write_queue: asyncio.Queue = asyncio.Queue()
        self._write_task: Optional[asyncio.Task] = None
        
        # Version management
        self._versions: Dict[str, List[str]] = defaultdict(list)
        self._version_mutex = threading.Lock()
        
        # Migration handlers
        self._migration_handlers: Dict[str, Callable] = {}
        self._register_default_migrations()
        
        # Statistics
        self._stats = {
            'reads': 0,
            'writes': 0,
            'cache_hits': 0,
            'cache_misses': 0,
            'compression_savings': 0,
            'total_operations': 0
        }
        
        # Ensure storage directory exists
        self._ensure_storage_directory()
        
        logger.info(f"AsyncStorage initialized: {self._storage_path}")
    
    def _ensure_storage_directory(self):
        """Ensure storage directory exists and is writable."""
        try:
            self._storage_path.mkdir(parents=True, exist_ok=True)
            
            # Create subdirectories
            (self._storage_path / "data").mkdir(exist_ok=True)
            (self._storage_path / "metadata").mkdir(exist_ok=True)
            (self._storage_path / "backups").mkdir(exist_ok=True)
            (self._storage_path / "versions").mkdir(exist_ok=True)
            
            logger.debug(f"Storage directory ensured: {self._storage_path}")
        except Exception as e:
            logger.error(f"Failed to create storage directory: {e}")
            raise
    
    def _register_default_migrations(self):
        """Register default migration handlers."""
        
        # Register migration from V1.0 to V1.1
        @self.register_migration("1.0", "1.1")
        def migrate_v1_0_to_v1_1(data: Any) -> Any:
            """Migrate from version 1.0 to 1.1."""
            # Add compression metadata
            if isinstance(data, dict) and 'metadata' in data:
                data['metadata']['compression_type'] = 'none'
                data['metadata']['compressed'] = False
            return data
        
        # Register migration from V1.1 to V1.2
        @self.register_migration("1.1", "1.2")
        def migrate_v1_1_to_v1_2(data: Any) -> Any:
            """Migrate from version 1.1 to 1.2."""
            # Add versioning metadata
            if isinstance(data, dict) and 'metadata' in data:
                data['metadata']['schema_version'] = "1.2"
                data['metadata']['compatible_versions'] = ["1.0", "1.1", "1.2"]
            return data
        
        # Register migration from V1.2 to V1.3
        @self.register_migration("1.2", "1.3")
        def migrate_v1_2_to_v1_3(data: Any) -> Any:
            """Migrate from version 1.2 to 1.3."""
            # This is mainly a schema change
            if isinstance(data, dict) and 'metadata' in data:
                data['metadata']['schema_version'] = "1.3"
            return data
    
    def register_migration(self, from_version: str, to_version: str):
        """Decorator to register migration handlers."""
        def decorator(func: Callable):
            key = f"{from_version}->{to_version}"
            self._migration_handlers[key] = func
            logger.debug(f"Registered migration: {key}")
            return func
        return decorator
    
    async def store(self, key: str, data: Any, metadata: Optional[Dict[str, Any]] = None) -> bool:
        """
        Store data asynchronously with compression and versioning.
        
        Args:
            key: Storage key
            data: Data to store
            metadata: Optional metadata
            
        Returns:
            True if successful
        """
        try:
            # Prepare data for storage
            storage_data = {
                'data': data,
                'metadata': self._create_metadata(key, data, metadata)
            }
            
            # Compress if beneficial
            compressed_data = await self._compress_data(storage_data)
            
            # Generate file paths
            data_path = self._get_data_path(key)
            metadata_path = self._get_metadata_path(key)
            
            # Write data with file locking
            async with self._file_locks[str(data_path)]:
                # Write main data file
                await self._write_json_file(data_path, compressed_data)
                
                # Write metadata file
                await self._write_json_file(metadata_path, storage_data['metadata'])
                
                # Create version backup if enabled
                if self.config.enable_versioning:
                    await self._create_version_backup(key, storage_data)
            
            # Update cache
            if self.config.enable_caching:
                await self._update_cache(key, data)
            
            # Update statistics
            self._stats['writes'] += 1
            self._stats['total_operations'] += 1
            
            # Store successful
            logger.debug(f"Stored data: {key} (compressed: {compressed_data['metadata']['compressed']})")
            return True
            
        except Exception as e:
            logger.error(f"Failed to store data: {key} - {e}")
            return False
    
    async def retrieve(self, key: str, as_async_generator: bool = False) -> Union[Any, AsyncGenerator[Any, None]]:
        """
        Retrieve data asynchronously with caching and decompression.
        
        Args:
            key: Storage key
            as_async_generator: Return as async generator for streaming
            
        Returns:
            Stored data or async generator
        """
        try:
            # Check cache first
            if self.config.enable_caching:
                cached_data = await self._get_cached_data(key)
                if cached_data is not None:
                    self._stats['cache_hits'] += 1
                    logger.debug(f"Cache hit for key: {key}")
                    
                    if as_async_generator:
                        async def cached_generator():
                            yield cached_data
                        return cached_generator()
                    else:
                        return cached_data
            
            self._stats['cache_misses'] += 1
            
            # Generate file paths
            data_path = self._get_data_path(key)
            metadata_path = self._get_metadata_path(key)
            
            # Read data with file locking
            async with self._file_locks[str(data_path)]:
                # Read metadata
                metadata = await self._read_json_file(metadata_path)
                if not metadata:
                    logger.error(f"Metadata not found: {key}")
                    return None
                
                # Read main data
                compressed_data = await self._read_json_file(data_path)
                if not compressed_data:
                    logger.error(f"Data not found: {key}")
                    return None
                
                # Check data integrity
                if not self._verify_checksum(compressed_data, metadata):
                    logger.error(f"Checksum verification failed: {key}")
                    return None
                
                # Migrate data if necessary
                compressed_data = await self._migrate_data(compressed_data, metadata)
                
                # Decompress data
                data = await self._decompress_data(compressed_data)
            
            # Update cache
            if self.config.enable_caching:
                await self._update_cache(key, data['data'])
            
            # Update statistics
            self._stats['reads'] += 1
            self._stats['total_operations'] += 1
            
            logger.debug(f"Retrieved data: {key} (compressed: {metadata.get('compressed', False)})")
            
            if as_async_generator:
                async def data_generator():
                    yield data['data']
                return data_generator()
            else:
                return data['data']
                
        except Exception as e:
            logger.error(f"Failed to retrieve data: {key} - {e}")
            return None
    
    async def delete(self, key: str, create_backup: bool = True) -> bool:
        """
        Delete stored data.
        
        Args:
            key: Storage key
            create_backup: Create backup before deletion
            
        Returns:
            True if successful
        """
        try:
            data_path = self._get_data_path(key)
            metadata_path = self._get_metadata_path(key)
            
            async with self._file_locks[str(data_path)]:
                # Create backup if requested
                if create_backup:
                    await self._create_deletion_backup(key)
                
                # Remove files
                if data_path.exists():
                    data_path.unlink()
                if metadata_path.exists():
                    metadata_path.unlink()
                
                # Remove from cache
                if key in self._cache:
                    with self._cache_lock:
                        del self._cache[key]
                
                # Remove version backups
                if key in self._versions:
                    with self._version_mutex:
                        del self._versions[key]
            
            logger.debug(f"Deleted data: {key}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to delete data: {key} - {e}")
            return False
    
    async def list_keys(self, pattern: Optional[str] = None) -> List[str]:
        """
        List all storage keys.
        
        Args:
            pattern: Optional pattern to filter keys
            
        Returns:
            List of storage keys
        """
        try:
            data_dir = self._storage_path / "data"
            keys = []
            
            for file_path in data_dir.glob("*.json"):
                key = file_path.stem
                if pattern is None or self._matches_pattern(key, pattern):
                    keys.append(key)
            
            return sorted(keys)
            
        except Exception as e:
            logger.error(f"Failed to list keys: {e}")
            return []
    
    async def exists(self, key: str) -> bool:
        """Check if key exists in storage."""
        data_path = self._get_data_path(key)
        metadata_path = self._get_metadata_path(key)
        
        return data_path.exists() and metadata_path.exists()
    
    def _create_metadata(self, key: str, data: Any, user_metadata: Optional[Dict[str, Any]] = None) -> StorageMetadata:
        """Create metadata for stored data."""
        current_time = time.time()
        
        # Calculate checksum
        data_json = json.dumps(data, sort_keys=True)
        checksum = hashlib.sha256(data_json.encode()).hexdigest()
        
        # Create metadata
        metadata = StorageMetadata(
            version=StorageVersion.V1_3.value,
            created_at=current_time,
            updated_at=current_time,
            compressed=False,
            compressed_size=len(data_json.encode()),
            uncompressed_size=len(data_json.encode()),
            compression_type=CompressionType.NONE.value,
            checksum=checksum,
            schema_version=StorageVersion.V1_3.value,
            compatible_versions=[
                StorageVersion.V1_0.value,
                StorageVersion.V1_1.value,
                StorageVersion.V1_2.value,
                StorageVersion.V1_3.value
            ]
        )
        
        # Update with user metadata
        if user_metadata:
            for key, value in asdict(metadata).items():
                if key in user_metadata:
                    setattr(metadata, key, user_metadata[key])
        
        return metadata
    
    async def _compress_data(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Compress data if beneficial."""
        if self.config.compression_type == CompressionType.NONE:
            data['metadata'].compressed = False
            data['metadata'].compression_type = CompressionType.NONE.value
            return data
        
        # Convert to JSON for compression
        json_data = json.dumps(data).encode('utf-8')
        
        # Check if compression is worthwhile
        if len(json_data) < self.config.compression_threshold:
            data['metadata'].compressed = False
            data['metadata'].compression_type = CompressionType.NONE.value
            return data
        
        try:
            if self.config.compression_type == CompressionType.GZIP:
                compressed = gzip.compress(json_data)
            elif self.config.compression_type == CompressionType.LZMA:
                compressed = lzma.compress(json_data)
            else:
                compressed = json_data
            
            # Check compression ratio
            compression_ratio = len(compressed) / len(json_data)
            if compression_ratio > 0.9:  # Less than 10% compression
                data['metadata'].compressed = False
                data['metadata'].compression_type = CompressionType.NONE.value
                return data
            
            # Create compressed data structure
            compressed_data = {
                'compressed_data': compressed.hex(),
                'metadata': data['metadata']
            }
            
            # Update metadata
            compressed_data['metadata'].compressed = True
            compressed_data['metadata'].compression_type = self.config.compression_type.value
            compressed_data['metadata'].compressed_size = len(compressed)
            compressed_data['metadata'].uncompressed_size = len(json_data)
            
            # Update statistics
            self._stats['compression_savings'] += len(json_data) - len(compressed)
            
            logger.debug(f"Compressed data: {compression_ratio:.2%} ratio")
            return compressed_data
            
        except Exception as e:
            logger.warning(f"Compression failed, storing uncompressed: {e}")
            data['metadata'].compressed = False
            data['metadata'].compression_type = CompressionType.NONE.value
            return data
    
    async def _decompress_data(self, compressed_data: Dict[str, Any]) -> Dict[str, Any]:
        """Decompress data if compressed."""
        if not compressed_data.get('metadata', {}).get('compressed', False):
            return compressed_data
        
        try:
            compression_type = compressed_data['metadata']['compression_type']
            compressed_bytes = bytes.fromhex(compressed_data['compressed_data'])
            
            if compression_type == CompressionType.GZIP.value:
                decompressed = gzip.decompress(compressed_bytes)
            elif compression_type == CompressionType.LZMA.value:
                decompressed = lzma.decompress(compressed_bytes)
            else:
                decompressed = compressed_bytes
            
            # Parse decompressed JSON
            return json.loads(decompressed.decode('utf-8'))
            
        except Exception as e:
            logger.error(f"Decompression failed: {e}")
            raise
    
    async def _migrate_data(self, data: Dict[str, Any], metadata: Dict[str, Any]) -> Dict[str, Any]:
        """Migrate data to current schema version."""
        data_version = data.get('metadata', {}).get('schema_version', '1.0')
        current_version = StorageVersion.V1_3.value
        
        if data_version == current_version:
            return data  # Already current version
        
        logger.info(f"Migrating data from {data_version} to {current_version}")
        
        try:
            # Apply migrations chain
            current_data = data
            current_ver = data_version
            
            while current_ver != current_version:
                # Find next version
                next_versions = [
                    v for v in [StorageVersion.V1_1.value, StorageVersion.V1_2.value, StorageVersion.V1_3.value]
                    if v > current_ver
                ]
                
                if not next_versions:
                    logger.error(f"Cannot find migration path from {current_ver} to {current_version}")
                    return current_data
                
                next_version = min(next_versions)
                migration_key = f"{current_ver}->{next_version}"
                
                if migration_key in self._migration_handlers:
                    current_data = self._migration_handlers[migration_key](current_data)
                    current_ver = next_version
                else:
                    logger.error(f"No migration handler for {migration_key}")
                    return current_data
            
            return current_data
            
        except Exception as e:
            logger.error(f"Data migration failed: {e}")
            raise
    
    def _verify_checksum(self, data: Dict[str, Any], metadata: Dict[str, Any]) -> bool:
        """Verify data checksum integrity."""
        try:
            if data.get('metadata', {}).get('compressed', False):
                # Verify compressed data
                compressed_data = bytes.fromhex(data['compressed_data'])
                actual_checksum = hashlib.sha256(compressed_data).hexdigest()
            else:
                # Verify uncompressed data
                json_data = json.dumps(data, sort_keys=True).encode('utf-8')
                actual_checksum = hashlib.sha256(json_data).hexdigest()
            
            expected_checksum = metadata.get('checksum')
            return actual_checksum == expected_checksum
            
        except Exception as e:
            logger.error(f"Checksum verification failed: {e}")
            return False
    
    async def _update_cache(self, key: str, data: Any):
        """Update cache with new data."""
        if not self.config.enable_caching:
            return
        
        with self._cache_lock:
            # Check cache size limit
            if len(self._cache) >= self.config.max_cache_size:
                # Remove oldest entries
                sorted_cache = sorted(self._cache.items(), key=lambda x: x[1][0])
                for stale_key, _ in sorted_cache[:10]:  # Remove 10 oldest
                    del self._cache[stale_key]
            
            self._cache[key] = (time.time(), data)
    
    async def _get_cached_data(self, key: str) -> Optional[Any]:
        """Get data from cache if available and not expired."""
        if not self.config.enable_caching:
            return None
        
        with self._cache_lock:
            if key in self._cache:
                timestamp, data = self._cache[key]
                if time.time() - timestamp < self.config.cache_ttl:
                    return data
                else:
                    # Remove expired entry
                    del self._cache[key]
        
        return None
    
    async def _create_version_backup(self, key: str, data: Dict[str, Any]):
        """Create version backup for versioned storage."""
        if not self.config.enable_versioning:
            return
        
        try:
            version_key = f"{key}_{int(time.time() * 1000)}"
            version_path = self._storage_path / "versions" / f"{version_key}.json"
            
            await self._write_json_file(version_path, data)
            
            # Track versions
            with self._version_mutex:
                if key not in self._versions:
                    self._versions[key] = []
                self._versions[key].append(version_key)
                
                # Limit number of versions
                if len(self._versions[key]) > self.config.max_versions:
                    oldest_version = self._versions[key].pop(0)
                    oldest_path = self._storage_path / "versions" / f"{oldest_version}.json"
                    if oldest_path.exists():
                        oldest_path.unlink()
            
            logger.debug(f"Created version backup: {version_key}")
            
        except Exception as e:
            logger.warning(f"Failed to create version backup: {e}")
    
    async def _create_deletion_backup(self, key: str):
        """Create backup before deletion."""
        try:
            timestamp = int(time.time() * 1000)
            backup_key = f"{key}_backup_{timestamp}"
            
            # Copy current files to backup
            data_path = self._get_data_path(key)
            metadata_path = self._get_metadata_path(key)
            
            if data_path.exists() :
                backup_data_path = self._storage_path / "backups" / f"{backup_key}_data.json"
                shutil.copy2(data_path, backup_data_path)
            
            if metadata_path.exists():
                backup_metadata_path = self._storage_path / "backups" / f"{backup_key}_metadata.json"
                shutil.copy2(metadata_path, backup_metadata_path)
            
            logger.debug(f"Created deletion backup: {backup_key}")
            
        except Exception as e:
            logger.warning(f"Failed to create deletion backup: {e}")
    
    def _get_data_path(self, key: str) -> Path:
        """Get path for data file."""
        # Sanitize key for filesystem
        safe_key = "".join(c for c in key if c.isalnum() or c in "._-").rstrip()
        return self._storage_path / "data" / f"{safe_key}.json"
    
    def _get_metadata_path(self, key: str) -> Path:
        """Get path for metadata file."""
        safe_key = "".join(c for c in key if c.isalnum() or c in "._-").rstrip()
        return self._storage_path / "metadata" / f"{safe_key}_meta.json"
    
    async def _write_json_file(self, file_path: Path, data: Any) -> bool:
        """Write data to JSON file asynchronously."""
        try:
            # Ensure parent directory exists
            file_path.parent.mkdir(parents=True, exist_ok=True)
            
            # Write using aiofiles for async I/O
            async with aiofiles.open(file_path, 'w', encoding='utf-8') as f:
                await f.write(json.dumps(data, indent=2, sort_keys=True))
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to write JSON file: {file_path} - {e}")
            return False
    
    async def _read_json_file(self, file_path: Path) -> Optional[Any]:
        """Read data from JSON file asynchronously."""
        try:
            if not file_path.exists():
                return None
            
            async with aiofiles.open(file_path, 'r', encoding='utf-8') as f:
                content = await f.read()
                return json.loads(content)
                
        except Exception as e:
            logger.error(f"Failed to read JSON file: {file_path} - {e}")
            return None
    
    def _matches_pattern(self, key: str, pattern: str) -> bool:
        """Check if key matches pattern."""
        import fnmatch
        return fnmatch.fnmatch(key.lower(), pattern.lower())
    
    def get_stats(self) -> Dict[str, Any]:
        """Get storage statistics."""
        cache_hit_rate = (self._stats['cache_hits'] / 
                         (self._stats['cache_hits'] + self._stats['cache_misses']) * 100
                         if (self._stats['cache_hits'] + self._stats['cache_misses']) > 0 else 0)
        
        return {
            'reads': self._stats['reads'],
            'writes': self._stats['writes'],
            'total_operations': self._stats['total_operations'],
            'cache_hits': self._stats['cache_hits'],
            'cache_misses': self._stats['cache_misses'],
            'cache_hit_rate': cache_hit_rate,
            'compression_savings': self._stats['compression_savings'],
            'cache_size': len(self._cache),
            'storage_path': str(self._storage_path)
        }
    
    def clear_cache(self):
        """Clear storage cache."""
        with self._cache_lock:
            self._cache.clear()
        logger.info("Storage cache cleared")
    
    async def cleanup_storage(self, max_age_days: int = 30):
        """
        Cleanup old storage files.
        
        Args:
            max_age_days: Maximum age in days for files to keep
        """
        try:
            current_time = time.time()
            max_age_seconds = max_age_days * 24 * 3600
            
            for subdir in ['data', 'metadata', 'backups', 'versions']:
                dir_path = self._storage_path / subdir
                if not dir_path.exists():
                    continue
                
                for file_path in dir_path.glob("*.json"):
                    file_age = current_time - file_path.stat().st_mtime
                    if file_age > max_age_seconds:
                        file_path.unlink()
                        logger.debug(f"Deleted old file: {file_path}")
            
            logger.info(f"Storage cleanup completed (max age: {max_age_days} days)")
            
        except Exception as e:
            logger.error(f"Storage cleanup failed: {e}")
    
    def cleanup(self):
        """Cleanup storage resources."""
        self.clear_cache()
        self._file_locks.clear()
        logger.info("AsyncStorage cleaned up")


# Global storage instance (lazy initialization)
_storage_instance: Optional[AsyncStorage] = None
_storage_lock = threading.Lock()


def get_async_storage(config: Optional[StorageConfig] = None) -> AsyncStorage:
    """Get global async storage instance."""
    global _storage_instance
    
    if _storage_instance is None:
        with _storage_lock:
            if _storage_instance is None:
                if config is None:
                    # Default configuration
                    config = StorageConfig(
                        base_path=str(Path.home() / ".config" / "blender" / "vibe4d" / "async_storage")
                    )
                _storage_instance = AsyncStorage(config)
    
    return _storage_instance


def cleanup_async_storage():
    """Cleanup global storage instance."""
    global _storage_instance
    
    if _storage_instance:
        _storage_instance.cleanup()
        _storage_instance = None
