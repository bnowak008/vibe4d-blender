# Plan: Local LLM Support + Improvements

Status: APPROVED FOR IMPLEMENTATION (not started)
Branch: start from `openrouter` (5 commits ahead of origin/openrouter). Commit the
16-file working-tree cleanup FIRST (Phase 0).
UPDATE (pre-implementation survey): working tree is now CLEAN on `dev` (tracks
origin/dev) — the 16-file premise is stale; Phase 0 reduces to `python3 build.py`
rebuild + smoke-test on `dev` HEAD. NEW SCOPE per owner directive: this fork is a
different project now — ALL EmalakAI and Vibe4D identity references must be removed
(see new Phase 1.5; Phase 1's conditional Emalak-deletion bullet is unconditional).

Scope notes:
- The wire protocol is already OpenAI-compatible (`/chat/completions`, `/models`,
  SSE deltas, tool-call deltas, `delta.reasoning` handled at
  api/enhanced_openrouter_client.py:490). Local support = provider abstraction +
  gating/UX fixes, NOT a new protocol.
- Transport verified compatible: api/optimized_client.py `request()` (line 310)
  uses a `build_opener` that overrides only `https_open`, so plain `http://`
  falls through to urllib defaults (works for localhost). Request gzip is
  hard-disabled (`_should_compress` returns False, optimized_client.py:278-284).
  `data: [DONE]` is skipped harmlessly (no 'choices' key → early return,
  enhanced_openrouter_client.py:471-472). Stream-close fallback completion
  exists at enhanced_openrouter_client.py:441-448.

---

## Phase 0 — Stabilize the working tree (do first)

- [ ] Verify in Blender that the current uncommitted changes run clean
      (websocket client removal, error_recovery wiring, history auto-optimization):
      `dist/vibe4d.zip` rebuild via `python3 build.py`, install, smoke chat.
- [ ] Commit the 16 modified files as one coherent commit (or 2–3 logical ones:
      websocket-removal / error-recovery-wiring / history-optimization).
- [ ] Delete stale artifacts: root `__pycache__/test_phase3_*.pyc`, `.pytest_cache/`.
- [ ] Create feature branch `feat/local-llm` from `openrouter` HEAD.

## Phase 1 — Hygiene & dead-code removal (low risk, high value)

- [ ] Delete dead modules (verified zero importers):
  - utils/performance_autotuner.py (1196 lines; imports numpy+sklearn — would
    crash Blender's Python if ever imported)
  - utils/async_storage.py (768 lines; get_async_storage never called)
  - packages/websocket/ (vendored; only consumer api/websocket_client.py was
    already deleted in the working tree) — also removes most of the 76 MB zip
    weight contributed by fonts+websocket; re-measure after.
- [ ] Delete Emalak relics (UNCONDITIONAL per rebrand directive — was "ONLY IF";
      the ordering note below still applies; folded into Phase 1.5):
      PROGRESS: api/client.py + auth/ package DELETED (call sites rewired to a
      neutral HEAD https://openrouter.ai probe, verified live 200). Remaining:
      operators/auth.py + WM license/usage props, gated on 3.5/rename.
  - api/client.py (api.emalakai.com license/usage client) — BUT note it is used
    by no_connection_view.check_internet_connection (:283-299) and
    no_connection_view retry handler (:196-234); those call sites get replaced in
    Phase 3.5 first. Delete client.py + auth/ package + operators/auth.py +
    WindowManager license/usage props (ui/properties.py:217-310) AFTER that.
  - api/bridge.py + operators/bridge.py (legacy Chainlit bridge; unauthenticated
    localhost:8765 that returns the OpenRouter key via get_settings,
    bridge.py:196-260). Remove from operators/__init__.py:5,17.
- [ ] Rewrite .gitignore (currently 3 lines): add `dist/`, `.pytest_cache/`,
      `*.pyc`, `.agent/.data/`, keep `.idea`.
- [ ] Stop tracking dist/vibe4d.zip: `git rm --cached dist/vibe4d.zip`.
      (Optional, needs user approval: git-filter-repo to purge 76 MB from history.)
- [ ] Unify version string: bl_info (0,3,0) vs User-Agent 'Vibe4D-Blender-Addon/0.0.4'
      (api/client.py:48 — deleted with client) and 'Vibe4D-Blender-Addon/1.0'
      (api/optimized_client.py:329). Single VIBE4D_VERSION constant in __init__.py,
      referenced from optimized_client.

## Phase 1.5 — De-brand: remove EmalakAI + Vibe4D identity (fork rename)

Blocked on ONE decision: the new project name. Needs both a display label and a
case convention set: label `NewName`, lowercase namespace `newname`, class prefix
`NEWNAME_OT_/PT_/C_`.

- [ ] 1.5.0 Pick name/namespace (owner). Repo dir `vibe4d-blender` may stay (local
      path only) — but everything shipped/generated must change.
- [x] 1.5.1 EmalakAI (unconditional, ~4 sites) — DONE except operators/auth.py +
      WM props (gated on rename/3.5, listed at end):
  - api/client.py deleted (after Phase 3.5 replaces its call sites — order matters).
  - [x] no_connection_view.py: hardcoded `from vibe4d.api.client import api_client`
    fallback imports (:203-208 retry, :288-295 check_internet_connection) replaced
    by neutral HEAD https://openrouter.ai probe (upgrade to provider-aware probe in
    3.5). Also kills the literal `vibe4d` module name at 2 call sites.
  - [x] settings_view.py:966 `github.com/emalakai/vibe4d-blender` → GitHub link
    removed from links list + handler deleted (re-add when fork repo URL exists).
  - [x] api/client.py + [x] auth/ stub package deleted. operators/auth.py (opens
      vibe4d.com + upstream Discord invite), WM license/usage props
      (properties.py:217-310) and operators/bridge.py deletion remain gated on
      rename + 3.5.
- [ ] 1.5.2 Mechanical rename (scripted sed + review, ~35 files):
  - Identifiers: `VIBE4D_OT_*/VIBE4D_PT_*/VIBE4D_C*` class names + bl_idname
    strings, Scene/WM `vibe4d_*` property names (properties.py + ALL getattr/setattr
    string call sites — history_manager/executor/request_builder/instructions_manager
    use string literals), logger names (utils/logger.py + log_buffer.py:67-68 must
    change together or log capture silently dies), thread prefixes
    (async_compat.py:35,45), image datablock prefixes (viewport_button.py:105,
    image.py:172).
  - Branding: bl_info name/author/location/doc_url (`vibe4d.com` must go),
    bl_label/bl_category "Vibe4D", module docstrings "for Vibe4D addon", request
    metadata name/author (request_builder.py:148-161), User-Agent
    `Vibe4D-Blender-Addon/1.0` (optimized_client.py:329), temp file
    `vibe4d_last_request.json` (enhanced_openrouter_client.py:257).
  - CRITICAL lockstep: request_builder.py:111-126 finds the addon module by
    `bl_info['name']=='Vibe4D'` OR `'vibe4d' in module_name` — update matcher with
    the new name or version detection silently degrades.
  - tools_api.py: ~16 `>>> import vibe4d` doctest examples → new package import
    (public API name = installed package dir, see 1.5.3).
- [ ] 1.5.3 Package/artifacts: build.py addon_dir_name + zip name (:53,61) →
      `<newname>.zip`; dev_clean_install.sh (:8,56,65) config/addon dirs;
      no_connection_view & any other `from vibe4d...` fallback imports (grep the
      whole tree; dev scripts included).
- [ ] 1.5.4 Config-dir migration: ~/.config/blender/vibe4d → .../<newname>
      (storage.py:39-43, snapshot_manager.py:53-56, error_learning.py:22,
      history_manager.py:802, async_storage.py:755 — plus the Flatpak twin).
      First-run move-or-copy in SecureStorage._get_config_dir; MUST NOT lose
      openrouter.json (the user's API key) or settings/instructions/snapshots.
- [ ] 1.5.5 .blend compat decision: renamed Scene props load as absent in old
      files (Blender drops unknown IDs silently — chat history/model/instruction
      per-file state resets). Either ship a one-time load_post migration (old props
      registered temporarily as private `<ns>_legacy_*` mirrors) or explicitly
      accept per-file reset. Recommend: accept (dev fork), document in README.
- [ ] 1.5.6 Verify: `python3 -m compileall .`; grep -rIi 'vibe4d|emalak' must be
      clean outside this plan file; Blender register/unregister + smoke chat;
      check nothing references old bpy.ops IDs externally (keymaps, user macros).
- NOTE: Phase 2/3 bullets below still say `scene.vibe4d_model`,
      `VIBE4D_OT_enter_model`, `bpy.ops.vibe4d.enter_model`, etc. — implement them
      directly with the new names (pre-rename identifiers, not extra work).

## Phase 2 — Correctness bug fixes (pre-feature)

- [ ] **Custom instructions never sent (silent bug).** request_builder.py:173 and
      :747 read `vibe4d_custom_instructions` (plural — a CollectionProperty with
      `.enabled`/`.text` items that was never registered). Actual property is
      `vibe4d_custom_instruction` (singular StringProperty, ui/properties.py:163).
      getattr default `[]`/'' makes instructions silently empty in every request.
      Fix: in `_get_model_and_instructions` and `_get_enabled_instructions`, read the
      singular property (strip; single-element list if non-empty) and pass to
      system_message_generator (token_optimizer.py:97-99 already renders the list).
      Add a debug log of instruction char count.
- [ ] **Default model chaos** (first-run may 404):
  - request_builder.py:22 DEFAULT_MODEL = "openai/gpt-4o-mini"
  - settings_manager.py:30,49,89 default "gpt-5-mini" (NOT a valid OpenRouter id —
    OpenRouter ids are provider-prefixed)
  - manager.py:478 fallback "gpt-4o-mini" (also missing prefix)
  - model_selector.py:43-48 falls back to stale llm/models.py (Claude 3-era list)
  Fix: single DEFAULT_MODEL = "openai/gpt-4o-mini" constant used everywhere;
  refresh or regenerate llm/models.py fallback list (or drop it and show an empty
  state prompting key entry / model refresh).
- [ ] **Agent-loop guards in EnhancedOpenRouterClient**
  (api/enhanced_openrouter_client.py):
  - Add max tool-round counter (e.g. 12) enforced in `_continue_with_tool_results`
    (:762); on exceed, finish with a user-visible message instead of looping.
  - Remove the md5 request-dedup "cache" (:130-154, :176-182): returning a stale
    completion for a repeated prompt is wrong for an LLM client, and _pending_requests
    entries are the only bookkeeping. Delete `_get_request_fingerprint`,
    `_check_duplicate_request`, registration calls.
  - Preserve the real user prompt in continuations: `_continue_with_tool_results`
    (:775-790) sends literal "Continue" and drops the original user message.
    Store the original prompt on first send; rebuild messages as
    system + user(original prompt) + assistant(tool_calls) + tool results.
  - Stop rebuilding a full request each round (:775) just to get system msg+tools;
    cache both on first request of a user turn.
- [ ] Tool registry vs schema drift check: engine/tools.py:34-52 registers 17
      handlers (incl. api_introspect, aliases add_viewport_render/see_viewport);
      request_builder._get_blender_tools (:380-610) hand-writes the exposed schemas.
      Reconcile: either expose api_introspect or drop the handler; delete the dead
      `query` tool UI-format branch in enhanced_openrouter_client.py:666-672.

## Phase 3 — Local LLM provider abstraction (the feature)

Design: a `provider` dict {type: "openrouter" | "openai_compat", base_url, api_key,
model} in secure storage. openrouter = today's behavior, default. openai_compat =
any server speaking OpenAI HTTP (Ollama :11434/v1, LM Studio :1234/v1, llama.cpp
llama-server :8080/v1, vLLM :8000/v1).

- [ ] 3.1 **Storage** (utils/storage.py): add provider.json via existing
      `_atomic_write` pattern (see openrouter key methods :440-480):
      `save_provider_config()/load_provider_config()/clear_provider_config()`.
      Defaults: type=openrouter, base_url=https://openrouter.ai/api/v1,
      api_key=None (falls back to openrouter.json key when type=openrouter).
      Normalize base_url: strip trailing '/', require http(s)://, block 0.0.0.0.
- [ ] 3.2 **Client** (api/enhanced_openrouter_client.py):
  - Replace class constant BASE_URL (:64) with instance resolution:
    `self._resolve_base_url()` from provider config; keep OpenRouter default when
    no config. Update usages :223, :980, :1016.
  - Auth: skip/allow dummy `Authorization` when provider has no key (currently
    hard-fails at :166 and sends `Bearer {self.api_key}` :227).
  - Keep HTTP-Referer/X-Title headers only for OpenRouter (harmless either way).
  - Make `self.timeout` (:69, fixed 120s) provider-configurable (local CPU models
    can exceed 120s to first token); default 300s for openai_compat.
  - validate_api_key (:963): for openai_compat, treat reachable `/models` with any
    status <500 as "server ok"; never 401-block (many local servers ignore auth).
  - fetch_models (:1005): works unchanged for `/v1/models`; add local parsing —
    Ollama/LM Studio return {data:[{id,...}]} (already handled); mark
    supports_tools=None ("unknown") for local and let the picker show them anyway.
- [ ] 3.3 **Model picker** (operators/model_selector.py):
  - When provider is openai_compat: do NOT filter by supports_tools (:24-25) —
    local /models never advertises it and the list would be empty.
  - Add `VIBE4D_OT_enter_model` operator (bpy.ops.vibe4d.enter_model, StringProperty
    + invoke_props_dialog) for manual model ids; writes scene.vibe4d_model +
    settings_manager.save_settings.
  - Show tool-support as a hint only; real capability is per-model/per-server.
- [ ] 3.4 **Settings UI** (ui/advanced/views/settings_view.py): new "LLM Provider"
      section above the API key section (:539 area; follow the section pattern used
      by api_key_section_title / instruction_section_title :654 / links :702):
      - provider type toggle (OpenRouter | Local/OpenAI-compatible)
      - base URL TextInput (placeholder http://localhost:11434/v1)
      - optional API key TextInput (masked; only shown for remote)
      - "Test connection" button → background thread → probe `{base_url}/models`
        via optimized_http_client, status label like api_key_status pattern
        (:886-935 validate/save flow to copy).
      - persist via provider config from 3.1; on save, refresh model cache
        (operators.model_selector._cached_models reset + VIBE4D_OT_RefreshModels).
- [ ] 3.5 **Connection gating** (critical: offline local use must work):
  - no_connection_view.check_internet_connection (:283-299) currently POSTs
    api.emalakai.com/v1/license/verify — replace with provider-aware probe:
    openai_compat → GET {base_url}/models (5s timeout); openrouter → existing
    8.8.8.8-style ping or HEAD https://openrouter.ai (no more Emalak dependency).
  - Update ui_factory.check_and_handle_connectivity (:617-648),
    switch_to_appropriate_view_on_startup (:641-672: also treat valid provider
    config as 'has credentials' when key not required), no_connection_view retry
    handler (:196-234, drop the vibe4d_authenticated branch), manager.py:2764-2769.
  - Only then proceed with Phase 1's Emalak relic deletions.
- [ ] 3.6 **Auth view onboarding** (ui/advanced/views/auth_view.py): add a small
      "Use local model server instead" toggle/link that reveals endpoint input and
      skips key validation (call provider-aware validate from 3.2). Keep existing
      OpenRouter path as default.
- [ ] 3.7 **Request builder** (llm/request_builder.py build_openrouter_request :610):
  - Add `temperature` and `max_tokens` from provider config to the request dict
    (currently neither is ever sent; temperature is a dead README claim).
  - Local mode token budget: lower history cap (1500→config, default 750) and keep
    tool-result cap 300; optionally trim tool list harder
    (_select_tools_for_prompt :289 already subsets).
  - Add `stream_options: {"include_usage": true}` ONLY for openrouter (some local
    servers reject unknown fields — test on Ollama/LM Studio; omit on openai_compat).
- [ ] 3.8 **Compatibility validation matrix** (manual, from Blender or a REPL):
  - Ollama: `ollama serve`, base http://localhost:11434/v1; test qwen2.5-coder +
    llama3.1 tool calling; check SSE chunk boundaries + [DONE].
  - LM Studio local server (:1234/v1); llama.cpp llama-server (:8080/v1).
  - Confirm no Content-Encoding, tool_calls deltas accumulate correctly
    (_process_tool_call_delta :556), and stream-close fallback (:441) doesn't
    double-fire on_complete.
  - Write findings back into this file under "Validation log".

## Phase 4 — Secondary improvements (batch after feature lands)

- [ ] Chat storage out of .blend: history + base64 image_data live in
      Scene CollectionProperty (ui/properties.py:138-151) → bloats .blend files and
      is per-scene. Migrate to config-dir storage (utils/storage.py pattern);
      keep scene props as cache. Touch: utils/history_manager.py (840+ lines,
      recently changed — rebase carefully), operators/history.py, ui_factory.
- [ ] Rename SecureStorage→LocalConfigStorage OR move keys to `keyring` when
      importable (fallback plaintext) — storage.py:26,440-480 is plaintext JSON.
- [ ] Dedupe: operators/viewport_button.py vs ui/advanced/viewport_button.py;
      ui/panels.py vs ui/advanced/panels.py; manager._handle_auth_submit
      (manager.py:1651-1666, validates nothing — remove or delegate to auth_view).
- [ ] settings_manager.save_settings redundant keys (agent_model/ask_model/model/
      mode all identical, settings_manager.py:51-56) — collapse to {model, provider}.
- [ ] Run `black` deliberately once over api/ engine/ llm/ utils/ (files like
      api/client.py and engine/executor.py contain machine-mangled spacing
      `self .x`); commit as single formatting-only commit to keep history blameable.

## Phase 5 — Docs & guardrails

- [ ] README rewrite (currently documents deleted Chainlit architecture; no
      Vibe4D/EmalakAI/upstream mentions — Phase 1.5 identity):
      screenshots, OpenRouter onboarding, NEW local-server section (Ollama/LM Studio
      quickstart), tools list (match engine/tools.py registry), troubleshooting.
- [ ] Minimal test suite (none exists for our code): pytest, import-safe modules
      only (no bpy): api/streaming_parser.py SSE cases (including [DONE], CRLF,
      split-across-chunk JSON), engine/script_guard.py allow/deny, llm
      token estimation, provider config normalization from 3.1. Add `bun`-free
      CI later (GitHub Actions: python 3.11 matrix, compileall + pytest).
- [ ] bl_info version bump + changelog once Phase 3 ships.

## Risks / open questions

- Tool calling quality varies wildly with local models; keep OpenRouter as default
  provider. Consider an in-UI note recommending tool-capable models (qwen2.5-coder,
  hermes, llama-3.1-70b+).
- Phase 1 deletions depend on Phase 3.5 for the connectivity call sites — order
  matters; do 3.5 before deleting api/client.py.
- The 16 uncommitted files touch manager.py/storage.py/history_manager.py — the
  same files this plan edits. Land Phase 0 first to avoid conflicts.
- Chat-history migration (Phase 4.1) needs a one-time import path for existing
  in-.blend history.

## Validation log

(to be filled during implementation)
