# Vaikunth v0.6.0 — Everyday navigation acceptance

**Historical milestone snapshot:** this file records acceptance at its named milestone and may not reflect later source changes. For current project and Chat qualification, see [PROJECT-STATUS.md](PROJECT-STATUS.md) and [CHAT-DEVELOPMENT-TRACKER.md](CHAT-DEVELOPMENT-TRACKER.md).

## Scope
Add all fifteen requested everyday destinations (Search, Home, Conversations, Today, Memory / Second Brain, Knowledge, Workspaces, Projects, Tasks & Reminders, Agents, Automation, Skills & Tools, Create, My Files, Connected Devices), plus My Profile, while retaining New chat, current chat, save conversation, recent saved conversations and Settings. On small screens the hamburger drawer overlays the main view and closes on selection; desktop navigation shifts the content. The scrollable menu is separated from the pinned footer. Existing setup modules remain in Settings. Current chat and draft remain in React state while changing everyday pages. New chat retains its explicit reset behavior; loading a saved conversation prompts before replacing existing messages/draft. Sidebar navigation is blocked during in-flight chat or active recording/speech. No background capture or execution is introduced.

## Capability boundaries
Search is lexical local SQLite search across existing record modules, returns bounded metadata, and opens an exact record through a guarded module/kind/id lookup. Conversations are manually saved, not an automatic cloud history. Today shows open tasks and due reminders; recurring reminders use the existing complete endpoint. Projects/tasks use kind-filtered workspace records; My Files uses local imported text documents and creation records, not arbitrary disk access. Agents, skills, devices and automation retain their v0.5.0 limitations: manual profiles/references, inventory, and app-open reminders; not autonomous agents, executable skills, connected physical devices or background jobs. Settings and owner preferences remain local. No new cloud calls or credentials are required. No claim of full application security, native packaging or device acceptance.

## Observed checks
- `python -m pytest backend/tests -q`: 106 passed, including 4 additional navigation API regression tests (kind filtering before limit, cross-module search metadata, conversation/document isolation, exact record selection).
- Actual loopback FastAPI server with isolated temporary SQLite: 12 HTTP checks passed (status/preferences, create project/task/conversation, filtered lists, global search, exact record selection, due reminders, cross-module ID rejection). See `qa-evidence/sidebar-http-check.json`.
- TypeScript transpilation syntax checks: all 10 source/config files passed. Pure navigation route and conversation decoder checks: 10 assertions passed. These checks do not exercise React rendering.
- `npm install` did not complete within the bounded attempt. `npm run build` remains blocked by missing React/React DOM/Vite dependencies and typings. Full TypeScript typecheck, actual React rendering, browser keyboard/focus/responsive acceptance and Windows native application testing are **not verified**.

## Browser acceptance checklist (completed below)
On a networked development machine install dependencies, run `npm run build`, start the backend and Vite. Verify every sidebar destination on desktop and a <=760px viewport, tab navigation, Escape/backdrop dismissal, pinned footer, long menu scrolling, search result opening, live task/reminder refresh, manual save and reload of chats, cancellation of replace confirmation, retained draft on page transitions, settings/Setup Vaikunth and profile saving, appearance themes and capture/voice state restrictions. Do not mark the UI accepted until these checks pass.

## Windows acceptance update - 2026-12-07

- Current regression run: `pip check` clean; `pytest backend/tests -q`: **105 passed, 2 skipped**. The skips are the existing Hindi/Marathi fixture checks that require shaping/font support in the test fixture environment. The live app OCR checks using Windows text fixtures passed for both languages.
- Frontend: `npm run build` passed with TypeScript checking and Vite 7.3.8 production output.
- Browser: all 15 everyday routes and 25 setup modules were navigated and verified by rendered page/module heading. Mobile viewport 390x844: drawer opens, closes with Escape and after selection; no horizontal overflow.
- Live local inference: Ollama-backed chat returned a response; Qwen2.5-VL 3B analyzed a local test image and returned its printed text. No cloud provider/key configured or called.
- OCR: English, Hindi and Marathi language data are present. Real `/api/vision/analyze` OCR for Hindi and Marathi returned the expected Hindi and Marathi fixture text. Fixed TSV mode with `tessedit_create_tsv=1` so downloaded language packs work without a `configs/tsv` file; covered by a regression test.
- Voice: user confirmed playback of the locally captured phrase was clear; API eSpeak WAV generation also succeeded. Whisper and Piper model-weight inference were not included in this pass.
- Local app services: backend health is ready at `127.0.0.1:8000`. Frontend was reachable during browser acceptance; after a stop/start script check, its current listener state could not be cleanly recovered because a Uvicorn reload child outlived its recorded parent. The stop helper was updated to stop descendants of the recorded workspace processes. Re-run the documented start script after clearing any stale loopback listener to validate this final process-management correction.
- Security/data: development setup, AI, voice, vision and logs are isolated under ignored `.local/dev`. User files, local models, screenshots, environment files, credentials and databases are excluded from Git. API and frontend use loopback only.
- Native desktop: Rust/Cargo are installed; Microsoft C++ compiler and WebView2 desktop prerequisites were not verified/installed. Tauri build remains pending. Camera and screen capture were not activated.

Detailed sanitized local record: `.local/dev/acceptance-report.md` (ignored, not committed).
