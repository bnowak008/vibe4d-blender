# Phase 1: Enhanced Scene Context - Enhanced Scene Introspection

## Description

Transform the existing `scene_context` tool from a basic frame/render info provider into a comprehensive scene overview that gives the AI everything it needs to understand a scene at a glance. This is the highest-impact change as it addresses 80% of common scene introspection needs in a single tool call.

### Target State

Replace the existing basic `scene_context` with a comprehensive overview:
```python
{
    "scene_name": "Scene",
    "frame": {"current": 1, "start": 1, "end": 250, "fps": 24},
    "render": {
        "engine": "CYCLES",
        "resolution": [1920, 1080],
        "percentage": 100,
        "samples": 128
    },
    "camera": {"name": "Camera", "type": "PERSP", "focal_length": 50},
    "objects": {
        "total": 42,
        "by_type": {"MESH": 30, "LIGHT": 5, "CAMERA": 2, "EMPTY": 3, "CURVE": 2},
        "selected": ["Cube", "Sphere"],
        "active": "Cube"
    },
    "materials": {
        "total": 8,
        "names": ["Metal", "Glass", "Wood", "Fabric", ...]
    },
    "collections": {
        "total": 4,
        "names": ["Collection", "Lights", "Props", "Characters"]
    },
    "world": {
        "name": "World",
        "use_nodes": true,
        "background_type": "HDRI"  # or "COLOR" or "SKY"
    }
}
```

## Phase Goals

- [x] Design the comprehensive scene summary data structure
- [x] Implement all data extraction in `_scene_context_tool`
- [x] Optimize for performance with large scenes
- [ ] Test thoroughly in Blender

## Detailed Tasks

### Task 1: Design Data Structure

- [x] **Define scene summary schema**
  - [x] Document required fields and their types
  - [x] Ensure structure is LLM-friendly (flat where possible, nested only when semantic)
  - [x] Balance comprehensiveness with token efficiency
  - [x] Consider field naming for clarity (avoid abbreviations)

- [x] **Define object statistics structure**
  - [x] Total count
  - [x] Breakdown by type (MESH, LIGHT, CAMERA, EMPTY, CURVE, FONT, ARMATURE, etc.)
  - [x] Selected objects list (names only, limited to first 20)
  - [x] Active object name and type

- [x] **Define material summary structure**
  - [x] Total count
  - [x] List of material names (limited to first 30)
  - [ ] Optionally: materials with most users

- [x] **Define collection summary structure**
  - [x] Total count
  - [x] List of collection names
  - [ ] Active/visible collections

- [x] **Define world/environment structure**
  - [x] World name
  - [x] use_nodes status
  - [x] Background type detection (HDRI, solid color, procedural sky)

### Task 2: Implement Core Data Extraction

- [x] **Rewrite `_scene_context_tool` method**
  - [x] Replace existing implementation entirely
  - [x] Structure into logical groupings
  - [x] Add helper methods for each data section

- [x] **Implement `_get_object_statistics` helper**
  ```python
  def _get_object_statistics(self, context) -> Dict[str, Any]:
      """Get object counts and selection info."""
      # Count objects by type
      # Get selected object names (limit 20)
      # Get active object info
  ```
  - [x] Iterate `context.scene.objects` once
  - [x] Build type counter dict
  - [x] Extract selected objects efficiently
  - [x] Handle edge cases (no objects, no selection)

- [x] **Implement `_get_material_summary` helper**
  ```python
  def _get_material_summary(self) -> Dict[str, Any]:
      """Get material count and names."""
      # Iterate bpy.data.materials
      # Return count and name list
  ```
  - [x] Iterate `bpy.data.materials`
  - [x] Limit name list to reasonable size (30)
  - [x] Handle scenes with no materials

- [x] **Implement `_get_collection_summary` helper**
  ```python
  def _get_collection_summary(self, context) -> Dict[str, Any]:
      """Get collection hierarchy summary."""
      # Get scene collections
      # Return names and count
  ```
  - [x] Access `context.scene.collection` and children
  - [x] Build flat list of collection names
  - [x] Handle nested collections

- [x] **Implement `_get_world_summary` helper**
  ```python
  def _get_world_summary(self, context) -> Dict[str, Any]:
      """Get world/environment info."""
      # Check context.scene.world
      # Detect background type from node tree
  ```
  - [x] Check if world exists
  - [x] Detect background type (HDRI vs color vs sky)
  - [x] Extract basic world properties

- [x] **Implement `_get_camera_info` helper**
  ```python
  def _get_camera_info(self, context) -> Dict[str, Any]:
      """Get active camera details."""
      # Get camera object and data
      # Return type, focal length, sensor size
  ```
  - [x] Handle no camera case
  - [x] Extract camera data properties
  - [x] Include DOF info if enabled

### Task 3: Integration & Optimization

- [x] **Update main `_scene_context_tool` method**
  - [x] Call all helper methods
  - [x] Combine into final response structure
  - [x] Wrap in try/except for robustness
  - [x] Use `to_json_serializable` for Blender types

- [x] **Performance optimization**
  - [x] Single pass over objects for statistics
  - [x] Avoid repeated `bpy.data` access
  - [x] Limit list sizes to prevent huge responses
  - [ ] Consider caching for rapid successive calls (optional)

- [x] **Error handling**
  - [x] Handle missing world gracefully
  - [x] Handle empty scene
  - [x] Handle unusual object types
  - [x] Log warnings for edge cases

### Task 4: Update Tool Definition

- [x] **Update `_get_blender_tools` in request_builder.py**
  - [x] Enhance tool description to reflect new capabilities
  - [x] Keep parameters empty (no arguments needed)
  ```python
  {
      "type": "function",
      "function": {
          "name": "scene_context",
          "description": "Get comprehensive scene overview including object counts by type, materials, collections, camera settings, render configuration, and world environment.",
          "parameters": {"type": "object", "properties": {}, "required": []}
      }
  }
  ```

### Task 5: Testing

- [ ] **Unit testing (manual in Blender)**
  - [ ] Test with empty scene
  - [ ] Test with simple scene (default cube)
  - [ ] Test with complex scene (many objects, materials)
  - [ ] Test with no camera
  - [ ] Test with no world

- [ ] **Performance testing**
  - [ ] Test with 100 objects
  - [ ] Test with 1000 objects
  - [ ] Test with 10000 objects (if feasible)
  - [ ] Measure response time

- [ ] **Integration testing**
  - [ ] Test via AI chat interface
  - [ ] Verify AI can interpret the response
  - [ ] Check for JSON serialization issues

## Dependencies

- [ ] Existing `scene_context` tool must remain functional during development
- [ ] `utils/json_utils.py` must handle all Blender types

## Acceptance Criteria

- [ ] Scene context returns all data sections
- [ ] Response includes: objects, materials, collections, world, camera, render, frame
- [ ] Object counts are accurate
- [ ] Selected/active objects are correctly identified
- [ ] Response time < 100ms for scenes with < 1000 objects
- [ ] No JSON serialization errors
- [ ] AI can successfully use enhanced data in conversations

## Memory

### Implementation Notes
- Keep helper methods as class methods on `ToolsManager` for access to `self`
- Use generator expressions where possible for memory efficiency
- Object type constants: 'MESH', 'CURVE', 'SURFACE', 'META', 'FONT', 'CURVES', 'POINTCLOUD', 'VOLUME', 'GPENCIL', 'ARMATURE', 'LATTICE', 'EMPTY', 'LIGHT', 'LIGHT_PROBE', 'CAMERA', 'SPEAKER'

### Example Implementation Snippet
```python
def _get_object_statistics(self, context) -> Dict[str, Any]:
    type_counts = {}
    selected_names = []
    
    for obj in context.scene.objects:
        obj_type = obj.type
        type_counts[obj_type] = type_counts.get(obj_type, 0) + 1
        
        if obj.select_get() and len(selected_names) < 20:
            selected_names.append(obj.name)
    
    active_obj = context.active_object
    
    return {
        "total": len(context.scene.objects),
        "by_type": type_counts,
        "selected": selected_names,
        "active": active_obj.name if active_obj else None
    }
```

### World Background Type Detection
```python
def _detect_background_type(self, world) -> str:
    if not world.use_nodes or not world.node_tree:
        return "COLOR"
    
    for node in world.node_tree.nodes:
        if node.type == 'TEX_ENVIRONMENT':
            return "HDRI"
        elif node.type == 'TEX_SKY':
            return "SKY"
        elif node.type == 'BACKGROUND':
            # Check if connected to image texture
            for link in world.node_tree.links:
                if link.to_node == node and link.from_node.type == 'TEX_ENVIRONMENT':
                    return "HDRI"
    
    return "COLOR"
```

