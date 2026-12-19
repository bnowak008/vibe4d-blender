# Plan: Local LLM Support + Improvements

Status: PHASES 0, 1, 1.5, 2 COMPLETE (2026-12-18). PHASE 3 CODE-COMPLETE +
offline-validated (2026-12-18, see Validation log): only the live Ollama/LM Studio
matrix (3.8 hardware half) and the manual Blender smoke of the new Settings
section remain. Next: Phase 4 (or first live local-server chat round-trip).
Branch: all work directly on `dev` per owner ("stay on this branch"); the old
openrouter/feat-branch premise below is superseded. Historical: Phase 1.5
(de-brand, Vibe4D → Kiln) executed in ac9cef3 + febaa52.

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

## Phase 0 — Stabilize the working tree (do first) — COMPLETE 2026-12-18

- [x] `python3 build.py` rebuild verified clean (2026-12-18): `dist/kiln.zip`,
      correct `kiln/` structure. The 16-file cleanup was committed and merged
      into `dev`; tree clean before Phase 1.5.
- [x] Commit the 16 modified files — DONE (pre-Phase-1.5).
- [x] Delete stale artifacts (2026-12-18): root `__pycache__/test_phase3_*.pyc`
      (already gone), `.pytest_cache/`, and leftover `auth/` dir removed.
- [x] ~~Create feature branch `feat/local-llm` from `openrouter` HEAD~~
      SUPERSEDED: owner directive — work directly on `dev`.
- [x] MANUAL Blender smoke (also completes 1.5.6's manual part): installed
      `dist/kiln.zip` in Blender 5.2, enabled "Kiln", panel + auth view render
      (owner screenshot 2026-12-18). Chat round-trip WAIVED by owner decision
      (would require an OpenRouter key; Phase 3 replaces that gate with local
      Ollama) — first real chat test moves to Phase 3 validation.
      ATTEMPT 1 (Blender 5.2, 2026-12-18): enable FAILED — `cannot import name
      'get_logger' from kiln.utils.logger` (error_recovery.py:19 +
      thread_safe_ui.py:19 call a nonexistent logger API). FIXED: get_logger()
      added to utils/logger.py (returns the AddonLogger singleton). Static
      import-name sweep (ast checker over all relative imports) then found only
      guarded/latent issues — see Phase 2 "smoke-test findings".
      ATTEMPT 2 (Blender 5.2, 2026-12-18, after full restart): SUCCESS — addon
      enables, Kiln panel renders, auth view shows (screenshot). Verified zip
      vs installed tree byte-list identical (143/143). REMAINING SMOKE PART:
      actual chat round-trip — WAIVED by owner 2026-12-18, deferred to Phase 3
      (local Ollama provider) validation.

## Phase 1 — Hygiene & dead-code removal (low risk, high value) — COMPLETE 2026-12-18

- [x] Delete dead modules (re-verified zero importers, then `git rm`):
  - utils/performance_autotuner.py (1196 lines; numpy+sklearn imports)
  - utils/async_storage.py (768 lines; get_async_storage had no callers;
    utils/async_compat.py stays — used by ui/advanced/thread_safe_ui.py)
  - packages/websocket/ — deleted in full. Actual zip-weight culprit was
    docs/media GIFs (72 MB), not websocket (504 KB): fixed by excluding
    `docs/` in build.py. Result: kiln.zip 78.6 MB/180 files → 3.1 MB/143 files
    (fonts/ kept — loaded at runtime by unified_styles.py).
- [x] Delete Emalak relics (ac9cef3): api/client.py + auth/ package deleted,
      probes neutralized. NOTE: utils/error_explanations.py is NOT dead —
      imported by ui/advanced/manager.py:1218; removed from any dead list.
- [x] api/bridge.py + operators/bridge.py DELETED (unauthenticated localhost:8765
      exposing the OpenRouter key via get_settings); unregistered from
      operators/__init__.py (import + classes.extend lines). No remaining
      start_bridge/chainlit references anywhere.
- [x] Rewrote .gitignore: `__pycache__/`, `*.pyc`, `*.pyo`, `dist/`, `.idea/`,
      `.vscode/`, `.pytest_cache/`, `.DS_Store`, `.agent/.data/` (plans stay tracked).
- [x] dist/vibe4d.zip: `git rm` (full removal — stale pre-rename artifact;
      kiln.zip supersedes it). Also untracked 16 tracked `*.pyc` files
      (engine/__pycache__/, packages/websocket/tests/__pycache__/).
      (Optional, still open, needs user approval: git-filter-repo to purge the
      76 MB blobs from history.)
- [x] Unify version string: KILN_VERSION = "0.3.0" in __init__.py (defined
      before `from . import api`; bl_info stays a literal tuple per Blender
      requirement); api/optimized_client.py User-Agent now
      `Kiln-Blender-Addon/{KILN_VERSION}` with import fallback.
- Still gated on Phase 3.5/rename leftovers: operators/auth.py remainder
      (kiln.clear_network_error only) + WM license/usage props
      (ui/properties.py:217-310).

## Phase 1.5 — De-brand: remove EmalakAI + Vibe4D identity (fork rename)

NAME DECIDED (owner delegated): **Kiln** — a kiln fires on your own machine
(local-first fit) and the ceramics/sculpting motif suits Blender. Conventions:
label `Kiln`, namespace `kiln` (bpy.ops.kiln.*, scene.kiln_*, ~/.config/blender/
kiln, dist/kiln.zip, `import kiln`), class prefix `KILN_OT_/PT_/C_`.

- [x] 1.5.0 Done — see conventions above. Repo dir `vibe4d-blender` stays (local
      path only). bl_info: author Brent Nowak, doc_url cleared (no site yet),
      description "Local-first AI assistant for Blender (local LLM servers;
      OpenRouter optional)".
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
- [x] 1.5.2 DONE — global sed (VIBE4D→KILN, Vibe4D→Kiln, vibe4d→kiln) over every
      tracked text file (git ls-files *.py/*.sh/*.md/*.mdc/*.json, minus .agent;
      docs/media binaries untouched). Result: 34 bl_idnames `kiln.*`, KILN_*
      classes, ~40 Scene/WM kiln_* props, logger names changed in lockstep
      (logger.py + log_buffer.py:67-68), thread prefixes, image datablock prefixes,
      User-Agent Kiln-Blender-Addon/1.0, request metadata Kiln/Kiln Team, temp
      file kiln_last_request.json, request_builder.py:111-126 matcher now
      'Kiln'/'kiln' (lockstep with bl_info + package name), tools_api.py doctest
      examples `import kiln`. Bonus: removed the entire "Vibe4D links" block from
      settings_view (Website/Twitter/Discord links + handlers) and the
      open_discord/open_website ops from operators/auth.py (upstream Discord
      invite + vibe4d.ai). Sed details that were relevant per category:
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
- [x] 1.5.3 DONE — build.py → dist/kiln.zip, addon_dir_name 'kiln' (:53,61);
      dev_clean_install.sh paths + prompts; no `from vibe4d...` fallback imports
      remain (grep-verified).
- [x] 1.5.4 DONE — SecureStorage._migrate_legacy_config_dir (utils/storage.py,
      runs in __init__ before mkdir, covers Flatpak twin via config_dir.parent):
      moves every item from ~/.config/blender/vibe4d into .../kiln, never
      overwrites existing files, removes the old dir when emptied, non-fatal on
      error. openrouter.json (API key) + settings/instructions/snapshots migrate.
      error_learning.py learned_errors.json and the archives dir
      (history_manager.py:802, user_resource('CONFIG')/kiln/archives) are
      best-effort/recreatable — not migrated. NOTE: the literal 'vibe4d' in
      storage.py migration code is the ONLY allowed reference left.
- [x] 1.5.5 DECIDED: accept per-file .blend reset (dev fork; no legacy-prop shim).
      Old files load with kiln_* props absent — chat history/model/instruction
      per-file state starts fresh. Document in README (Phase 5).
- [x] 1.5.6 VERIFIED (automated): compileall clean; grep -rIi 'vibe4d|emalak' is
      clean across ALL tracked files except storage.py migration code and this
      plan; stale .cursor todo docs neutralized. Manual part DONE 2026-12-18:
      register (enable) verified in Blender 5.2 with panel render; smoke chat
      waived with Phase 0 (see above); keymap/macro audit — no user-reported
      stale bpy.ops.vibe4d.* breakage after rename (fork is personal-use).
- [ ] 1.5.7 Binary brand art still upstream-era: ui/advanced/icons/logo.png,
      logo_white.png, logo_tool.png (logo_tool.png is the floating chat button,
      viewport_button.py:101 — the pink glyph visible in-panel). Text-only sed
      never touched binaries. OWNER INPUT NEEDED: replacement Kiln logo art
      (square PNG, ~256px, + white variant) or approval to generate one.
- NOTE: this file was written pre-rename; wherever Phase 2/3 bullets say
      `scene.vibe4d_model`, `VIBE4D_OT_enter_model`, `bpy.ops.vibe4d.enter_model`,
      `VIBE4D_VERSION` etc., the code now uses the kiln equivalents — implement
      those items directly against kiln_* names.

## Phase 2 — Correctness bug fixes (pre-feature) — COMPLETE 2026-12-18

- [x] **Smoke-test findings (2026-12-18, static import-name sweep).** Two
      committed-but-broken features wired to nonexistent APIs (both swallowed
      by try/except, so they degrade silently — check console for these errors):
  - utils/error_recovery.py:527/:541 lazy-import `repair_storage` /
    `reset_storage` from utils/storage.py — neither exists, so STORAGE_REPAIR
    and STORAGE_RESET recovery actions always fail. Implement them on the
    SecureStorage API or rewire the actions.
  - ui/advanced/manager.py:3166 imports `components.render_progress.
    RenderProgressComponent` — module doesn't exist, so the render-progress
    overlay never appears (guarded; logs "Error creating render progress
    component").
  - FIXED same day: get_logger missing from utils/logger.py (broke addon
    enable outright).

- [x] **Custom instructions never sent (silent bug).** request_builder.py:173 and
      :747 read `vibe4d_custom_instructions` (plural — a CollectionProperty with
      `.enabled`/`.text` items that was never registered). Actual property is
      `vibe4d_custom_instruction` (singular StringProperty, ui/properties.py:163).
      getattr default `[]`/'' makes instructions silently empty in every request.
      Fix: in `_get_model_and_instructions` and `_get_enabled_instructions`, read the
      singular property (strip; single-element list if non-empty) and pass to
      system_message_generator (token_optimizer.py:97-99 already renders the list).
      Add a debug log of instruction char count.
- [x] **Default model chaos** (first-run may 404):
  - request_builder.py:22 DEFAULT_MODEL = "openai/gpt-4o-mini"
  - settings_manager.py:30,49,89 default "gpt-5-mini" (NOT a valid OpenRouter id —
    OpenRouter ids are provider-prefixed)
  - manager.py:478 fallback "gpt-4o-mini" (also missing prefix)
  - model_selector.py:43-48 falls back to stale llm/models.py (Claude 3-era list)
  Fix: single DEFAULT_MODEL = "openai/gpt-4o-mini" constant used everywhere;
  refresh or regenerate llm/models.py fallback list (or drop it and show an empty
  state prompting key entry / model refresh).
- [x] **Agent-loop guards in EnhancedOpenRouterClient**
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
- [x] Tool registry vs schema drift check: engine/tools.py:34-52 registers 17
      handlers (incl. api_introspect, aliases add_viewport_render/see_viewport);
      request_builder._get_blender_tools (:380-610) hand-writes the exposed schemas.
      Reconcile: either expose api_introspect or drop the handler; delete the dead
      `query` tool UI-format branch in enhanced_openrouter_client.py:666-672.

## Phase 3 — Local LLM provider abstraction (the feature)

Design: a `provider` dict {type: "openrouter" | "openai_compat", base_url, api_key,
model} in secure storage. LOCAL-FIRST per owner directive: openai_compat is the
focus and the default; openrouter remains fully supported (key flow unchanged),
just no longer the assumed default. openai_compat =
any server speaking OpenAI HTTP (Ollama :11434/v1, LM Studio :1234/v1, llama.cpp
llama-server :8080/v1, vLLM :8000/v1).

- [x] 3.1 **Storage** (utils/storage.py): add provider.json via existing
      `_atomic_write` pattern (see openrouter key methods :440-480):
      `save_provider_config()/load_provider_config()/clear_provider_config()`.
      Defaults (local-first): type=openai_compat,
      base_url=http://localhost:11434/v1 (Ollama), api_key=None; when
      type=openrouter, fall back to the openrouter.json key as today.
      Normalize base_url: strip trailing '/', require http(s)://, block 0.0.0.0.
- [x] 3.2 **Client** (api/enhanced_openrouter_client.py):
  - Replace class constant BASE_URL (:64) with instance resolution:
    `self._resolve_base_url()` from provider config; with no saved config resolve
    to the LOCAL default (Ollama URL from 3.1), not OpenRouter (local-first).
    Update usages :223, :980, :1016.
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
- [x] 3.3 **Model picker** (operators/model_selector.py):
  - When provider is openai_compat: do NOT filter by supports_tools (:24-25) —
    local /models never advertises it and the list would be empty.
  - Add `VIBE4D_OT_enter_model` operator (bpy.ops.vibe4d.enter_model, StringProperty
    + invoke_props_dialog) for manual model ids; writes scene.vibe4d_model +
    settings_manager.save_settings.
  - Show tool-support as a hint only; real capability is per-model/per-server.
- [x] 3.4 **Settings UI** (ui/advanced/views/settings_view.py): new "LLM Provider"
      section above the API key section (:539 area; follow the api_key_section_title
      section pattern; the old "links" section at :702 was deleted in the de-brand):
      - provider type toggle (Local/OpenAI-compatible | OpenRouter), default Local
      - base URL TextInput (placeholder http://localhost:11434/v1)
      - optional API key TextInput (masked; only shown for remote)
      - "Test connection" button → background thread → probe `{base_url}/models`
        via optimized_http_client, status label like api_key_status pattern
        (:886-935 validate/save flow to copy).
      - persist via provider config from 3.1; on save, refresh model cache
        (operators.model_selector._cached_models reset + VIBE4D_OT_RefreshModels).
- [x] 3.5 **Connection gating** (critical: offline local use must work):
  - no_connection_view.check_internet_connection currently does an interim neutral
    HEAD https://openrouter.ai (Emalak dependency already removed in 1.5.1 — but
    it still internet-gates local users, MUST be fixed here): provider-aware probe
    — openai_compat → GET {base_url}/models (5s timeout, localhost = offline-OK);
    openrouter → HEAD https://openrouter.ai.
  - Update ui_factory.check_and_handle_connectivity (:617-648),
    switch_to_appropriate_view_on_startup (:641-672: also treat valid provider
    config as 'has credentials' when key not required), no_connection_view retry
    handler (:196-234, drop the vibe4d_authenticated branch), manager.py:2764-2769.
  - Only then proceed with Phase 1's Emalak relic deletions.
- [x] 3.6 **Auth view onboarding** (ui/advanced/views/auth_view.py): add a small
      "Use local model server instead" toggle/link that reveals endpoint input and
      skips key validation (call provider-aware validate from 3.2). Keep existing
      OpenRouter path as default.
- [x] 3.7 **Request builder** (llm/request_builder.py build_openrouter_request :610):
  - Add `temperature` and `max_tokens` from provider config to the request dict
    (currently neither is ever sent; temperature is a dead README claim).
  - Local mode token budget: lower history cap (1500→config, default 750) and keep
    tool-result cap 300; optionally trim tool list harder
    (_select_tools_for_prompt :289 already subsets).
  - Add `stream_options: {"include_usage": true}` ONLY for openrouter (some local
    servers reject unknown fields — test on Ollama/LM Studio; omit on openai_compat).
- [ ] 3.8 **Compatibility validation matrix** (manual, from Blender or a REPL):
      (PARTIAL 2026-12-18: mock OpenAI-compatible server matrix PASS — see
      Validation log; live Ollama/LM Studio/llama-server runs still pending —
      no local server on the dev box. Run `.tmp/provider_smoke.py` for the
      offline matrix.)
  - Ollama: `ollama serve`, base http://localhost:11434/v1; test qwen2.5-coder +
    llama3.1 tool calling; check SSE chunk boundaries + [DONE].
  - LM Studio local server (:1234/v1); llama.cpp llama-server (:8080/v1).
  - Confirm no Content-Encoding, tool_calls deltas accumulate correctly
    (_process_tool_call_delta :556), and stream-close fallback (:441) doesn't
    double-fire on_complete.
  - Write findings back into this file under "Validation log".

## Phase 4 — Secondary improvements (batch after feature lands)

- [x] 4.1 Chat storage out of .blend (2026-12-19): canonical store is now
      `chat_history.json` in the config dir (`LocalConfigStorage.
      save/load/clear_chat_history`, atomic 0600 write). Scene
      CollectionProperty stays as the live in-session cache;
      `history_manager._persist()` runs after every mutation
      (add/error/tool-insert/truncate/edit/clear/switch/create/optimize/
      cleanup), `ensure_loaded()` rehydrates on every `load_post` and imports
      legacy in-.blend collections once (also merges legacy messages that
      predate an existing store). `save_pre`/`save_post` handlers park the
      cache outside the scene during saves so .blend files stay lean;
      File→New now rehydrates instead of wiping history. Fixed
      `KILN_OT_clear_chat_messages` (called a nonexistent method; now
      `history_manager.clear_all_messages`) and deleted
      `KILN_OT_clear_mode_chat_messages` (dead agent/ask-mode relic, also
      called a nonexistent method).
- [x] 4.2 Rename SecureStorage→LocalConfigStorage (DONE, 69a054a):
      `LocalConfigStorage`/`config_storage` everywhere; docstrings made
      honest about plaintext JSON; config dir now chmod 0700 (files already
      0600 via `_atomic_write`). Keyring skipped: not available in Blender's
      bundled Python.
- [x] 4.3 Dedupe dead code (DONE, df582cc): deleted
      operators/viewport_button.py, operators/debug.py,
      ui/advanced/panels.py (empty stub); removed
      manager._handle_auth_submit/_handle_get_license/_authenticate_success
      and their unconsumed factory kwargs (auth_view owns the flow).
- [x] 4.4 settings_manager redundant keys (DONE, 7ef2bf9):
      agent_model/ask_model/mode collapsed into a single `model` key with
      legacy fallback on load; DEFAULT_MODEL imported function-locally to
      avoid the utils<->llm cycle.
- [x] 4.5 `black` over api/ engine/ llm/ utils/ (DONE, 9a96f1f):
      formatting-only commit, run before functional edits so blame stays
      useful.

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

- Tool calling quality varies wildly with local models; local is the default now
  (owner directive) — surface an in-UI note recommending tool-capable models
  (qwen2.5-coder, hermes, llama-3.1-70b+) and a one-click switch to OpenRouter in
  settings for users without a local server. Until 3.5 lands, the interim
  openrouter.ai connectivity probe will mis-gate purely-offline local users.
- Phase 1 deletions: api/client.py + auth/ already deleted (1.5.1, ahead of
  schedule — the neutral probe replaced the call sites). Remaining deletions
  gated on 3.5 + rename leftovers: operators/auth.py remainder, WM license/usage
  props (properties.py:217-310), operators/bridge.py + api/bridge.py.
- The former 16 uncommitted files are now committed (tree clean on `dev`);
  storage.py/history_manager.py/manager.py were just touched by the rename —
  rebase Phase 3/4 edits onto kiln_* names.
- Chat-history migration (Phase 4.1) DONE — one-time import path implemented:
  legacy in-.blend collections are imported into chat_history.json on first
  load, and a legacy blend opened against an existing store merges any
  message IDs the store doesn't know yet.

## Validation log

- 2026-12-19 Phase 4 complete. .tmp/chat_history_smoke.py: 25/25 (storage
  round-trip, hydrate, unknown-chat reset, legacy import, upgrade merge,
  clear_all, corrupt-file recovery). .tmp/settings_keys_check.py 9/9;
  .tmp/provider_smoke.py ALL PASS; `compileall` exit 0 across all packages.
  Manual Blender session check still pending for save_pre/save_post round-trip.
- 2026-02-06 pre-plan research completed (line numbers in this plan are from
  `openrouter` HEAD; working tree = openrouter HEAD + uncommitted cleanup).
- Plan written; implementation starts at Phase 0.
- 2026-12-18 ac9cef3: all EmalakAI refs removed (client.py + auth/ deleted,
  connectivity probes neutralized to HEAD openrouter.ai — verified live 200,
  upstream GitHub link dropped). Phase 1.5 added.
- 2026-12-18 febaa52: renamed Vibe4D → Kiln (Phase 1.5.2-1.5.6), config-dir
  migration in storage.py, Phase 3 flipped local-first. compileall clean;
  grep -rIi vibe4d|emalak clean except storage.py migration literal + this plan.
- 2026-12-18 Phase 0/1 audit: dist/kiln.zip builds clean; test_phase3 pyc gone;
  still open: .pytest_cache dir, dist/vibe4d.zip tracked (76 MB), .gitignore,
  KILN_VERSION unification, dead-module deletions (performance_autotuner,
  async_storage, packages/websocket, bridges). error_explanations.py removed
  from dead list — used by manager.py:1218. Blender smoke test still pending.
- 2026-12-18 Phase 1 COMPLETE: git rm performance_autotuner.py, async_storage.py,
  api/bridge.py + operators/bridge.py (unregistered in operators/__init__.py),
  packages/websocket/ (all), dist/vibe4d.zip, 16 tracked *.pyc; rm'd leftover
  auth/ + .pytest_cache dirs. .gitignore rewritten; KILN_VERSION added
  (__init__.py:14, used by optimized_client User-Agent); build.py excludes
  docs/ (72 MB GIFs was the real zip bloat, not websocket): kiln.zip
  78.6 MB/180 files → 3.1 MB/143 files. compileall clean; greps show zero
  references to any deleted module (bridge/chainlit/autotuner/async_storage).
  Phase 0 now only awaits the manual Blender smoke test.
- 2026-12-18 smoke attempt 1 failed on missing get_logger (fixed 5c410ea;
  second identical traceback was a same-session sys.modules cache artifact —
  resolved by Blender restart, no code change).
- 2026-12-18 smoke attempt 2 PASSED activation on Blender 5.2: enables +
  Kiln panel renders with auth view. Chat round-trip deferred (needs
  OpenRouter key or Phase 3 local provider). Binary logos flagged as 1.5.7.
- 2026-12-18 OWNER DECISION: chat round-trip waived; Phase 0 marked COMPLETE.
  Phases 0/1/1.5 all done; plan proceeds to Phase 2. First end-to-end chat
  validation folds into Phase 3 (local Ollama).
- 2026-12-18 Phase 2 COMPLETE: repair_storage/reset_storage implemented in
  utils/storage.py (quarantine corrupt JSON w/ timestamp, optional backup
  restore, check-only level; reset keeps openrouter.json when
  preserve_config) — unit-smoke-tested headless (fake HOME): all 5 scenarios
  pass. RenderProgressComponent created (ui/advanced/components/
  render_progress.py, UIComponent subclass w/ Cancel hit-area) and
  engine/render_manager.py._notify_ui pushes state to
  ui_manager._show_render_progress/_update_render_status on every status
  change. Custom instructions: _get_model_and_instructions +
  _get_enabled_instructions now read the singular kiln_custom_instruction
  StringProperty (strip → single-item list); collection helper accepts plain
  strings; char-count debug log added. DEFAULT_MODEL unified: canonical
  constant in llm/models.py "openai/gpt-4o-mini" (pure-data module),
  request_builder/settings_manager/properties/manager all reference it;
  llm/models.py list refreshed to current OpenRouter ids (fallback no longer
  claude-3-opus); manager.py model_mapping ids provider-prefixed.
  EnhancedOpenRouterClient: md5 dedup + _pending_requests + _original_messages
  deleted; send_prompt_request snapshots turn (messages/model/tools);
  _continue_with_tool_results reuses turn state + assistant/tool msgs (no more
  "Continue" rebuild), MAX_TOOL_ROUNDS=12 with user-visible finish message,
  continuation waits for ALL tool results of a round (_expected_tool_results);
  dead `query` UI branch removed. Tool schemas: render_async/get_render_result/
  cancel_render/list_active_renders now exposed (15 total, all registered;
  aliases intentionally unexposed). compileall clean package-wide.
- 2026-12-18 Phase 3 CODE-COMPLETE (3.1–3.7 done, 3.8 partial):
  * 3.1 storage.py: provider.json (save/load/clear_provider_config,
    normalize_provider_base_url — requires http(s)://, strips trailing '/',
    blocks 0.0.0.0; openrouter type pins base_url to the OpenRouter constant;
    invalid local URL falls back to the Ollama default — the Settings UI
    pre-validates input with an inline error before save). load returns
    derived requires_api_key + is_saved; openrouter still trusts
    openrouter.json (schema key: openrouter_api_key). repair/reset include
    provider.json.
  * 3.2 client: per-request _resolve_base_url/_resolve_timeout/_build_headers
    from provider config (openai_compat default timeout 300s); local servers
    get no Authorization unless a key is set and skip HTTP-Referer/X-Title;
    validate_api_key/fetch_models treat any <500 /models answer as "server
    ok"; local models report supports_tools=None.
  * 3.3 model_selector: no supports_tools filter for openai_compat;
    KILN_OT_EnterModel (kiln.enter_model, registered via classes list) for
    manual ids; __kiln_no_models__ fallback enum item when a local list is
    not fetched yet.
  * 3.4 settings_view: new "LLM Provider" section above the API key section
    — type toggle (Local/OpenRouter), base URL + optional masked key input
    (key row shown for local: some proxied local servers do want one; plan
    said "remote only" but OpenRouter already has its own key section), Save
    (normalize → provider.json → model-cache reset + background prefetch),
    "Test connection" (threaded validate_api_key probe, status label).
    Manual immediate-mode layout mirrored in update_layout; geometry from
    get_provider_container_height().
  * 3.5 gating: no_connection_view.check_internet_connection probes
    {base_url}/models (5s, any <500 = reachable) for openai_compat / HEAD
    openrouter.ai otherwise; retry handler + view copy provider-aware
    ("Model server unreachable …"); ui_factory startup gating uses
    secure_storage.has_credentials() (key OR saved local config); manager
    api-key error only when type==openrouter.
  * 3.6 auth_view: "Or use a local model server (Ollama, LM Studio) →" link
    under the openrouter.ai link → saves openai_compat config and re-runs
    startup view selection (lands MAIN if server answers, NO_CONNECTION with
    local hints if not). Endpoint editing lives in Settings (deliberate
    simplification of the plan's "reveals endpoint input").
  * 3.7 request_builder: temperature/max_tokens sent only when configured;
    history budget from provider config (750 local / 1500 openrouter
    default); stream_options include_usage gated to openrouter only.
  * VALIDATION: python3 -m compileall clean package-wide. Offline matrix
    (.tmp/provider_smoke.py, fake HOME + mock OpenAI-compat server):
    29/29 PASS — URL normalization, fresh-install local-first defaults,
    save/load/clear round-trips, openrouter URL pinning + key retention,
    legacy openrouter.json fallback, has_credentials gating, fetch_models
    against mock, supports_tools=None for local, keyless validate + dead-port
    failure, and a full keyless SSE chat round-trip (delta "4" + [DONE])
    through the real streaming pipeline. Live Ollama/LM Studio/llama-server
    runs still pending (none installed on the dev box); manual Blender smoke
    of the Settings Provider section pending.
