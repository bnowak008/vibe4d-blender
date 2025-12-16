"""
Snapshot manager for Vibe4D Blender addon.

Handles creation, restoration, and management of scene snapshots as .blend files.
"""

import json
import os
import shutil
import tempfile
import time
import uuid
from pathlib import Path
from typing import Dict, Optional, List, Tuple
from datetime import datetime, timezone

import bpy

from .logger import logger
from .storage import SecureStorage


class SnapshotManager:
    """Manages scene snapshots for checkpoint/revert functionality."""

    _instance: Optional['SnapshotManager'] = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if hasattr(self, '_initialized'):
            return
        self._initialized = True
        
        storage = SecureStorage()
        self.config_dir = storage.config_dir
        self.snapshots_dir = self.config_dir / "snapshots"
        self.manifest_file = self.snapshots_dir / "manifest.json"
        
        self.snapshots_dir.mkdir(parents=True, exist_ok=True)
        self._load_manifest()

    def _get_config_dir(self) -> Path:
        """Get the config directory, handling Flatpak sandboxing."""
        home = Path.home()
        
        is_flatpak = os.path.exists("/.flatpak-info")
        
        if is_flatpak:
            flatpak_config = home / ".var" / "app" / "org.blender.Blender" / "config" / "blender" / "vibe4d"
            return flatpak_config
        else:
            return home / ".config" / "blender" / "vibe4d"

    def _load_manifest(self) -> Dict[str, Dict]:
        """Load the manifest.json file."""
        if not self.manifest_file.exists():
            return {"version": 1, "snapshots": {}}
        
        try:
            with open(self.manifest_file, 'r') as f:
                data = json.load(f)
                if not isinstance(data, dict):
                    return {"version": 1, "snapshots": {}}
                if "snapshots" not in data:
                    data["snapshots"] = {}
                return data
        except Exception as e:
            logger.error(f"Failed to load manifest: {e}")
            return {"version": 1, "snapshots": {}}

    def _save_manifest(self, manifest: Dict) -> bool:
        """Save the manifest.json file atomically."""
        try:
            temp_file = None
            with tempfile.NamedTemporaryFile(
                mode='w',
                dir=self.snapshots_dir,
                prefix=".manifest.",
                suffix=".tmp",
                delete=False
            ) as temp_file:
                json.dump(manifest, temp_file, indent=2, ensure_ascii=False)
                temp_file.flush()
                os.fsync(temp_file.fileno())
                temp_file_path = temp_file.name

            shutil.move(temp_file_path, self.manifest_file)
            return True
        except Exception as e:
            logger.error(f"Failed to save manifest: {e}")
            return False

    def _rebuild_manifest(self) -> Dict[str, Dict]:
        """Rebuild manifest from .json metadata files."""
        manifest = {"version": 1, "snapshots": {}}
        
        for json_file in self.snapshots_dir.glob("*.json"):
            if json_file.name == "manifest.json":
                continue
            
            try:
                with open(json_file, 'r') as f:
                    metadata = json.load(f)
                    snapshot_id = metadata.get("snapshot_id")
                    if snapshot_id:
                        manifest["snapshots"][snapshot_id] = metadata
            except Exception as e:
                logger.warning(f"Failed to load metadata from {json_file}: {e}")
        
        return manifest

    def create_snapshot(self, message_id: str, description: str = "") -> Optional[str]:
        """
        Create a snapshot of the current Blender scene.
        
        Args:
            message_id: Unique identifier for the message this snapshot is associated with
            description: Optional description of the snapshot
            
        Returns:
            snapshot_id on success, None on failure
        """
        try:
            snapshot_id = f"snap_{int(time.time())}_{uuid.uuid4().hex[:8]}"
            blend_path = self.snapshots_dir / f"{snapshot_id}.blend"
            json_path = self.snapshots_dir / f"{snapshot_id}.json"
            
            scene_name = bpy.context.scene.name
            object_count = len(bpy.data.objects)
            timestamp = datetime.now(timezone.utc).isoformat()
            
            try:
                bpy.ops.wm.save_as_mainfile(filepath=str(blend_path), copy=True)
            except Exception as e:
                logger.error(f"Failed to save snapshot file: {e}")
                return None
            
            if not blend_path.exists():
                logger.error(f"Snapshot file was not created: {blend_path}")
                return None
            
            file_size = blend_path.stat().st_size
            
            metadata = {
                "snapshot_id": snapshot_id,
                "message_id": message_id,
                "timestamp": timestamp,
                "scene_name": scene_name,
                "object_count": object_count,
                "file_size_bytes": file_size,
                "description": description
            }
            
            try:
                with open(json_path, 'w') as f:
                    json.dump(metadata, f, indent=2)
            except Exception as e:
                logger.error(f"Failed to save snapshot metadata: {e}")
                blend_path.unlink()
                return None
            
            manifest = self._load_manifest()
            manifest["snapshots"][snapshot_id] = metadata
            self._save_manifest(manifest)
            
            logger.info(f"Created snapshot {snapshot_id} for message {message_id}")
            return snapshot_id
            
        except Exception as e:
            logger.error(f"Error creating snapshot: {e}")
            return None

    def restore_snapshot(self, snapshot_id: str) -> Tuple[bool, Optional[str]]:
        """
        Restore a snapshot by loading the .blend file.
        
        Args:
            snapshot_id: The snapshot ID to restore
            
        Returns:
            (success, error_message)
        """
        try:
            blend_path = self.snapshots_dir / f"{snapshot_id}.blend"
            
            if not blend_path.exists():
                return False, f"Snapshot file not found: {snapshot_id}"
            
            try:
                bpy.ops.wm.open_mainfile(filepath=str(blend_path))
                logger.info(f"Restored snapshot {snapshot_id}")
                return True, None
            except Exception as e:
                error_msg = str(e)
                logger.error(f"Failed to restore snapshot {snapshot_id}: {error_msg}")
                return False, error_msg
                
        except Exception as e:
            logger.error(f"Error restoring snapshot: {e}")
            return False, str(e)

    def get_snapshot_info(self, snapshot_id: str) -> Optional[Dict]:
        """Get metadata for a specific snapshot."""
        manifest = self._load_manifest()
        return manifest.get("snapshots", {}).get(snapshot_id)

    def list_snapshots(self, limit: int = 50) -> List[Dict]:
        """List snapshots sorted by timestamp (newest first)."""
        manifest = self._load_manifest()
        snapshots = list(manifest.get("snapshots", {}).values())
        
        def sort_key(snap):
            try:
                return datetime.fromisoformat(snap.get("timestamp", "")).timestamp()
            except:
                return 0.0
        
        snapshots.sort(key=sort_key, reverse=True)
        return snapshots[:limit]

    def delete_snapshot(self, snapshot_id: str) -> bool:
        """Delete a snapshot and its files."""
        try:
            blend_path = self.snapshots_dir / f"{snapshot_id}.blend"
            json_path = self.snapshots_dir / f"{snapshot_id}.json"
            
            deleted = False
            if blend_path.exists():
                blend_path.unlink()
                deleted = True
            if json_path.exists():
                json_path.unlink()
                deleted = True
            
            if deleted:
                manifest = self._load_manifest()
                if snapshot_id in manifest.get("snapshots", {}):
                    del manifest["snapshots"][snapshot_id]
                    self._save_manifest(manifest)
                logger.info(f"Deleted snapshot {snapshot_id}")
            
            return deleted
        except Exception as e:
            logger.error(f"Error deleting snapshot {snapshot_id}: {e}")
            return False

    def cleanup_old_snapshots(self, max_age_hours: int = 48, max_count: int = 100) -> int:
        """
        Clean up old snapshots.
        
        Args:
            max_age_hours: Remove snapshots older than this many hours
            max_count: Maximum number of snapshots to keep (after age filtering)
            
        Returns:
            Number of snapshots deleted
        """
        try:
            manifest = self._load_manifest()
            snapshots = manifest.get("snapshots", {})
            
            if not snapshots:
                return 0
            
            now = datetime.now(timezone.utc)
            max_age_seconds = max_age_hours * 3600
            deleted_count = 0
            
            snapshots_list = []
            for snapshot_id, metadata in snapshots.items():
                try:
                    timestamp_str = metadata.get("timestamp", "")
                    if timestamp_str:
                        timestamp = datetime.fromisoformat(timestamp_str)
                        age_seconds = (now - timestamp).total_seconds()
                        snapshots_list.append((snapshot_id, metadata, age_seconds))
                except Exception as e:
                    logger.warning(f"Invalid timestamp in snapshot {snapshot_id}: {e}")
                    snapshots_list.append((snapshot_id, metadata, float('inf')))
            
            for snapshot_id, metadata, age_seconds in snapshots_list:
                if age_seconds > max_age_seconds:
                    if self.delete_snapshot(snapshot_id):
                        deleted_count += 1
            
            remaining = self.list_snapshots(limit=max_count * 2)
            if len(remaining) > max_count:
                for snapshot in remaining[max_count:]:
                    snapshot_id = snapshot.get("snapshot_id")
                    if snapshot_id:
                        if self.delete_snapshot(snapshot_id):
                            deleted_count += 1
            
            if deleted_count > 0:
                logger.info(f"Cleaned up {deleted_count} old snapshots")
            
            return deleted_count
        except Exception as e:
            logger.error(f"Error cleaning up snapshots: {e}")
            return 0

    def get_storage_stats(self) -> Dict:
        """Get statistics about snapshot storage."""
        try:
            manifest = self._load_manifest()
            snapshots = manifest.get("snapshots", {})
            
            total_count = len(snapshots)
            total_size = 0
            timestamps = []
            
            for snapshot_id, metadata in snapshots.items():
                file_size = metadata.get("file_size_bytes", 0)
                total_size += file_size
                
                timestamp_str = metadata.get("timestamp", "")
                if timestamp_str:
                    try:
                        timestamps.append(datetime.fromisoformat(timestamp_str))
                    except:
                        pass
            
            oldest = min(timestamps) if timestamps else None
            newest = max(timestamps) if timestamps else None
            
            return {
                "total_count": total_count,
                "total_size_bytes": total_size,
                "total_size_mb": round(total_size / (1024 * 1024), 2),
                "oldest_timestamp": oldest.isoformat() if oldest else None,
                "newest_timestamp": newest.isoformat() if newest else None
            }
        except Exception as e:
            logger.error(f"Error getting storage stats: {e}")
            return {
                "total_count": 0,
                "total_size_bytes": 0,
                "total_size_mb": 0.0,
                "oldest_timestamp": None,
                "newest_timestamp": None
            }


snapshot_manager = SnapshotManager()

