# Vaikunth QA evidence checklist

**Historical snapshot:** this checklist was generated at an earlier checkpoint (`b1888fe`) and its session counts are not current. For current source, tests, CI, and milestone status, see [PROJECT-STATUS.md](PROJECT-STATUS.md). Preserve the entries below as historical evidence.

Generated from `*-QA.md`, `AGENTS.md`, and checks run in this workspace.  
**Rule:** never mark live cloud, neural speech/vision, wake accuracy, packaged installer, or full native desktop acceptance **PASS** without observed evidence.

**Session stamp**
- Branch: `main`
- Commits this session: `b1888fe` (checklist initial) + follow-up evidence update
- Tip before this write: see `git log -1`
- Evidence dir: `.local/dev/acceptance/` (local only, not committed)

Legend: `PASS` observed this session · `PARTIAL` automated/source only · `SKIP` optional tool missing · `OPEN` not run / not claimed · `N/A` out of scope

---

## A. Automated gates (this session)

| Gate | Command / check | Result | Evidence |
|------|-----------------|--------|----------|
| Backend unit/integration | `.venv/Scripts/python.exe -m pytest backend/tests -q` with tools on PATH | **PASS** | **159 passed, 0 skipped** (~49s) |
| Frontend typecheck + build | `cd web && npm run build` | **PASS** | earlier this session |
| Tauri compile | `cargo check` then `cargo build` | **PASS** | `web/src-tauri/target/debug/vaikunth-desktop.exe` built |
| Desktop runtime tests | `pytest backend/tests/test_desktop_runtime.py` | **PASS** | 3 passed |
| Python deps | `pip check` | **PASS** | No broken requirements |
| Live loopback smoke | API `:8000` + Vite `:5173` | **PASS** | health ready local `llama3.2:latest` |
| Browser UI acceptance | `node scripts/browser-accept.mjs` (via web Playwright) | **PASS** | **19/19** checks; PONG local chat turn observed |
| Desktop short launch | start `vaikunth-desktop.exe` ~8s | **PARTIAL** | Process started; window title `Vaikunth Desktop` seen among related processes; exit 101 on stop — **not** installer/full DESKTOP-QA |
| Packaged installer smoke | NSIS install/uninstall | **OPEN** | |
| Paid/cloud live inference | real keys + audio/frames | **OPEN** | |
| Wake accuracy / live mic / camera | hardware paths | **OPEN** | Controls present in UI only |

### A.1 Skipped tests — before vs after tools on PATH

**Before:** 152 passed, **7 skipped** (tools not on shell PATH).  
**After tools on PATH:** 157 passed, **2 skipped** (hin/mar OCR needed raqm).
**After shaped fixtures:** **159 passed, 0 skipped** (pre-shaped Devanagari PNGs + tessdata seed; no Pillow raqm required on Windows).

| # | Status | Location | Reason | Notes |
|---|--------|----------|--------|-------|
| — | fixed | vision OCR / PDF / video + voice espeak/ffmpeg | Tesseract, Poppler, FFmpeg, eSpeak on PATH | User PATH updated for WinGet tool bins |
| 1–2 | **PASS** | `test_vision.py` `test_real_indian_language_ocr` (hin, mar) | — | Pre-shaped fixtures under `backend/tests/fixtures/ocr_{hin,mar}_*.png` (GDI+/Nirmala). Test seeds `vision.ROOT/tessdata` from `.local/dev` or user tessdata. Official Windows Pillow wheels still lack raqm; product OCR path unchanged. |

Install notes (already present on this machine; PATH was the gap):
- FFmpeg: WinGet `Gyan.FFmpeg` → `.../ffmpeg-9.1-full_build/bin`
- Poppler: WinGet `oschwartz10612.Poppler` → `.../poppler-26.09.0/Library/bin`
- Tesseract: `C:\Program Files\Tesseract-OCR`
- eSpeak NG: `C:\Program Files\eSpeak NG`

```bash
export PATH="/c/Users/$USER/AppData/Local/Microsoft/WinGet/Packages/Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe/ffmpeg-9.1-full_build/bin:/c/Users/$USER/AppData/Local/Microsoft/WinGet/Packages/oschwartz10612.Poppler_Microsoft.Winget.Source_8wekyb3d8bbwe/poppler-26.09.0/Library/bin:/c/Program Files/Tesseract-OCR:/c/Program Files/eSpeak NG:$PATH"
.venv/Scripts/python.exe -m pytest backend/tests -q -rs
```

---

## B. Live loopback smoke

| Check | Result | Notes |
|-------|--------|-------|
| `GET /api/health` | **PASS** | `ready:true`, local model |
| Vite `http://127.0.0.1:5173/` | **PASS** | HTTP 200 |
| Vite proxy `/api/health` | **PASS** | Used by browser acceptance |
| Voice/vision/setup status GETs | **PASS** | `cloud_allowed:false` / local defaults |
| Non-loopback bind | **N/A** | not tested negative |

---

## C. Browser acceptance (Playwright) — observed

Script: `scripts/browser-accept.mjs`  
Report: `.local/dev/acceptance/browser-report.json`  
Screenshots: `01-home.png` … `11-mobile-menu.png`, `05-after-send.png`

| Check | Result |
|-------|--------|
| UI load title `Vaikunth — Chat` | **PASS** |
| Sidebar open (Home/Today/Search/Settings) | **PASS** |
| Settings dialog (Ollama connected, v0.7.0) | **PASS** |
| Setup Vaikunth / Check connection actions | **PASS** |
| Draft preserve `DRAFT_PRESERVE_TEST` across nav | **PASS** |
| Local chat turn → **PONG** in UI | **PASS** |
| Workspace tabs Files/Tasks/Memory/Notes/Summary/Activity/Chat | **PASS** |
| Media controls present (Live voice, Wake, Dictate, Camera, Screen, Image) | **PASS** (presence only — not live capture) |
| Mobile sidebar toggle | **PASS** |
| Serious console errors | **PASS** (filtered benign 404/favicon noise) |

**Still OPEN for SIDEBAR-QA / product release:** exhaustive 25 Settings modules matrix, keyboard-dismiss edge cases, native overlay, long chat history stress.

---

## D. Desktop acceptance — observed vs open

| Item | Result |
|------|--------|
| `cargo build` debug `vaikunth-desktop.exe` | **PASS** |
| `test_desktop_runtime.py` | **PASS** (3) |
| Short process launch; related `Vaikunth Desktop` / `VaikunthBackend` | **PARTIAL** |
| Per-launch desktop token E2E audit | **OPEN** |
| Installer install/uninstall | **OPEN** |
| Media permission UX in WebView | **OPEN** |
| Full DESKTOP-QA sign-off | **OPEN** |

---

## E. Milestone matrix (condensed)

| Milestone | Doc | This session |
|-----------|-----|--------------|
| Integration | INTEGRATION-QA | loopback smoke + local chat UI **PASS**; cloud **OPEN** |
| Voice 0.3.2 | VOICE-COMPLETION-QA | API/tests **PASS**; UI controls present; live mic/cloud **OPEN** |
| Vision 0.4.0 | VISION-QA | tests **PASS** (incl. hin/mar OCR fixtures); live capture **OPEN** |
| Platform 0.5.0 | PLATFORM-QA | setup status via UI/settings **PARTIAL** |
| Navigation 0.6.0 | SIDEBAR-QA | browser nav/draft/mobile **PASS** sample; full 25-module **OPEN** |
| Desktop 0.7.0 | DESKTOP-QA | build + short launch **PARTIAL** |
| Chat workspace | CHAT-WORKSPACE-QA | workspace tabs + local turn **PASS** sample |

---

## F. Security invariants

| Invariant | This session |
|-----------|--------------|
| Loopback API + Vite proxy | Observed |
| `cloud_allowed:false` defaults | Observed in health/status/UI settings |
| No cloud audio/vision call | Not attempted |
| Media controls opt-in UI only | Observed presence; no auto-capture claim |
| Desktop token not logged | Not audited this run |

---

## G. Reproduce

```powershell
# Tests with tools on PATH (or new shells after User PATH update)
.\.venv\Scripts\python.exe -m pytest backend	ests -q -rs

# Dev UI
# ensure API on 8000 + npm run dev on 5173, then:
cd web
node ..\scriptsrowser-accept.mjs

# Desktop binary
cd web\src-tauri
cargo build
# then short manual launch of target\debugaikunth-desktop.exe
```

---

## H. Explicit non-claims

Still **not** asserted: production release, wake accuracy, cloud providers, neural vision quality, signed installer, Store packaging, full 25-module Settings acceptance. Indian OCR language packs covered via fixture-based pytest (not live camera).
