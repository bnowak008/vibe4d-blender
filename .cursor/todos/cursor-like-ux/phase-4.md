# Phase 4: Settings Panel Redesign - Cursor-like UX

## Description
The current settings panel is functional but "looks really bad" (user words). It needs a complete visual overhaul to match the sleek, modern aesthetic of the new chat UI. It should be organized, spaced correctly, and use modern components.

## Phase Goals
- [x] Create a modular Settings architecture.
- [x] Redesign the UI with modern components.

## Detailed Tasks
- [x] **Architecture**
  - [x] Create `ui/advanced/settings/` package.
  - [x] Split `SettingsView` into modular components.
- [x] **Components**
  - [x] `SettingsGroup` (Container with Title and Border/Background).
  - [x] `SettingsRow` (Label + Control).
  - [x] `ModernToggle` (iOS/Cursor style toggle switch).
  - [x] `MaskedTextInput` (API key input with show/hide toggle).
- [x] **Layout Implementation**
  - [x] **Model Section:** Model selection (Dropdown), API Key (Masked Input with "Show" toggle).
  - [x] **System Section:** Custom Instructions (Large Text Area).
  - [x] **About Section:** Links, Version info.
- [x] **Styling**
  - [x] Use a consistent grid/list layout.
  - [x] Proper padding and margins (Cursor uses airy layouts).

## Dependencies
- None (can be done in parallel).

## Acceptance Criteria
- [x] Settings panel looks professional and aligned.
- [x] No more "cluttered" look.
- [x] All settings persist and function correctly.

## Memory
- 

