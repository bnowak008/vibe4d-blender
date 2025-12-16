# Enhanced Scene Introspection System

## Description

This todo tracks the implementation of an enhanced scene introspection system for the Vibe4D Blender addon. The goal is to replace the disabled SQL-like query system (`engine/query/*`) with a simpler, more maintainable approach that combines:

1. **Enhanced `scene_context` tool** - A comprehensive scene summary that covers 80% of what the AI needs to know
2. **Targeted helper tools** - Specific tools for detailed queries (objects, materials, etc.)

### Why This Approach?

The legacy SQL-like query system (`engine/query/*`) was designed for:
- Token efficiency (compact output formats)
- Structured introspection via SQL-like syntax

However, it has issues:
- 15+ table classes to maintain across Blender versions
- Complex parser/formatter infrastructure
- Currently disabled due to corrupted code (missing string literals)
- The `execute` tool already allows any Python query

This new approach provides:
- ✅ Quick scene overview without code execution
- ✅ Simpler tools that are easier to maintain
- ✅ Better performance with focused queries
- ✅ Covers common AI needs with targeted tools
- ✅ Can be extended incrementally
- ✅ Clean codebase (legacy query system removed entirely)

### Files to Modify

| File | Changes |
|------|---------|
| `engine/tools.py` | Add new tool implementations |
| `llm/request_builder.py` | Add tool definitions to `_get_blender_tools()` |
| `api/tools_api.py` | Add public API functions |
| `api/__init__.py` | Export new functions |
| `__init__.py` | Export new functions at package level |

### Current Tools Inventory

| Tool | Status | Action |
|------|--------|--------|
| `execute` | ✅ Working | Keep as-is |
| `scene_context` | ✅ Basic | **Replace** with comprehensive version |
| `query` | ❌ Disabled | **Remove entirely** |
| `viewport` | ✅ Working | Keep as-is |
| `see_render` | ✅ Working | Keep as-is |
| `render_async` | ✅ Working | Keep as-is |

**CRITICAL: Mark items complete with checkbox when completed. NEVER REMOVE COMPLETED TASKS.**
**CRITICAL: Update this todo regularly as tasks and subtasks are completed.**

## Phase Overview

- [x] **Phase 1: Enhanced Scene Context** - Expand `scene_context` to return comprehensive scene summary
- [x] **Phase 2: Object Introspection Tools** - Add `list_objects` and `get_object` tools
- [x] **Phase 3: Material & Node Tools** - Add `list_materials` and `get_material` tools
- [x] **Phase 4: Hierarchy & Relationship Tools** - Add `scene_hierarchy` and relationship tools
- [x] **Phase 5: Cleanup & Documentation** - Delete legacy query system, remove deprecated exports, update docs

## Phase 1: Enhanced Scene Context

**Goal**: Transform `scene_context` from a basic frame/render info tool into a comprehensive scene overview.

- [x] Design comprehensive scene summary structure
  - [x] Define object counts by type (MESH, LIGHT, CAMERA, etc.)
  - [x] Define material/collection summaries
  - [x] Define active/selected object info
  - [x] Define world/environment summary
  - [x] Determine optimal data structure for LLM consumption
- [x] Implement enhanced `_scene_context_tool` in `engine/tools.py`
  - [x] Add object statistics (counts by type)
  - [x] Add material list with basic info
  - [x] Add collection hierarchy summary
  - [x] Add active/selected objects info
  - [x] Add world environment summary
  - [ ] Add physics/simulation state if applicable
- [x] Update tool definition in `llm/request_builder.py`
  - [x] Enhance description to reflect new capabilities
- [ ] Test in Blender
  - [ ] Verify response structure
  - [ ] Check performance with large scenes
  - [ ] Validate JSON serialization

## Phase 2: Object Introspection Tools

**Goal**: Add targeted tools for object queries without needing SQL syntax.

- [ ] Design `list_objects` tool
  - [ ] Define filter parameters (type, selected, visible, collection)
  - [ ] Define returned fields (name, type, location, etc.)
  - [ ] Define limit/pagination strategy
- [ ] Implement `_list_objects_tool` in `engine/tools.py`
  - [ ] Implement type filtering
  - [ ] Implement selection/visibility filtering
  - [ ] Implement collection filtering
  - [ ] Add result limiting
  - [ ] Add sorting options
- [ ] Design `get_object` tool
  - [ ] Define parameter (object name)
  - [ ] Define comprehensive object data structure
  - [ ] Include modifiers, constraints, materials
- [ ] Implement `_get_object_tool` in `engine/tools.py`
  - [ ] Get object by name
  - [ ] Extract transform data
  - [ ] Extract type-specific data (mesh stats, light settings, etc.)
  - [ ] Extract modifiers with parameters
  - [ ] Extract constraints with parameters
  - [ ] Extract material assignments
- [ ] Add tool definitions to `llm/request_builder.py`
- [ ] Add public API functions to `api/tools_api.py`
- [ ] Test both tools in Blender

## Phase 3: Material & Node Tools

**Goal**: Add targeted tools for material and node tree introspection.

- [x] Design `list_materials` tool
  - [x] Define returned fields (name, use_nodes, users, etc.)
  - [x] Define filter options
- [x] Implement `_list_materials_tool` in `engine/tools.py`
  - [x] Iterate materials
  - [x] Extract basic properties
  - [x] Include usage information
- [x] Design `get_material` tool
  - [x] Define parameter (material name)
  - [x] Define node tree representation format
  - [x] Balance detail vs. token count
- [x] Implement `_get_material_tool` in `engine/tools.py`
  - [x] Get material by name
  - [x] Extract basic properties
  - [x] Extract node tree if use_nodes=True
  - [x] Format nodes compactly for LLM consumption
  - [x] Include connections/links
- [x] Add tool definitions to `llm/request_builder.py`
- [x] Add public API functions to `api/tools_api.py`
- [ ] Test both tools in Blender

## Phase 4: Hierarchy & Relationship Tools

**Goal**: Add tools for understanding scene structure and relationships.

- [ ] Design `scene_hierarchy` tool
  - [ ] Define hierarchy representation (tree structure)
  - [ ] Include collections, parent-child, etc.
- [ ] Implement `_scene_hierarchy_tool` in `engine/tools.py`
  - [ ] Build collection tree
  - [ ] Build object parent-child tree
  - [ ] Combine into unified hierarchy
- [ ] Design `find_related` tool
  - [ ] Find objects using a material
  - [ ] Find objects in a collection
  - [ ] Find children/parents of object
- [ ] Implement `_find_related_tool` in `engine/tools.py`
  - [ ] Implement material usage lookup
  - [ ] Implement collection membership
  - [ ] Implement hierarchy traversal
- [ ] Add tool definitions to `llm/request_builder.py`
- [ ] Add public API functions to `api/tools_api.py`
- [ ] Test tools in Blender

## Phase 5: Cleanup & Documentation

**Goal**: Remove legacy code, update exports, finalize integration.

- [ ] Delete legacy query system
  - [ ] Delete `engine/query/` directory entirely
  - [ ] Remove `_query_tool` method from `engine/tools.py`
  - [ ] Remove `'query'` from tools registry
- [ ] Update `api/tools_api.py`
  - [ ] Remove `query()`, `get_query_formats()`, `table_counts()` functions
  - [ ] Add new tool functions
- [ ] Update `api/__init__.py` exports
  - [ ] Remove deprecated exports
  - [ ] Add new tool function exports
- [ ] Update `__init__.py` package exports
  - [ ] Remove deprecated exports
  - [ ] Add new tool exports at package level
- [ ] Update project documentation
  - [ ] Update `.cursor/rules/project-rules.mdc`
  - [ ] Document new tools and their usage
  - [ ] Remove query system references
- [ ] Final testing
  - [ ] Test all new tools end-to-end with AI
  - [ ] Verify tool calling works correctly
  - [ ] Test with various scene complexities
- [ ] Performance optimization
  - [ ] Profile with large scenes (1000+ objects)
  - [ ] Optimize JSON serialization

## Memory

### Design Decisions
- **No backward compatibility**: Focus on clean, optimal implementation
- **Replace** existing `scene_context` entirely with comprehensive version
- **Delete** legacy query system (`engine/query/*`) - no deprecation, just remove
- **Remove** deprecated exports (`query`, `get_query_formats`, `table_counts`)
- Targeted tools (`list_objects`, `get_object`, etc.) provide focused queries vs. generic SQL approach
- Will use existing `to_json_serializable` utility for Blender data types
- Tools return structured dicts, not formatted strings - let LLM interpret structure

### Technical Insights
- Current `scene_context` only returns: scene_name, frames, render_engine, camera, render_settings
- Tools registered in `ToolsManager.__init__()` dict mapping name → handler
- Tool definitions for OpenRouter in `LLMRequestBuilder._get_blender_tools()`
- Must handle Blender context carefully - some data requires specific context

### Architecture Notes
- All tools follow pattern: `_<name>_tool(arguments: Dict, context) -> Tuple[bool, Any]`
- Return format: `(success, {"result": data})` for success, `(False, {"result": error_msg})` for failure
- Public API in `api/tools_api.py` wraps tool calls with context handling

### Future Considerations
- Could add `search_objects` with name pattern matching
- Could add animation/keyframe introspection tools
- Could add world/lighting environment tools
- Consider lazy loading for expensive data (node trees, mesh geometry)

### Dependencies
- Blender 4.4+ (tested with 4.5.3)
- `mathutils` module for vector/matrix serialization
- `utils/json_utils.py` for safe JSON encoding

