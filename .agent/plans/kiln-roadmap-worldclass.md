# Plan: Kiln World-Class Roadmap — the go-to Blender modeling agent for local LLMs

Status: DRAFT 2026-12-19, based on `f46df8a` (pushed to `origin/dev`, clean tree).
Baseline verified this session: `python3 -m unittest discover -s tests` → 21/21 OK ·
`python3 build.py` → `dist/kiln.zip` (1.08 MB, tests/docs excluded) ·
`KILN_ZIP=dist/kiln.zip sh tests/blender_smoke.sh` → `BLENDER SMOKE PASS` on
Blender 5.2.1 with an isolated home.

North star: a local-model user can say "make me a glass bottle with a printed
label, light it, frame it, render it, export the GLB" — and Kiln finishes with
zero Python, zero approvals beyond the render, on an 8k-token model.

---

## Verified baseline (done — do not re-do, protect with tests)

- Turn controller `api/turn.py`: one owner per turn; Restricted/Standard/
  Unrestricted permissions; `request_python`→`execute` two-step handshake with
  one-time approval bound to the exact call (`review_key`); batch-failure skip
  semantics; repeated-failure stop; 48-round pause with extendable limit; 250
  call cap; transcript compaction keeping the 3 newest tool groups + latest
  checklist; viewport images consent-gated per `[base_url, model]` and stripped
  after one round.
- Main-thread `tick` loop in `api/enhanced_openrouter_client.py` with
  scene/chat-switch cancellation; HTTP reads on worker threads only.
- `chat_context()` (api/turn.py:219): whole-turn packing including interrupted
  turns; priority = last turn, latest substantive task, first turn, then recency.
- 12 native undoable build tools (`engine/build_tools.py`) + guarded modeling
  ops (`engine/modeling.py`): lathe with flutes, vessel glass, curved labels
  with slots, boolean/array/bevel/subdivide/extrude as modifiers, procedural
  wear (grain/brushed/scratches/fingerprints/smudges), camera auto-framing,
  `update_plan` and `review_mesh` already exist.
- Ask/Plan/Agent modes; permission menu; tool-support probe
  (`operators/model_selector.py`); reasoning display excluded from transcript.
- Headless smoke (`tests/blender_smoke.py`, 856 lines) covering discovery,
  streaming, tool dispatch/continuation, Python-approval paths, selection-edit
  verification, undo, profile-isolation sentinel keys, double re-registration.
- Docs: `docs/local-first-build.md` is honest about privacy (plaintext local
  keys) and limits. Review record `docs/local-llm-review.md` is committed.

## Gap analysis (evidence, not vibes)

1. **Tool definitions live in 4+ places**: `SCHEMAS` (engine/build_tools.py:71),
   schema dicts (`llm/request_builder.py` `_get_blender_tools`), the Restricted
   whitelist (api/turn.py:281-299), the handler map (`engine/tools.py`), and
   friendly labels in `main_view`. Drift risk on every tool change.
2. **Tool schemas cost ~3.4k tokens per Agent request** (smoke log:
   `tools: 3419`, system 603; re-derived from code: 12 SCHEMAS + 3 always-on
   query tools + `request_python` = 13,679 JSON chars = 3,419 tokens under the
   chars/4 estimator in `llm/token_optimizer.py` — a real tokenizer counts
   JSON higher, so treat as a floor). For 4k–8k-context local models this is
   the dominant per-round cost, larger than history.
3. **No scene-management or animation tools**: delete/rename/duplicate/parent/
   join/collections/apply-modifier/smooth-shading/world-preset/render-settings/
   keyframes/GLB-export all force a Python fallback round trip + approval.
4. **Interactive-overlay E2E still untested** — smoke drives timer callbacks
   directly (accepted trade-off, but the review's "exercise through the actual
   UI" item stays open).
5. **No local-model eval corpus** — capability claims rest on N=2 ad-hoc runs.
6. **No CI, no README/LICENSE, no zip provenance** — `f46df8a` squashed a
   52-file release into one commit; the zip is not stamped with a commit hash.
   NOTE: Blender Extensions require a GPL-compatible SPDX license id in
   `bl_info`; the repo currently has no license at all (removed in `5df6e61`
   "chore: remove README and LICENSE"; `build.py` also still excludes
   `LICENSE` and `*.md` from the zip — remove that exclusion in A5).
7. **Shipped zip carries dev tooling** (`dev_clean_install.*`, `operators/
   dev_reload.py`); dead code remains (`semantic_history_manager` in
   `llm/token_optimizer.py` after `f46df8a`).
8. `pytest tests/` fails collection (root `__init__.py`); only unittest works.
   Useful smoke scripts still live in gitignored `.tmp/`.
9. **Prompt-keyword tool selection is English-only** and frozen mid-turn;
   render job controls are absent when the user says just "stop" mid-render.
10. Tool execution runs on the main thread — a heavy boolean/subdivide freezes
    the UI with no watchdog.
11. Context-window size is never discovered; `history_token_budget` is manual
    (750 local default in `utils/storage.py`).

---

## Phase A — Prove the base, ship with provenance (1 week)

- [ ] A1 `tests/verify.sh`: unittest + build + packaged smoke in one command;
      exit non-zero on any failure; referenced from docs. A2 add
      `tests/conftest.py` (or rootdir config) so `pytest tests/` also passes
      for other agents/tools.
- [ ] A3 Fold `.tmp/` remnants (provider_smoke, settings_keys_check,
      settings_keys_smoke, chat_history_smoke, provider_cred_probe) into
      `tests/` or delete after coverage diff against `blender_smoke.py`;
      remove the `.tmp` scripts.
- [ ] A4 CI (GitHub Actions): push → unittest + `python3 build.py` + artifact
      upload; nightly `blender_smoke.sh` job using a Blender 5.2 container if
      one is available, else document as local-nightly.
- [ ] A5 Restore `README.md` + `LICENSE`. Decide license (Blender add-ons must
      ship GPL-compatible to be distributable; recommend GPL-2.0-or-later and
      set `bl_info["license"]`; drop `LICENSE`/`*.md` from `build.py`
      EXCLUDE_PATTERNS so the zip carries the license). Audit the 5 pre-existing
      `fonts/*.ttf` (~1.4 MB, shipped in the zip for the markdown UI via
      `markdown_message.py`) — provenance/license files are missing; same
      inventory applies to `docs/media`. README: install, first-run, privacy,
      preview images from `docs/preview/`.
- [ ] A6 Provenance: zip name + `bl_info` version from one source
      (`kiln-0.4.0+g<short-sha>.zip`); keep the `bl_info` tuple a literal
      (`__init__.py:14` — Blender requires literals; stamp from bl_info or
      rewrite at build time, don't import at load); `build.py` writes
      `dist/BUILD_INFO.json` (sha, dirty flag, timestamp);
      `dev_clean_install` prints it.
- [ ] A7 De-docker the zip: exclude `dev_clean_install.*`; gate
      `operators/dev_reload.py` behind a dev marker file or exclude from build.
      Delete `semantic_history_manager` + any other A3-audit orphans; rerun
      verify.sh.

Acceptance: fresh clone → `sh tests/verify.sh` green; zip filename/contents
reproduce the commit; `grep kiln_last_request -r .` stays empty.

## Phase B — One tool registry + small-context budget (1–2 weeks)

- [ ] B1 `engine/registry.py`: `ToolSpec(name, schema, handler, tier,
      permission, label, cost)` as the single source. Derive: Agent schema
      list, Restricted whitelist (flag on specs), `ToolsManager` dispatch,
      turn.py gating, and the chat friendly labels. Delete the duplicated
      literals in request_builder/turn/tools/main_view.
- [ ] B2 Two-tier schema emission: ~10 core tools always (~≤1,500 tokens
      measured via the existing `Request token usage` log line), extended
      tools added by scene state (active renders ⇒ job controls ALWAYS —
      closes review P1) and prompt/keyword heuristics. Record the before/after
      token counts in `docs/local-first-build.md`.
- [ ] B3 Non-English resilience: when keyword selection matches nothing,
      include core query tools by default; add a compact synonym map for the
      3–5 highest-frequency non-English phrasings we actually see in evals
      (Phase F3 supplies data — don't guess).
- [ ] B4 Structured tool-argument errors: on malformed `arguments` JSON, reply
      with the schema excerpt + one automatic re-prompt instead of a bare
      failure; count recoveries in metrics.

Acceptance: same smoke suite green; new unit tests assert every registry name
has schema+handler+label and the Restricted set matches turn behavior; core
schema tokens ≤1,500 on an Agent request.

## Phase C — Complete the native modeling loop (2–3 weeks)

- [ ] C1 Scene ops as undoable operators in `build_tools.py` (mirror the
      existing validate/execute/verify pattern): `delete_objects`, `rename_object`,
      `duplicate_object`, `set_parent` (keep transform), `join_objects`,
      `move_to_collection`, `set_shading` (smooth + angle), `apply_modifier`,
      `center_origin`, `drop_to_ground` (uses evaluated bounds), `world_preset`
      (studio/sky/strength), `render_settings` (engine/resolution/samples/
      filepath). Each returns observed post-state; each gets a smoke task with
      one Ctrl+Z assertion.
- [ ] C2 `export_model` (glTF/GLB + OBJ): writes are gated with a review card
      showing the resolved path (same trust model as Python, default folder =
      next to the .blend). `render_still` reuse of render_manager already
      exists — wire a chat preview thumbnail (see D1).
- [ ] C3 Animation basics: `keyframe_transform` (object, frame, channel),
      `turntable` (empty + camera orbit + linear interpolation, sets frame
      range). Plan mode already suggests turntables; Agent must be able to do it.
- [ ] C4 Visible checklist: render the latest `update_plan` result as a pinned
      progress strip in the chat header area (`chat_detail.py`), persisted in
      history so reopening a chat re-renders it. Model-reported completion only;
      UI shows it as the model's claim, not verified truth.

Acceptance: the 250-call cap is never reached for "bottle → label → light →
frame → render → export GLB" in smoke; every C1/C2/C3 tool verified in
`blender_smoke.py`; undo restores everything in one step each.

## Phase D — Visual self-review that earns its bandwidth (2 weeks)

- [ ] D1 Viewport tool upgrades: view presets (front/side/iso/camera/auto-3-up),
      optional offscreen Workbench-engine capture (fast, CPU-friendly) instead
      of viewport grab; hard image budget (≤2 images/round, ≤1024 px, JPEG
      option); token cost of an image logged.
- [ ] D2 Check-loop prompt: after edits the model must emit one structured
      `matches|fix: <detail>` line per `viewport` observation; the activity row
      shows it. Camera auto-frames before observe (reuse `frame_camera`).
- [ ] D3 Consent UX: keep default-off per-model consent; add "allow for this
      chat" session scope and a one-line privacy note naming the endpoint URL.
- [ ] D4 Tests: extend smoke with a scripted vision server — image part sent
      exactly once, removed next round, never when consent mismatches,
      `data_uri` never enters model text (`compact_result` already strips;
      assert it).

Acceptance: with consent off, zero bytes of image ever leave the process
(assert in smoke); with consent on, one "bottle → check → fix label height"
loop completes unaided in the live eval (F3).

## Phase E — Labels & artwork worth printing (2–3 weeks)

- [ ] E1 Fonts: bundle 2–3 OFL-licensed display fonts; `add_label` gains
      `font: default|display|serif|<scene font path>`; glyph mesh reuse so
      revising only text doesn't rebuild everything.
- [ ] E2 Logo import: `add_logo` using `bpy.ops.wm.svg_diagram_importer`-based
      curve import → mesh, normalized size, placed via the label slot system;
      raster logo → emission/texture plane. File reads allowed (read is low
      risk), path echoed in the result.
- [ ] E3 Label conform: project the label band onto the parent's actual
      profile (sample the lathe/vessel silhouette along z) instead of a pure
      cylinder; expose `bulge` compensation. Keep labels open-surface +
      slot-editable as today.
- [ ] E4 Print layout: multi-line text, alignment, per-line size ratio,
      letter tracking curves, ink overcoat (clearcoat) parameter.

Acceptance: smoke builds a bottle with serif label + SVG logo, revises one
slot in place, and `review_mesh` reports bounds_in_frame true after
`frame_camera`.

## Phase F — Local-model excellence as a measured property (ongoing)

- [ ] F1 Context-window discovery: try server-advertised fields
      (llama.cpp `/props`, Ollama `/api/show`, vLLM `/models` extras); auto-set
      `history_token_budget`, `max_tokens` headroom, and tool-tier threshold;
      manual override always wins; show the chosen budget in Generation
      Settings.
- [ ] F2 Capability cards per model (cached by endpoint+id): tools / vision /
      reasoning-delta seen / accepts `chat_template_kwargs` (on 400, disable
      Fast-response knob for that model with a note).
- [ ] F3 Live eval suite `tests/live_eval.py` (opt-in `KILN_LIVE=1`): ~10
      scripted modeling scenarios + 3 non-English + 2 tiny-context (4k) runs;
      records success, rounds, python-fallback count, time-to-first-text,
      retries; writes JSON to `.agent/reports/`. Commit the baseline report;
      compare after every phase. THIS is what turns "world-class" from a claim
      into a trend line.
- [ ] F4 Latency UX: per-round timing in the activity row; pre-flight warning
      when tools+history+system exceed the discovered budget.
- [ ] F5 Python fallback cost reduction: every F3 failure that needed Python
      becomes either a registry fix or a C1-class tool candidate — eval-driven
      tool roadmap.

## Phase G — Distribution & trust (1 week, after B/C)

- [ ] G1 Blender Extensions submission: license id, tags, tracker URL,
      screenshots from `docs/preview/`; Extensions builds the zip themselves —
      ensure repo layout meets their manifest schema.
- [ ] G2 `examples/` gallery: .blend + 15-second loop per showcase (bottle
      studio, turned knobs, product turntable with export).
- [ ] G3 Troubleshooting from real eval failures; **Diagnostics report** button
      producing a redacted zip (logs already rotate to
      `~/.config/blender/kiln/kiln.log`; strip prompts/keys/paths).
- [ ] G4 Docs split: install / usage / tools reference (tools table
      auto-generated from the Phase B registry — single source again) / privacy.

## Anti-goals (do not do)

- No cloud accounts, no telemetry, no provider SDKs; the only network peer is
  the user-configured endpoint.
- No photoreal render engine work; procedural wear only.
- Never weaken approval gates: `execute` and `cancel_render` stay
  exact-call-approved outside Unrestricted; viewport images stay consent-gated.
- No GPU-only features — CPU-only laptops are the target hardware.
- No new UI renderer; keep the overlay and its one shared layout calculation.

## Sequencing & dependency

A → B → (C ∥ F1/F3) → D → E → G. F3 baseline starts in week 1; every phase
ends by re-running F3 and A1. Phase C tool additions are deliberately waiting
on B1's registry so each new tool is one ToolSpec, not five file edits.

## Open questions for owner

1. License decision (blocks G1): GPL-2.0-or-later recommended; confirm.
2. Is a Blender 5.2 CI container available, or is `blender_smoke.sh` staying
   local-nightly?
3. Which non-English users do we actually have (drives B3)?
4. Bundle fonts now (E1) or only if labels land in the marketing story?
