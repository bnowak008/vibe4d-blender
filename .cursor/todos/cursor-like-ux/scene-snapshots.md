# Scene Snapshot & Revert System

## Description
Implement a "revert to checkpoint" feature similar to Cursor's code restoration functionality. When a user sends a prompt, we capture a snapshot of the current Blender scene state. Users can then "revert" back to any previous message's state, restoring both the scene and truncating the chat history to that point.

**Goal:** Allow users to safely experiment with AI-generated changes knowing they can always go back to a known good state.

**Key Components:**
- SnapshotManager: Captures and restores Blender scene state as temporary `.blend` files ✅
- Bridge Commands: API for Chainlit to trigger snapshot/restore operations ✅
- Chainlit UI: Revert action buttons on assistant messages ✅

**Status:** Core functionality complete (Phases 1-3). Phases 4-6 are optional enhancements.

**Design Decisions:**
- Use `.blend` file saves for 100% accurate state capture (transforms, meshes, materials, animations, node trees, etc.)
- Snapshot created BEFORE user message is sent to LLM (captures "before" state)
- Revert restores scene AND truncates chat history to that checkpoint
- Auto-cleanup of old snapshots to manage disk space

---

## Phase 1: Core Infrastructure - SnapshotManager ✅

### Create `utils/snapshot_manager.py`
- [x] Define `SnapshotManager` class with singleton pattern
- [x] Implement storage path resolution (`~/.config/blender/vibe4d/snapshots/`)
- [x] Create directory structure if not exists on first use

### Snapshot Creation
- [x] Implement `create_snapshot(message_id: str, description: str = "") -> Optional[str]`
  - [x] Generate unique snapshot_id (timestamp + short UUID)
  - [x] Use `bpy.ops.wm.save_as_mainfile(filepath=path, copy=True)` to save without changing current file
  - [x] Handle edge case: user has unsaved changes (should still work with `copy=True`)
  - [x] Create metadata JSON with: snapshot_id, message_id, timestamp, scene_name, object_count, description
  - [x] Update manifest.json index
  - [x] Return snapshot_id on success, None on failure
  - [x] Add error handling and logging

### Snapshot Restoration
- [x] Implement `restore_snapshot(snapshot_id: str) -> Tuple[bool, Optional[str]]`
  - [x] Validate snapshot exists
  - [x] Use `bpy.ops.wm.open_mainfile(filepath=path)` to restore
  - [x] Handle missing file gracefully (snapshot may have been cleaned up)
  - [x] Return (success, error_message)
  - [x] Log restoration events

### Snapshot Management
- [x] Implement `get_snapshot_info(snapshot_id: str) -> Optional[Dict]`
  - [x] Return metadata from JSON file
- [x] Implement `list_snapshots(limit: int = 50) -> List[Dict]`
  - [x] Return list sorted by timestamp (newest first)
  - [x] Include metadata for each snapshot
- [x] Implement `delete_snapshot(snapshot_id: str) -> bool`
  - [x] Remove .blend and .json files
  - [x] Update manifest
- [x] Implement `cleanup_old_snapshots(max_age_hours: int = 48, max_count: int = 100)`
  - [x] Remove snapshots older than max_age_hours
  - [x] If still over max_count, remove oldest
  - [x] Log cleanup actions
- [x] Implement `get_storage_stats() -> Dict`
  - [x] Return total count, total size, oldest/newest timestamps

### Manifest Management
- [x] Design manifest.json schema:
  ```json
  {
    "version": 1,
    "snapshots": {
      "snap_123": {
        "message_id": "msg_abc",
        "timestamp": "2025-12-16T10:30:00Z",
        "scene_name": "Scene",
        "object_count": 15,
        "file_size_bytes": 1048576,
        "description": "Before: Create a red cube"
      }
    }
  }
  ```
- [x] Implement manifest read/write with file locking for safety
- [x] Handle manifest corruption gracefully (rebuild from .json files)

---

## Phase 2: Bridge Integration ✅

### Add Bridge Commands to `api/bridge.py`
- [x] Add `create_snapshot` command handler
  - [x] Accept args: `message_id`, `description` (optional)
  - [x] Execute on main thread via `bpy.app.timers.register()`
  - [x] Return `{status, snapshot_id, metadata}`
- [x] Add `restore_snapshot` command handler
  - [x] Accept args: `snapshot_id`
  - [x] Execute on main thread
  - [x] Return `{status, result/error}`
  - [x] Handle case where file doesn't exist
- [x] Add `list_snapshots` command handler
  - [x] Accept args: `limit` (optional, default 50)
  - [x] Return list of snapshot metadata
- [x] Add `delete_snapshot` command handler
  - [x] Accept args: `snapshot_id`
  - [x] Return success/failure
- [x] Add `get_snapshot_info` command handler
  - [x] Accept args: `snapshot_id`
  - [x] Return metadata or error

### Bridge Client Updates in `chainlit_app/app.py`
- [x] Add `BlenderBridgeClient.create_snapshot(message_id, description)` method
- [x] Add `BlenderBridgeClient.restore_snapshot(snapshot_id)` method
- [x] Add `BlenderBridgeClient.list_snapshots(limit)` method
- [x] Add `BlenderBridgeClient.delete_snapshot(snapshot_id)` method
- [x] Add `BlenderBridgeClient.get_snapshot_info(snapshot_id)` method

---

## Phase 3: Chainlit Integration ✅

### Snapshot Capture on User Message
- [x] In `@cl.on_message`, before sending to LLM:
  - [x] Generate a message_id for the user message
  - [x] Call `bridge_client.create_snapshot(message_id, user_message[:50])`
  - [x] Store `snapshot_id` in message metadata
  - [x] Handle snapshot failure gracefully (log warning, continue without snapshot)

### Message History with Snapshots
- [x] Update message history structure to include snapshot references:
  ```python
  {
    "role": "user",
    "content": "Create a red cube",
    "message_id": "msg_123",
    "snapshot_id": "snap_abc"  # scene state BEFORE this message
  }
  ```
- [x] Persist snapshot associations in session

### Revert Action UI
- [x] Research Chainlit action button API (`cl.Action`)
- [x] Add "↩ Revert to this point" action to assistant messages (appears after AI response)
- [x] Implement `@cl.action_callback("revert_to_snapshot")` handler:
  - [x] Get snapshot_id from action payload
  - [x] Show confirmation message: "⚠️ Restoring scene to checkpoint... This will remove all messages after this point."
  - [x] Call `bridge_client.restore_snapshot(snapshot_id)`
  - [x] On success:
    - [x] Truncate message_history to this message (exclusive)
    - [x] Update Chainlit UI to reflect truncated history
    - [x] Show success message: "✅ Scene restored to checkpoint. Chat history has been truncated to this point."
  - [x] On failure:
    - [x] Show error message with reason
    - [x] Suggest alternatives if snapshot is missing

### Visual Indicators
- [ ] Consider adding snapshot status to messages:
  - [ ] ✓ Snapshot available
  - [ ] ⚠ Snapshot expired/missing
- [ ] Show "Current" indicator on most recent message

---

## Phase 4: Robustness & Edge Cases (Partial)

### Error Handling
- [x] Handle Blender file open errors (corrupted file, version mismatch) - basic error handling implemented
- [ ] Handle disk full errors on snapshot creation - needs enhancement
- [x] Handle concurrent snapshot operations safely - uses atomic file operations
- [x] Graceful degradation if snapshot system fails (chat should still work)

### Edge Cases
- [ ] User manually saves/loads different .blend file during session
  - [ ] Snapshots from previous file become invalid
  - [ ] Detect file change and warn user
- [x] User switches Blender scenes during session
  - [x] Snapshots are scene-specific
  - [x] Track scene name in metadata
- [x] Blender crashes with orphaned snapshots
  - [x] Cleanup on next startup (runs on bridge start)
- [ ] Very large scenes (100MB+ .blend files)
  - [ ] Consider compression
  - [ ] Warn user about snapshot size
  - [ ] Configurable snapshot limit

### Startup/Shutdown Hooks
- [x] On addon startup: run `cleanup_old_snapshots()` via timer (runs on bridge start)
- [x] On bridge start: verify snapshots directory exists (created automatically)
- [ ] Periodic cleanup during long sessions (every hour?) - not implemented yet

---

## Phase 5: Polish & UX Enhancements

### Settings Integration
- [ ] Add snapshot settings to Chainlit settings UI:
  - [ ] Enable/disable automatic snapshots
  - [ ] Snapshot retention period (hours)
  - [ ] Maximum snapshot count
  - [ ] Show storage usage
- [ ] Persist settings via bridge to Blender storage

### User Feedback
- [ ] Show brief toast/notification when snapshot is created
- [ ] Show snapshot creation time on hover/tooltip
- [ ] Add keyboard shortcut for quick revert to last snapshot

### Performance Optimization
- [ ] Profile snapshot creation time for various scene sizes
- [ ] Consider async snapshot creation (don't block LLM call)
- [ ] Implement snapshot queue if creation is slow
- [ ] Add progress indicator for large scene snapshots

---

## Phase 6: Advanced Features (Future)

### Snapshot Browsing
- [ ] Dedicated "Snapshot History" view in Chainlit
- [ ] Preview snapshot metadata without restoring
- [ ] Compare current state to snapshot (object count diff)

### Partial Restore
- [ ] Restore specific objects only
- [ ] Restore materials only
- [ ] Restore camera/render settings only

### Export/Sharing
- [ ] Export snapshot as standalone .blend file
- [ ] Add notes/annotations to snapshots
- [ ] Tag important snapshots to prevent auto-cleanup

---

## Technical Considerations

### File Size Estimates
- Empty scene: ~800KB
- Simple scene (10 objects): ~1-2MB
- Medium scene (100 objects, textures): ~10-50MB
- Complex scene (1000+ objects, HDRIs): ~100MB+

### Storage Calculations
- 50 snapshots × 5MB average = 250MB
- 100 snapshots × 10MB average = 1GB
- Consider warning user when approaching limits

### Threading Considerations
- `.blend` file operations MUST run on main Blender thread
- Use `bpy.app.timers.register()` for all bpy operations
- Bridge request handlers wait on result queue with timeout

---

## Dependencies
- Phase 1 has no external dependencies
- Phase 2 depends on Phase 1 completion
- Phase 3 depends on Phase 2 completion
- Phases 4-6 can be done incrementally after Phase 3

## Acceptance Criteria ✅
- [x] User can send a message and a snapshot is automatically created
- [x] User can click "Revert" on any assistant message to restore that state
- [x] Scene is fully restored (objects, materials, transforms, animations)
- [x] Chat history is truncated to the revert point
- [x] Old snapshots are automatically cleaned up
- [x] System degrades gracefully if snapshots fail

---

## Memory

### Architecture Decisions
- Chose `.blend` file approach over undo system because:
  - Undo is linear (can't branch back to arbitrary points)
  - User's manual undos would interfere with snapshot positions
  - Undo depth is limited and configurable by user
  - `.blend` files capture 100% of scene state reliably

- Chose to snapshot BEFORE user message (not after) because:
  - User wants to revert to "before I asked for X"
  - If tool execution fails mid-way, snapshot is still valid
  - Matches Cursor's checkpoint mental model

### Technical Insights
- `bpy.ops.wm.save_as_mainfile(copy=True)` saves without changing current file path
- `bpy.ops.wm.open_mainfile()` will prompt for unsaved changes - may need to handle
- All bpy.ops calls must happen on main thread via timer
- Bridge HTTP handlers run on background thread - must queue work to main thread

### Future Considerations
- Could add "diff" view showing what changed between snapshots
- Could integrate with Blender's own version control/asset system in future
- Consider WebSocket for real-time snapshot status updates
- May want to exclude certain data from snapshots (e.g., baked simulations)

