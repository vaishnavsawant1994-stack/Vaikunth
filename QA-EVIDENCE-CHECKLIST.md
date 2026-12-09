# Vaikunth QA evidence checklist

Generated from `*-QA.md`, `AGENTS.md`, and checks run in this workspace.  
**Rule:** never mark live cloud, neural speech/vision, browser UI, wake accuracy, or native Windows acceptance **PASS** without observed evidence in that environment.

**Session stamp**
- Branch: `main` (clean)
- Tip: `8b6af28` — Clarify unsaved history counts
- Date context: local agent run (this checklist file)

Legend: `PASS` observed this session · `PARTIAL` automated/source only · `SKIP` optional tool missing · `OPEN` not run / not claimed · `N/A` out of scope

---

## A. Automated gates (this session)

| Gate | Command / check | Result | Evidence |
|------|-----------------|--------|----------|
| Backend unit/integration | `.venv/Scripts/python.exe -m pytest backend/tests -q` | **PASS** | **152 passed, 7 skipped** (~66–76s), clean env |
| Frontend typecheck + build | `cd web && npm run build` | **PASS** | `tsc --noEmit` + Vite build OK (~2.5s) |
| Tauri compile | `cd web/src-tauri && cargo check` | **PASS** | `vaikunth-desktop v0.7.0` OK (~27s) |
| Python deps | `pip check` + core imports | **PASS** | No broken requirements |
| Node deps | `npm ls --depth=0` | **PASS** | React 18 / Vite 7.3.8 tree OK |
| Git hygiene | `git status` | **PASS** | Clean working tree, no remote configured |
| Live loopback smoke | uvicorn `:8000` + Vite `:5173` | **PASS** | See §B |
| Browser rendering (Playwright/manual) | real UI clicks | **OPEN** | Not observed this session |
| Packaged installer smoke | NSIS install/launch | **OPEN** | Compile ≠ desktop acceptance |
| Paid/cloud live inference | real provider keys + audio/frames | **OPEN** | Explicit consent required; not run |

### A.1 Skipped tests (7) — inventory

All skips are **missing optional native tools**, not assertion failures. Source: clean `pytest -rs` after smoke servers stopped.

| # | Count | Location | Test (where named) | Reason | How to unskip |
|---|-------|----------|--------------------|--------|----------------|
| 1 | 1 | `test_vision.py:100` | `test_real_ocr` | Tesseract English not installed | Install Tesseract OCR + `eng` traineddata on PATH |
| 2 | 1 | `test_vision.py:118` | `test_real_pdf_page` | Poppler not installed | Install Poppler (`pdftoppm` / pdf2image deps) |
| 3 | 1 | `test_vision.py:123` | `test_real_video_frame` | FFmpeg not installed | Install `ffmpeg` on PATH |
| 4–5 | 2 | `test_vision.py:192` | language/shaping samples | Language or text shaping unavailable | Install required fonts/shaping stack for those locales |
| 6 | 1 | `test_voice_completion.py:113` | `test_real_offline_synthesis` | eSpeak unavailable | Install `espeak-ng` or `espeak` on PATH |
| 7 | 1 | `test_voice_completion.py:151` | `test_real_ffmpeg_rejects_bad_audio` | FFmpeg unavailable | Install `ffmpeg` on PATH |

```bash
.venv/Scripts/python.exe -m pytest backend/tests -q -rs
```

After installing Tesseract (eng), Poppler, FFmpeg, eSpeak, and locale fonts, re-run and expect skips → 0 (or only remaining shaping gaps).

---

## B. Live loopback smoke (this session)

**Method:** start FastAPI on `127.0.0.1:8000` and Vite on `127.0.0.1:5173` with dev data under `.local/dev/*`. Probed OpenAPI GET routes. Servers stopped after probes.

| Check | Result | Notes |
|-------|--------|-------|
| `GET /api/health` | **PASS** | `ready:true`, `provider:local`, `model:llama3.2:latest` |
| Vite index `http://127.0.0.1:5173/` | **PASS** | HTTP 200 |
| `GET /api/ai/status` | **PASS** | Local catalog present; `cloud_allowed:false` |
| `GET /api/voice/status` | **PASS** | Defaults local; `cloud_allowed:false`; Gemini not configured |
| `GET /api/vision/status` | **PASS** | `local_only:true`; moondream catalog entry present |
| `GET /api/setup/status` | **PASS** | Integrity ok; local counts |
| `GET /api/setup/preferences` | **PASS** | Local prefs |
| OpenAPI path inventory | **PASS** | Routes exported (chat/setup/voice/vision/desktop/workspace) |
| CORS `Origin: http://127.0.0.1:5173` | **PARTIAL** | Health responded; treat full CORS matrix as browser-verified later |
| Non-loopback bind | **N/A** | Must remain refused by product policy |
| Desktop token gate (Tauri token header) | **OPEN** | Not exercised via packaged/desktop host this session |
| Real mic / camera / screen | **OPEN** | Must be user-gesture + release-on-stop |
| Chat send → local Ollama completion | **OPEN** | Ollama appeared ready via health; full chat UI turn not browser-verified |
| Chat workspace folder CRUD in UI | **OPEN** | API surface exists; UI not clicked |

Artifacts (local, not acceptance claims): `.local/dev/smoke/health.json`, `get-probes.txt`, `pytest-clean.txt`.

---

## C. Milestone checklists (from `*-QA.md`)

Status reflects **source + this session only**. Items already documented as foundation/partial in QA files stay **PARTIAL/OPEN** unless re-proven.

### C.0 Integration baseline — `INTEGRATION-QA.md`

| Item | Status |
|------|--------|
| API loopback-only | **PARTIAL** (design + smoke on 127.0.0.1; no negative bind test this session) |
| Cloud consent explicit / no silent fallback | **PARTIAL** (prefs show `cloud_allowed:false`; live deny paths not re-hit) |
| Keys not in frontend/logs | **PARTIAL** (policy + code review historically; no log audit this session) |
| Mic stops on feature exit | **OPEN** (browser) |
| Preserve chat + setup screens | **PARTIAL** (source present; browser OPEN) |

### C.1 Voice 0.3.2 — `VOICE-COMPLETION-QA.md`

| Item | Status |
|------|--------|
| Local / Air / Live / Studio / Wake / Devices surfaces exist | **PARTIAL** (source + API status) |
| Backend voice tests | **PASS** (within 152; optional espeak/ffmpeg **SKIP**) |
| Mocked provider ≠ live inference | **OPEN** — do not claim live STT/TTS |
| Explicit cloud audio consent | **OPEN** (live) |
| AWS Transcribe private bucket + cleanup | **OPEN** |
| Gemini Live WS with key + consent | **OPEN** (`gemini_configured:false` in smoke) |
| Wake word accuracy / noise | **OPEN** |
| Browser + native audio acceptance | **OPEN** |
| Mic opt-in and stop on unmount | **OPEN** (browser) |

### C.2 Vision 0.4.0 — `VISION-QA.md`

| Item | Status |
|------|--------|
| Vision API + local-only default | **PASS/PARTIAL** (status endpoint `local_only:true`) |
| Backend vision tests | **PASS** (1 OCR font **SKIP**) |
| User-initiated / transient / release on hide | **OPEN** (browser/native) |
| Cloud consent binds provider+model | **OPEN** |
| No execute-instructions-from-pixels | **PARTIAL** (policy/source) |
| Custom endpoint loopback restriction | **PARTIAL** (tests historically; not re-probed live) |
| Neural vision / overlay acceptance | **OPEN** |
| OCR fixture ≠ full vision claim | Noted |

### C.3 Setup platform 0.5.0 — `PLATFORM-QA.md`

| Item | Status |
|------|--------|
| Inert local setup records | **PARTIAL** (API status/prefs OK) |
| No executable tools/agents from bookmarks | **PARTIAL** (policy/source) |
| Context requires saved pref + per-request opt-in | **OPEN** (end-to-end) |
| Refuse cloud / non-loopback context | **OPEN** |
| Backup = setup records only (no keys/models) | **OPEN** |
| Unauthenticated API not public | **PARTIAL** (loopback smoke only) |
| Full 25-module product completion | **OPEN** (roadmap still foundation) |

### C.4 Everyday navigation 0.6.0 — `SIDEBAR-QA.md`

| Item | Status |
|------|--------|
| 25 config modules remain in Settings | **OPEN** (browser) |
| Hamburger / keyboard dismiss / scroll / pinned footer | **OPEN** (browser render required) |
| Active chat/draft preserved across pages | **OPEN** |
| Search bounded local metadata + kind verify | **PARTIAL** (API search needs term → 422 without query as expected) |
| No silent chat save/upload | **PARTIAL** (policy) |
| Do not conflate records with agents/pairing/automation | **PARTIAL** (policy) |

### C.5 Native desktop 0.7.0 — `DESKTOP-QA.md`

| Item | Status |
|------|--------|
| Tauri 2 reuses React app | **PARTIAL** (source + `cargo check`) |
| Loopback API + per-launch desktop token | **PARTIAL** (source/tests; live desktop host **OPEN**) |
| Token not in logs/URLs/files | **OPEN** (desktop run audit) |
| Restricted capabilities (no broad shell/FS) | **PARTIAL** (source review) |
| Media only after visible user action | **OPEN** |
| Dev vs packaged data separation | **OPEN** |
| Window launch / DPI / icons / save state | **OPEN** |
| Installer install/uninstall | **OPEN** |
| CI workflow present | **PARTIAL** (`.github/workflows/windows-desktop.yml` present; run not observed here) |
| `cargo check` alone = acceptance? | **No** — still **OPEN** for DESKTOP-QA gates |

### C.6 Advanced chat workspace — `CHAT-WORKSPACE-QA.md`

| Item | Status |
|------|--------|
| Legacy conversation IDs preserved | **PARTIAL** (tests + recent commits) |
| Folder/project/task org APIs | **PARTIAL** (source/tests) |
| Temporary chats not persisted/cloud | **PARTIAL** (tests + harden commit) |
| Explicit local context opt-in | **OPEN** (UI E2E) |
| Desktop auth not bypassed | **OPEN** |
| Frontend workspace UX browser acceptance | **OPEN** |
| Milestone “released” | **OPEN** — docs say Phase 1 partial |

---

## D. Security invariants (always re-check before release)

| Invariant | This session |
|-----------|--------------|
| Bind API to loopback only | Smoke used `127.0.0.1` only |
| No silent cloud fallback | Status payloads `cloud_allowed:false` / `local_only:true` |
| Credentials in OS keyring/env only | Not audited end-to-end this session |
| No keys in frontend bundle or logs | Bundle not grepped for secrets this session — **OPEN** |
| Explicit consent binds provider + model | **OPEN** live |
| Mic/camera/screen release on stop/hide/unmount | **OPEN** |
| Do not execute vision/OCR-derived instructions | Policy |
| Setup records inert (not integrations) | Policy |
| Desktop token required for native host | **OPEN** live |
| No unrelated repo changes in feature PRs | Checklist-only change if committed |

---

## E. Suggested command pack (reproduce)

```powershell
# Backend tests
.\.venv\Scripts\python.exe -m pytest backend\tests -q -rs

# Frontend
cd web
npm run build
cd ..

# Desktop typecheck
cd web\src-tauri
cargo check
cd ..\..

# Dev stack (official script; may require Ollama model)
.\scripts\start-dev.ps1
# then browse http://127.0.0.1:5173/

# Desktop dev
.\scripts\start-desktop-dev.ps1
```

---

## F. Open acceptance queue (priority)

1. **Browser UI** — sidebar, chat draft preserve, settings 25 modules, workspace folders (SIDEBAR + CHAT-WORKSPACE).
2. **Local chat turn** — one real Ollama completion in UI (health already saw local model ready).
3. **Voice live paths** — mic start/stop, local STT/TTS if models installed; no cloud unless consented.
4. **Vision live paths** — user-initiated frame, local model, release on hide.
5. **Desktop** — Tauri window, token handshake, installer smoke per DESKTOP-QA.
6. **Optional tools** — install espeak-ng, ffmpeg, Devanagari font → drive skips toward 0.
7. **CI observation** — confirm GitHub Actions `windows-desktop.yml` green on `main` (remote not configured in this clone).
8. **Secret/log audit** — grep build + runtime logs before any release claim.

---

## G. Explicit non-claims

This checklist does **not** assert:

- production release readiness
- full voice/vision neural quality
- wake-word accuracy
- cloud provider acceptance
- Windows Store / signed installer qualification
- completion of FEATURE-ROADMAP capabilities 1–23

Those remain gated on live evidence and security review.
