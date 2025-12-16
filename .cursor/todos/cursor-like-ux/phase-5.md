# Phase 5: Polish & UX Refinements - Cursor-like UX

## Description
Final polish to make the experience feel "magical". Smooth animations, helpful tooltips, and a great onboarding experience.

## Phase Goals
- [x] Animations.
- [x] Syntax Highlighting.
- [x] Onboarding.

## Detailed Tasks
- [x] **Animations**
  - [x] Implement a simple animation system for `ui/advanced/` (e.g., `lerp` for positions).
  - [x] Animate the "Thinking" block opening/closing.
  - [x] Animate new messages sliding in (optional, but nice).
- [x] **Syntax Highlighting**
  - [x] Investigate if we can parse the code block content and apply color tags to keywords (e.g. `def`, `class`, `import`).
  - [x] Blender's `blf` (font drawing) supports color, but we'd need to manually position text segments.
  - [x] *MVP:* Just differentiate comments, strings, and keywords if easy.
- [x] **Onboarding / Empty State**
  - [x] Redesign the "Ready when you are" screen.
  - [x] Add "Suggestion chips" (e.g., "Create a cube", "Make a material").

## Dependencies
- All previous phases.

## Acceptance Criteria
- [x] UI feels responsive and fluid.
- [x] Empty state is helpful.
- [x] Code is readable.

## Memory
- 

