# Phase 2: Object Introspection Tools - Enhanced Scene Introspection

## Description

Add two targeted tools for object introspection:
1. `list_objects` - Query objects with filters (type, selection, visibility, collection)
2. `get_object` - Get detailed information about a specific object by name

These tools provide focused object queries without needing SQL syntax or Python code execution, making it easier for the AI to gather specific object information.

### Use Cases

- "What mesh objects are in the scene?" → `list_objects(type_filter="MESH")`
- "What's selected?" → `list_objects(selected_only=true)`
- "Tell me about the Cube object" → `get_object(name="Cube")`
- "What modifiers does Cube have?" → `get_object(name="Cube")` → examine modifiers array

## Phase Goals

- [x] Implement `list_objects` tool with filtering
- [x] Implement `get_object` tool with comprehensive object details
- [x] Add tool definitions to OpenRouter/OpenAI format
- [x] Add public API functions
- [ ] Test both tools thoroughly

## Detailed Tasks

### Task 1: Design `list_objects` Tool

- [x] **Define parameters**
  ```python
  {
      "type_filter": "MESH",      # Optional: filter by object type
      "selected_only": false,     # Optional: only selected objects
      "visible_only": false,      # Optional: only visible objects
      "collection": "MyCollection", # Optional: filter by collection
      "limit": 50                 # Optional: max results (default 50)
  }
  ```

- [x] **Define return structure**
  ```python
  {
      "objects": [
          {
              "name": "Cube",
              "type": "MESH",
              "location": [0, 0, 0],
              "visible": true,
              "selected": true,
              "parent": null,
              "collection": "Collection"
          },
          ...
      ],
      "count": 42,
      "filtered_count": 30,  # How many matched filters
      "truncated": false     # True if results exceeded limit
  }
  ```

- [x] **Define supported type filters**
  - MESH, CURVE, SURFACE, META, FONT, CURVES, POINTCLOUD
  - VOLUME, GPENCIL, ARMATURE, LATTICE, EMPTY
  - LIGHT, LIGHT_PROBE, CAMERA, SPEAKER

### Task 2: Implement `list_objects` Tool

- [x] **Create `_list_objects_tool` method in `engine/tools.py`**
  ```python
  def _list_objects_tool(self, arguments: Dict[str, Any], context) -> Tuple[bool, Any]:
      """List objects with optional filters."""
  ```

- [x] **Implement filter extraction**
  - [x] Extract `type_filter` (string or list of strings)
  - [x] Extract `selected_only` (bool)
  - [x] Extract `visible_only` (bool)
  - [x] Extract `collection` (string)
  - [x] Extract `limit` (int, default 50, max 200)

- [x] **Implement object iteration and filtering**
  - [x] Iterate `context.scene.objects`
  - [x] Apply type filter if specified
  - [x] Apply selection filter if specified
  - [x] Apply visibility filter if specified
  - [x] Apply collection filter if specified
  - [x] Respect limit parameter

- [x] **Implement object data extraction**
  - [x] Extract name, type
  - [x] Extract location (serialized)
  - [x] Extract visible/selected state
  - [x] Extract parent name
  - [x] Extract first collection name

- [x] **Handle edge cases**
  - [x] Empty scene
  - [x] No matches for filters
  - [x] Invalid type filter value
  - [x] Non-existent collection

### Task 3: Design `get_object` Tool

- [x] **Define parameters**
  ```python
  {
      "name": "Cube"  # Required: object name
  }
  ```

- [x] **Define return structure for generic object**
  ```python
  {
      "name": "Cube",
      "type": "MESH",
      "location": [0, 0, 0],
      "rotation": [0, 0, 0],      # Euler in degrees
      "scale": [1, 1, 1],
      "visible": true,
      "selected": true,
      "active": true,
      "parent": null,
      "children": ["Cube.001", "Cube.002"],
      "collections": ["Collection"],
      "modifiers": [...],
      "constraints": [...],
      "materials": ["Material"],
      "data": {...}               # Type-specific data
  }
  ```

- [x] **Define type-specific data structures**

  **MESH data:**
  ```python
  {
      "vertices": 8,
      "edges": 12,
      "faces": 6,
      "has_uv": true,
      "has_vertex_colors": false
  }
  ```

  **LIGHT data:**
  ```python
  {
      "light_type": "POINT",  # POINT, SUN, SPOT, AREA
      "energy": 1000,
      "color": [1, 1, 1],
      "shadow": true
  }
  ```

  **CAMERA data:**
  ```python
  {
      "camera_type": "PERSP",  # PERSP, ORTHO, PANO
      "focal_length": 50,
      "sensor_width": 36,
      "dof_enabled": false
  }
  ```

  **ARMATURE data:**
  ```python
  {
      "bones_count": 25,
      "bone_names": ["root", "spine", ...]
  }
  ```

- [x] **Define modifier structure**
  ```python
  {
      "name": "Subdivision",
      "type": "SUBSURF",
      "show_viewport": true,
      "show_render": true,
      "params": {
          "levels": 2,
          "render_levels": 3
      }
  }
  ```

- [x] **Define constraint structure**
  ```python
  {
      "name": "Track To",
      "type": "TRACK_TO",
      "enabled": true,
      "influence": 1.0,
      "target": "Empty"
  }
  ```

### Task 4: Implement `get_object` Tool

- [x] **Create `_get_object_tool` method in `engine/tools.py`**
  ```python
  def _get_object_tool(self, arguments: Dict[str, Any], context) -> Tuple[bool, Any]:
      """Get detailed object information by name."""
  ```

- [x] **Implement object lookup**
  - [x] Get object name from arguments
  - [x] Find object in `bpy.data.objects`
  - [x] Return error if not found

- [x] **Implement base property extraction**
  - [x] Name, type
  - [x] Transform (location, rotation, scale)
  - [x] Visibility, selection, active state
  - [x] Parent name
  - [x] Children names (list)
  - [x] Collection names (list)

- [x] **Implement modifier extraction**
  - [x] Create `_extract_object_modifiers` helper
  - [x] Extract name, type, viewport/render visibility
  - [x] Extract type-specific parameters for common modifiers:
    - [x] SUBSURF: levels, render_levels
    - [x] ARRAY: count, offset
    - [x] MIRROR: axes, merge
    - [x] BEVEL: width, segments
    - [x] SOLIDIFY: thickness, offset
    - [x] BOOLEAN: operation, object
    - [x] ARMATURE: object

- [x] **Implement constraint extraction**
  - [x] Create `_extract_object_constraints` helper
  - [x] Extract name, type, enabled, influence
  - [x] Extract target object name
  - [x] Extract type-specific parameters for common constraints

- [x] **Implement type-specific data extraction**
  - [x] Create `_extract_mesh_data` for MESH objects
  - [x] Create `_extract_light_data` for LIGHT objects
  - [x] Create `_extract_camera_data` for CAMERA objects
  - [x] Create `_extract_armature_data` for ARMATURE objects
  - [x] Handle other types with basic info

- [x] **Implement material extraction**
  - [x] Get material slots
  - [x] Extract material names

### Task 5: Register Tools

- [x] **Add to `ToolsManager.__init__`**
  ```python
  self.tools = {
      # ... existing tools ...
      'list_objects': self._list_objects_tool,
      'get_object': self._get_object_tool,
  }
  ```

- [x] **Add tool definitions to `_get_blender_tools` in request_builder.py**
  ```python
  {
      "type": "function",
      "function": {
          "name": "list_objects",
          "description": "List scene objects with optional filters for type, selection, visibility, or collection.",
          "parameters": {
              "type": "object",
              "properties": {
                  "type_filter": {
                      "type": "string",
                      "description": "Filter by object type: MESH, LIGHT, CAMERA, EMPTY, CURVE, ARMATURE, etc."
                  },
                  "selected_only": {
                      "type": "boolean",
                      "description": "Only return selected objects"
                  },
                  "visible_only": {
                      "type": "boolean",
                      "description": "Only return visible objects"
                  },
                  "collection": {
                      "type": "string",
                      "description": "Filter by collection name"
                  },
                  "limit": {
                      "type": "integer",
                      "description": "Maximum number of objects to return (default 50)"
                  }
              },
              "required": []
          }
      }
  },
  {
      "type": "function",
      "function": {
          "name": "get_object",
          "description": "Get detailed information about a specific object including transform, modifiers, constraints, and type-specific data.",
          "parameters": {
              "type": "object",
              "properties": {
                  "name": {
                      "type": "string",
                      "description": "Name of the object to get details for"
                  }
              },
              "required": ["name"]
          }
      }
  }
  ```

### Task 6: Add Public API Functions

- [x] **Add to `api/tools_api.py`**
  ```python
  def list_objects(
      type_filter: Optional[str] = None,
      selected_only: bool = False,
      visible_only: bool = False,
      collection: Optional[str] = None,
      limit: int = 50
  ) -> Dict[str, Any]:
      """List scene objects with optional filters."""
      
  def get_object(name: str) -> Dict[str, Any]:
      """Get detailed object information by name."""
  ```

- [x] **Update `api/__init__.py` exports**

### Task 7: Testing

- [ ] **Test `list_objects`**
  - [ ] Test with no filters (all objects)
  - [ ] Test with type_filter
  - [ ] Test with selected_only
  - [ ] Test with visible_only
  - [ ] Test with collection filter
  - [ ] Test with limit
  - [ ] Test with combined filters
  - [ ] Test with empty results
  - [ ] Test with invalid type_filter

- [ ] **Test `get_object`**
  - [ ] Test with MESH object
  - [ ] Test with LIGHT object
  - [ ] Test with CAMERA object
  - [ ] Test with object with modifiers
  - [ ] Test with object with constraints
  - [ ] Test with parented object
  - [ ] Test with non-existent object name

## Dependencies

- [ ] Phase 1 should be complete (enhanced scene_context provides context)
- [ ] `utils/json_utils.py` for serialization

## Acceptance Criteria

- [ ] `list_objects` correctly filters by type
- [ ] `list_objects` correctly filters by selection
- [ ] `list_objects` correctly filters by visibility
- [ ] `list_objects` correctly filters by collection
- [ ] `list_objects` respects limit parameter
- [ ] `get_object` returns comprehensive object data
- [ ] `get_object` includes type-specific data
- [ ] `get_object` includes modifiers with parameters
- [ ] `get_object` includes constraints with parameters
- [ ] Both tools handle errors gracefully
- [ ] AI can successfully use both tools

## Memory

### Implementation Notes
- Use `obj.select_get()` not `obj.select` for selection state
- Use `obj.visible_get()` for visibility (considers all factors)
- Collections: `obj.users_collection` returns all collections containing object
- Rotation in Euler degrees: `[math.degrees(r) for r in obj.rotation_euler]`

### Common Modifier Parameters
```python
MODIFIER_PARAMS = {
    'SUBSURF': ['levels', 'render_levels', 'subdivision_type'],
    'ARRAY': ['count', 'use_relative_offset', 'relative_offset_displace'],
    'MIRROR': ['use_axis', 'use_bisect_axis', 'mirror_object'],
    'BEVEL': ['width', 'segments', 'limit_method'],
    'SOLIDIFY': ['thickness', 'offset', 'use_rim'],
    'BOOLEAN': ['operation', 'object', 'solver'],
    'ARMATURE': ['object', 'use_vertex_groups'],
    'SHRINKWRAP': ['target', 'wrap_method'],
}
```

### Edge Cases
- Objects can be in multiple collections
- Objects can have no materials
- Armatures can have no bones
- Lights can have area shape (AREA type has size)

