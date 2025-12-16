# Phase 4: Hierarchy & Relationship Tools - Enhanced Scene Introspection

## Description

Add tools for understanding scene structure and relationships:
1. `scene_hierarchy` - Get the complete scene hierarchy (collections + object parent-child relationships)
2. `find_related` - Find related objects (by material, collection, parent, or other relationships)

These tools help the AI understand how the scene is organized, which is crucial for tasks like "move all the furniture to a new collection" or "find everything using the Wood material."

### Use Cases

- "Show me the scene structure" → `scene_hierarchy()`
- "What's the hierarchy of the Character armature?" → `scene_hierarchy(root_object="Character")`
- "What objects use the Metal material?" → `find_related(material="Metal")`
- "What's in the Props collection?" → `find_related(collection="Props")`
- "What are the children of Empty.001?" → `find_related(parent="Empty.001")`

## Phase Goals

- [x] Implement `scene_hierarchy` tool
- [x] Implement `find_related` tool
- [x] Design efficient hierarchy traversal
- [x] Add tool definitions to OpenRouter/OpenAI format
- [ ] Test both tools thoroughly

## Detailed Tasks

### Task 1: Design `scene_hierarchy` Tool

- [x] **Define parameters**
  ```python
  {
      "include_objects": true,    # Include object hierarchy within collections
      "include_hidden": false,    # Include hidden collections/objects
      "max_depth": 10,            # Maximum nesting depth
      "root_object": null,        # Optional: start from specific object
      "root_collection": null     # Optional: start from specific collection
  }
  ```

- [x] **Define return structure**
  ```python
  {
      "collections": {
          "Scene Collection": {
              "objects": ["Camera", "Light"],
              "children": {
                  "Characters": {
                      "objects": ["Armature", "Body", "Hair"],
                      "children": {}
                  },
                  "Props": {
                      "objects": ["Table", "Chair", "Lamp"],
                      "children": {}
                  }
              }
          }
      },
      "object_hierarchy": {
          "Armature": {
              "type": "ARMATURE",
              "children": {
                  "Body": {
                      "type": "MESH",
                      "children": {
                          "Hair": {"type": "MESH", "children": {}}
                      }
                  }
              }
          }
      },
      "orphan_objects": ["Cube.001"],  # Objects not in any collection
      "stats": {
          "total_collections": 3,
          "total_objects": 12,
          "max_depth": 3
      }
  }
  ```

- [x] **Consider compact format for large scenes**
  ```python
  # If > 100 objects, return summary instead
  {
      "collections_summary": ["Scene Collection (5 objs)", "Characters (10 objs)", ...],
      "top_level_objects": 15,
      "max_hierarchy_depth": 4,
      "note": "Scene too large for full hierarchy. Use root_collection or root_object to focus."
  }
  ```

### Task 2: Implement `scene_hierarchy` Tool

- [x] **Create `_scene_hierarchy_tool` method in `engine/tools.py`**
  ```python
  def _scene_hierarchy_tool(self, arguments: Dict[str, Any], context) -> Tuple[bool, Any]:
      """Get scene hierarchy of collections and objects."""
  ```

- [x] **Implement collection hierarchy builder**
  - [x] Create `_build_collection_tree` helper
  - [x] Start from scene collection or specified root
  - [x] Recursively build nested structure
  - [x] Include object names at each level
  - [x] Respect max_depth parameter
  - [x] Handle hidden collections based on include_hidden

- [x] **Implement object hierarchy builder**
  - [x] Create `_build_object_tree` helper
  - [x] Find root objects (no parent)
  - [x] Recursively build child relationships
  - [x] Include object type at each node
  - [x] Handle hidden objects based on include_hidden

- [x] **Implement focused hierarchy**
  - [x] If root_object specified, build tree from that object
  - [x] If root_collection specified, build tree from that collection
  - [x] Limit output size based on complexity

- [x] **Handle edge cases**
  - [x] Empty scene
  - [x] Circular references (shouldn't exist but handle gracefully)
  - [x] Very deep hierarchies
  - [x] Objects in multiple collections

### Task 3: Design `find_related` Tool

- [x] **Define parameters**
  ```python
  {
      "material": "Metal",        # Find objects using this material
      "collection": "Props",      # Find objects in this collection
      "parent": "Armature",       # Find children of this object
      "modifier_type": "SUBSURF", # Find objects with this modifier type
      "constraint_target": "Empty", # Find objects constrained to this target
      "limit": 50
  }
  ```

- [x] **Define return structure**
  ```python
  {
      "query": {"material": "Metal"},
      "results": [
          {"name": "Cube", "type": "MESH"},
          {"name": "Sphere", "type": "MESH"},
          ...
      ],
      "count": 5,
      "truncated": false
  }
  ```

### Task 4: Implement `find_related` Tool

- [x] **Create `_find_related_tool` method in `engine/tools.py`**
  ```python
  def _find_related_tool(self, arguments: Dict[str, Any], context) -> Tuple[bool, Any]:
      """Find objects related by material, collection, or hierarchy."""
  ```

- [x] **Implement material relationship finder**
  - [x] Create `_find_by_material` helper
  - [x] Iterate all objects
  - [x] Check material slots for matching material
  - [x] Return object names and types

- [x] **Implement collection relationship finder**
  - [x] Create `_find_by_collection` helper
  - [x] Get collection by name
  - [x] Return all objects in collection
  - [x] Optionally include child collections

- [x] **Implement parent relationship finder**
  - [x] Create `_find_children` helper
  - [x] Get parent object by name
  - [x] Return all direct children
  - [x] Optionally return all descendants

- [x] **Implement modifier type finder**
  - [x] Create `_find_by_modifier` helper
  - [x] Iterate objects
  - [x] Check for modifier of specified type
  - [x] Return matching objects

- [x] **Implement constraint target finder**
  - [x] Create `_find_by_constraint_target` helper
  - [x] Iterate objects
  - [x] Check constraints for target matching specified object
  - [x] Return matching objects

- [x] **Handle combined queries**
  - [x] Allow multiple filters (AND logic)
  - [x] Return objects matching all specified criteria

### Task 5: Register Tools

- [x] **Add to `ToolsManager.__init__`**
  ```python
  self.tools = {
      # ... existing tools ...
      'scene_hierarchy': self._scene_hierarchy_tool,
      'find_related': self._find_related_tool,
  }
  ```

- [x] **Add tool definitions to `_get_blender_tools` in request_builder.py**
  ```python
  {
      "type": "function",
      "function": {
          "name": "scene_hierarchy",
          "description": "Get the scene hierarchy showing collections and object parent-child relationships.",
          "parameters": {
              "type": "object",
              "properties": {
                  "include_hidden": {
                      "type": "boolean",
                      "description": "Include hidden collections and objects"
                  },
                  "root_object": {
                      "type": "string",
                      "description": "Focus on hierarchy starting from this object"
                  },
                  "root_collection": {
                      "type": "string",
                      "description": "Focus on hierarchy starting from this collection"
                  },
                  "max_depth": {
                      "type": "integer",
                      "description": "Maximum nesting depth to include (default 10)"
                  }
              },
              "required": []
          }
      }
  },
  {
      "type": "function",
      "function": {
          "name": "find_related",
          "description": "Find objects related by material, collection, parent, modifier, or constraint.",
          "parameters": {
              "type": "object",
              "properties": {
                  "material": {
                      "type": "string",
                      "description": "Find objects using this material"
                  },
                  "collection": {
                      "type": "string",
                      "description": "Find objects in this collection"
                  },
                  "parent": {
                      "type": "string",
                      "description": "Find children of this object"
                  },
                  "modifier_type": {
                      "type": "string",
                      "description": "Find objects with this modifier type (e.g., SUBSURF, MIRROR)"
                  },
                  "limit": {
                      "type": "integer",
                      "description": "Maximum results to return (default 50)"
                  }
              },
              "required": []
          }
      }
  }
  ```

### Task 6: Add Public API Functions

- [x] **Add to `api/tools_api.py`**
  ```python
  def scene_hierarchy(
      include_hidden: bool = False,
      root_object: Optional[str] = None,
      root_collection: Optional[str] = None,
      max_depth: int = 10
  ) -> Dict[str, Any]:
      """Get scene hierarchy of collections and objects."""
      
  def find_related(
      material: Optional[str] = None,
      collection: Optional[str] = None,
      parent: Optional[str] = None,
      modifier_type: Optional[str] = None,
      limit: int = 50
  ) -> Dict[str, Any]:
      """Find objects by relationship."""
  ```

- [x] **Update `api/__init__.py` exports**

### Task 7: Testing

- [ ] **Test `scene_hierarchy`**
  - [ ] Test with empty scene
  - [ ] Test with nested collections
  - [ ] Test with object hierarchy (parent-child)
  - [ ] Test with root_object parameter
  - [ ] Test with root_collection parameter
  - [ ] Test with include_hidden
  - [ ] Test with max_depth limit
  - [ ] Test with very large scene (performance)

- [ ] **Test `find_related`**
  - [ ] Test find by material
  - [ ] Test find by collection
  - [ ] Test find by parent
  - [ ] Test find by modifier type
  - [ ] Test with no results
  - [ ] Test with limit
  - [ ] Test with combined filters

## Dependencies

- [ ] Phases 1, 2, 3 should be complete
- [ ] `utils/json_utils.py` for serialization

## Acceptance Criteria

- [ ] `scene_hierarchy` correctly shows collection structure
- [ ] `scene_hierarchy` correctly shows object parent-child relationships
- [ ] `scene_hierarchy` handles large scenes gracefully (summary mode)
- [ ] `find_related` correctly finds by material
- [ ] `find_related` correctly finds by collection
- [ ] `find_related` correctly finds children
- [ ] `find_related` correctly finds by modifier type
- [ ] Both tools handle errors gracefully
- [ ] Performance is acceptable for scenes with 1000+ objects

## Memory

### Implementation Notes
- Collections: `context.scene.collection` is root, `col.children` for sub-collections
- Object parent: `obj.parent`, children: `obj.children`
- Visibility: collection has `hide_viewport`, object has `hide_get()`
- Objects can be in multiple collections via `obj.users_collection`

### Recursive Collection Builder
```python
def _build_collection_tree(self, collection, depth=0, max_depth=10):
    if depth >= max_depth:
        return {"truncated": True}
    
    result = {
        "objects": [obj.name for obj in collection.objects],
        "children": {}
    }
    
    for child_col in collection.children:
        result["children"][child_col.name] = self._build_collection_tree(
            child_col, depth + 1, max_depth
        )
    
    return result
```

### Recursive Object Tree Builder
```python
def _build_object_tree(self, obj, depth=0, max_depth=10):
    if depth >= max_depth:
        return {"type": obj.type, "truncated": True}
    
    result = {
        "type": obj.type,
        "children": {}
    }
    
    for child in obj.children:
        result["children"][child.name] = self._build_object_tree(
            child, depth + 1, max_depth
        )
    
    return result
```

### Material Usage Lookup
```python
def _find_by_material(self, material_name, context, limit=50):
    results = []
    for obj in context.scene.objects:
        if len(results) >= limit:
            break
        if obj.type in ('MESH', 'CURVE', 'SURFACE', 'META', 'FONT'):
            for slot in obj.material_slots:
                if slot.material and slot.material.name == material_name:
                    results.append({"name": obj.name, "type": obj.type})
                    break
    return results
```

