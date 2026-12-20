# Vaikunth v0.7.0 - Personal Intelligence Platform
> Current release qualification and active work queue: [PROJECT-STATUS.md](PROJECT-STATUS.md), [MASTER-COMPLETION-CHECKLIST.md](MASTER-COMPLETION-CHECKLIST.md), and [MASTER-TODO.md](MASTER-TODO.md). The v0.8 target is not qualified until RELEASE-READINESS.md gates pass.

Vaikunth is a local-first personal AI platform with a React/FastAPI web app and a Tauri 2 native Windows desktop foundation. The desktop foundation has a per-launch authenticated backend sidecar and an unsigned per-user NSIS installer.

**Current project status (2026-12-20):** source baseline `67e943dbd6b498d91d0b04ec52e3872c4f7f033e` is on `main`; exact-source Windows CI run [50559750169](https://github.com/vaishnavsawant1994-stack/Vaikunth/actions/runs/50559750169) passed. Advanced Chat is reported at 10 accepted phases, 5 partial phases and CHAT-P pending; the VUAE and reconstructed VUWE item registers record 73/77 and 27/93 accepted rows respectively. These counts do not qualify v0.8 or the full project. See [PROJECT-STATUS.md](PROJECT-STATUS.md), [MASTER-COMPLETION-CHECKLIST.md](MASTER-COMPLETION-CHECKLIST.md) and [MASTER-TODO.md](MASTER-TODO.md) for current work.

## Chat sidebar (0.1.1)
Use the hamburger button in the header to open or close the left chat sidebar. On wider screens it shifts the chat area; on smaller screens it overlays the chat and can be dismissed by tapping outside or pressing Escape. The sidebar contains New chat and the current conversation title. It starts closed, does not change chat state when toggled, and does not introduce saved conversation history. New chat clears the current session as before.

## Settings (0.1.2)
Open the hamburger sidebar and select Settings at the bottom. A modal displays the Ollama provider, configured model as reported by the backend, connection status, a connection check button and application version. Close with the X, Escape or a click outside. The conversation remains unchanged. This panel is informational; model configuration still uses backend environment variables. No new settings persistence or additional pages are introduced.

## Setup Vaikunth (0.1.3)
Open Settings → Setup Vaikunth. The setup subview explains how to start Ollama and download the configured model, and reuses the actual backend health check. It includes a back-to-settings control and a back-to-chat control; no conversation state is cleared. This is a guided initial connection setup, not an installer or a full configuration wizard. It does not change settings or certify inference.

## Windows development
Install Node.js 22.12+ (supported LTS), Python 3.11 or 3.12, Git, and Ollama from their official sites. Open this folder in VS Code. In a terminal, start the Ollama app (or `ollama serve` if it is not already running), then download the model:

```powershell
ollama pull qwen2.5:3b
```

Terminal 1 (project root):

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```

Terminal 2 (project root):

```powershell
cd web
npm install
npm run dev
```

Open http://127.0.0.1:5173. Vite updates the UI when source changes. The FastAPI backend reloads on Python changes. Use Node/npm now to keep setup simple; generate and commit the npm lockfile after successful installation. Dependencies are bounded but not yet lockfile-qualified.

On macOS/Linux use `python3 -m venv .venv` and `./.venv/bin/python` instead of Windows commands. Use Python 3.11 if 3.12 is not installed (substitute the version in the Windows command).

Set `VAIKUNTH_MODEL` before starting the backend to use another installed model. Set `VAIKUNTH_OLLAMA_URL` only for an explicitly trusted Ollama service. Default is local only. Do not expose this unauthenticated development API to the internet. This is a local development prototype, not a production server.

## Tests
From root, install `backend/requirements-dev.txt` into the venv and run `python -m pytest backend/tests -q` using that environment. Test requests simulate the model service; they do not prove model quality or real inference. In `web`, run `npm run build` after installing dependencies.

## Initial verification
Backend tests run using simulated Ollama replies and failure scenarios. React/Vite dependencies could not be installed in the creation environment because the npm registry was unreachable; frontend compilation and live UI, real model inference, and Windows native application are not verified. The frontend source is provided for local setup, not an installed or deployed application.

## Setup Voice (0.3.0 voice foundation)

**Baseline:** built from the available v0.1.3 archive, not from the unverified v0.2.0 development session. The existing text chat, sidebar, settings and Ollama configuration are retained. The Setup AI entry still provides the original Ollama setup; the separate Local LLM/Air LLM implementation has not been merged into this package.

Install the optional voice engines in the same virtual environment before downloading local models:

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-voice.txt
```

Open the sidebar → Settings → Setup Vaikunth → Setup Voice. Local Voice offers five Whisper variants and four Piper voice packs (US/UK English, Hindi, Marathi). Start with Whisper Tiny or Base on a modest laptop. Download files from their listed Hugging Face model repositories, then select and save the listening/speaking engine. The download manager shows current-file bytes and overall file progress; cancel discards the incomplete download and retry starts over. It does not yet support true resume, update checks, pinned artifact checksums or automatic GPU/hardware recommendations. Model sources use mutable upstream revisions: review model licenses before downloading or distributing. Do not redistribute Piper or models without reviewing their applicable licenses.

- **Voice Studio:** choose independent speech recognition and synthesis engines, language, speed, volume, and pitch for offline browser system voices. Save before preview. Device and system voice selection are session-only. If using a system voice, only voices that the browser reports as local are eligible. Some browsers may offer no offline voices.
- **Air Voice:** OpenAI speech recognition (`gpt-transcribe`) and synthesis (`gpt-4o-mini-tts`) are implemented as provider adapters. Connect a key using the OS keyring or set `OPENAI_API_KEY` in the backend process environment. Keyring is optional; no plaintext key-file fallback. Explicitly enable cloud audio processing, choose OpenAI for listening/speaking in Voice Studio and save. Cloud audio/text requests may be billable; no silent cloud fallback. The key check authenticates the model endpoint, not audio entitlement. Disconnect removes the saved key, not environment credentials. Other providers are not integrated.
- **Audio Devices:** refresh microphones/output devices; record a local microphone test and play it back. Browser permissions are required. Device selection depends on browser APIs; speaker routing for synthesized audio only where `setSinkId` works. System speech uses the OS/browser route. Echo cancellation/noise suppression are requested browser constraints, not guaranteed enhancements.
- **Chat:** click Dictate to start recording; click Stop to transcribe. Edit the text before sending. Maximum recording 60 seconds; backend accepts at most 25 MB. Click Read aloud on an assistant response, or enable automatic spoken replies under Live Voice. Stop audio is available. Audio may be AI-generated. Local recognition/synthesis requires downloaded models and installed engines. Browser playback may require a user gesture.
- **Live Voice:** only the classic turn-based voice loop and test controls are implemented. True realtime audio streaming, interruptions, hands-free wake word, background listening, additional voice providers, custom voice cloning, richer voice personalities and native Windows/mobile device tests are pending. The Wake Word page explicitly indicates unavailable; no background microphone is started.

Data: voice preferences and downloaded models are stored under `~/.vaikunth/voice` (override with `VAIKUNTH_VOICE_DIR`), not in the repository. Recordings are held in browser memory or a temporary backend directory and are not intentionally saved. Cloud processing occurs only after explicit consent, and provider retention policies apply. Local-only development server; no public hosting or remote access. No independent security audit has been performed. Run with one backend worker for the in-memory download jobs.

### Verification and known blockers

22 backend tests passed (8 existing chat tests and 14 new voice tests). Provider HTTP and engine adapter tests use controlled fixtures; no real API call, model download, model inference, microphone or speaker test was performed here. TypeScript transpilation syntax checks passed for the three source/config files; full type checking, production Vite compilation and browser acceptance remain blocked by `EAI_AGAIN` accessing the npm registry. Optional Whisper/Piper/keyring packages are not installed in the test environment. Follow `VOICE-QA.md` for local acceptance; do not describe the entire voice milestone as complete until that work passes.

References: https://github.com/SYSTRAN/faster-whisper ; https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/API_PYTHON.md ; https://huggingface.co/rhasspy/piper-voices ; https://developers.openai.com/api/docs/guides/speech-to-text ; https://developers.openai.com/api/docs/guides/text-to-speech .

## v0.3.1 — AI and Voice Integration (source milestone)
This update continues the v0.3.0 Voice Foundation archive and replaces its Ollama-only Setup AI placeholder. It does not assume that any separate v0.2.0 branch was merged. No native desktop app or installer is included.

- Settings → Setup Vaikunth → Setup AI: curated Ollama model pulls, selection/removal, status, CPU/RAM/free disk, and seven cloud provider configurations. The chat routes only to the selected provider. Cloud requires explicit consent; no automatic fallback. Supported chat models depend on the provider and credentials. OpenAI keys are shared between AI and voice setup.
- Setup Voice: existing Whisper/Piper/system voice functionality plus ElevenLabs and Deepgram STT/TTS, OpenAI Realtime audio-only WebRTC call, resumable downloads with validators and SHA-256 manifests, and foreground experimental local phrase detection. Realtime is a separate session, not the existing chat transcript or selected LLM. Wake detection starts dictation and requires the user to finish dictation; it is not a background wake-word service.
- For cloud, a configured OS credential store is required to save keys. Environment keys are supported: OPENAI_API_KEY, ANTHROPIC_API_KEY, GEMINI_API_KEY, GROQ_API_KEY, XAI_API_KEY, DEEPSEEK_API_KEY, OPENROUTER_API_KEY, ELEVENLABS_API_KEY and DEEPGRAM_API_KEY. Do not put keys in source or frontend environment variables. Provider model discovery is not inference verification. Cloud audio/chat can incur charges. Never bind this local API to a public interface.
- Realtime model can be set in the backend environment with VAIKUNTH_REALTIME_MODEL (default gpt-realtime). Requires microphone permission, network, supported browser and provider access.
- Voice model staging files can be cleared after a failed or cancelled download. Downloads check the server byte range and ETag for resumes; the locally generated SHA-256 manifest detects changes to completed staged files but is not an upstream signature or pinned provenance guarantee. Model packages are independently licensed; confirm licenses before redistributing.
- AI selection persists in VAIKUNTH_AI_DIR (default ~/.vaikunth/ai). Voice settings and models persist in VAIKUNTH_VOICE_DIR (default ~/.vaikunth/voice). Use separate directories for dev/test and production.

### Verify locally (Windows PowerShell, from project root)
```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt -r backend/requirements-voice.txt -r backend/requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q backend/tests
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```
In another terminal:
```powershell
cd web
npm install
npm run build
npm run dev
```
Open http://127.0.0.1:5173. Install/start Ollama separately. Then use the setup screens. See INTEGRATION-QA.md for acceptance gates and known limitations.

## v0.3.2 — Voice integration and qualification
This version supersedes v0.3.1's limited voice integrations. Read **VOICE-COMPLETION-QA.md** for the authoritative current status and exact remaining acceptance gates; previous reports are historical. The new source includes Google Cloud/Azure/AssemblyAI/Fish Audio/AWS speech adapters, Gemini Live audio streaming, a chat-level Live Voice shortcut, foreground wake activation with a configurable phrase, optional trained ONNX wake detector and automatic silence stop, and optional offline eSpeak. Install FFmpeg on PATH for audio normalization and eSpeak NG for basic offline speech. Optional trained wake support requires `backend/requirements-wake.txt`, installed runtime assets, and your own reviewed `vaikunth.onnx` model. New cloud adapters and real-time/wake paths need account/device/model verification; no real paid calls or physical audio device tests have been run. The real eSpeak-generated sample is included in `qa-evidence/`. All 47 backend tests passed; all 6 TSX syntax checks passed, full frontend build blocked by unavailable dependencies.

## v0.4.0 — Vision Intelligence (source milestone)

See **VISION-QA.md** for the authoritative scope, test evidence and acceptance gates. Settings → Setup Vaikunth → Setup Vision now contains twelve sections: Local Vision, Air Vision, Live Vision, Screen Vision, Camera Vision, Image & Documents, OCR, Visual Guidance, Vision Devices, Vision Studio, Privacy and Diagnostics. Chat includes Image, Screen and Camera shortcuts; visual answers can be added as text to the conversation and read aloud. Dictated questions reuse Setup Voice.

- Local Ollama VLM model library reuses the AI download manager, with independent vision preferences in `VAIKUNTH_VISION_DIR` (default `~/.vaikunth/vision`). Ten provider routes are implemented with existing or dedicated secure credentials. No automatic cloud fallback; every cloud image request identifies the selected provider/model and requires explicit consent.
- Install Tesseract, Poppler and FFmpeg on PATH, in addition to the Python requirements. One user-selected PDF page or video frame is processed at a time. Images are validated, capped at 20 MiB and 24 million pixels, normalized and stripped of metadata. Manual masking and cropping apply before inference. OCR highlights are rendered on the processed image, not system-wide.
- Browser camera and screen sharing start only on a user gesture and release tracks when stopped, hidden or unmounted. Local live analysis is bounded to ten frames, no automatic cloud streaming. A selected image is processed transiently; user-approved text can enter chat history. No camera recording or permanent visual archive is intentionally stored.
- 78 backend tests passed, including real OCR in English, Hindi and Marathi, actual PDF/video processing and all ten controlled provider paths. Seven TSX syntax checks passed. Full React build and device/cloud/neural model acceptance remain pending; npm DNS is blocked in this environment. Native overlays, advanced computer vision engines, complete-document/video understanding, simultaneous realtime audio/video and native device integrations remain pending.

## v0.5.0 — Shared setup platform foundation

Current source extends v0.4.0 with 22 additional setup entries (25 total). Open **Settings → Setup Vaikunth**. Real local records support memory, knowledge, skill and agent prompts, bookmarks, reminders, projects, drafts, device inventory and more. Owner/personality preferences are available only in explicitly opted-in local chat context; no stored memory is sent to cloud models. Chat persistence is opt-in via Save conversation; load from Setup Memory. Local SQLite, calculator, audit metadata, main-chat appearance preferences and encrypted setup backup/restore are operational at the API level. No native desktop control, autonomous agent execution, external app connection, vector search or cloud sync is implied by these pages. See `PLATFORM-QA.md` for precise scope, security boundaries, tests and remaining acceptance. SQLite is plaintext; encrypted backups do not include credentials, model files or prior module settings. Do not expose this development API publicly.

## v0.6.0 — Everyday sidebar navigation

Open the hamburger to access all fifteen everyday destinations, recent saved conversations, current chat, New chat, manual Save conversation, My Profile and Settings. The everyday views reuse the shared local record platform rather than duplicating configuration. Search spans local saved records and opens exact matches; Projects and Tasks use filtered workspace records; Today shows due reminders and open tasks; My Files exposes imported text and creation records, not unrestricted filesystem access. All 25 configuration modules remain under Settings → Setup Vaikunth. 106 backend tests and 12 real loopback HTTP smoke checks passed; 10 TypeScript syntax checks passed. Full React build and browser/native acceptance remain pending. See `SIDEBAR-QA.md` for precise scope and browser checklist.

## Local Windows acceptance update - 2026-12-07

The Windows development pass completed a clean Python dependency check, 105 backend tests passed with 2 environment-dependent skips, and the React TypeScript/Vite production build passed. The sidebar acceptance exercised all 15 everyday destinations and all 25 Setup Vaikunth modules in the browser, including the 390 px mobile menu with no horizontal overflow. Local Ollama chat and Qwen vision inference returned real model output. FFmpeg, Poppler, Tesseract OCR and eSpeak NG were installed and verified; English, Hindi and Marathi OCR returned expected text through the live API. A local microphone capture and speaker playback was completed with user confirmation. Details, exact scope, and remaining limitations are recorded in `SIDEBAR-QA.md` and the ignored local report under `.local/dev/acceptance-report.md`.

Use `scripts/setup-dev.ps1`, `scripts/test-all.ps1`, `scripts/start-dev.ps1`, and `scripts/stop-dev.ps1` for the local workflow. The dev data and logs are isolated under ignored `.local/dev/`; services bind to loopback. The current backend health endpoint reports ready with `llama3.2:latest`. Native Tauri compilation and camera/screen device acceptance remain future work.

## v0.7.0 - Native Windows desktop foundation

The same React/Vite frontend serves web and Tauri 2. The Windows shell adds a decorated resizable window, icon, per-user window geometry, a system tray, the default Ctrl+Alt+Shift+V visibility shortcut, opt-in Windows test notifications, and emergency audio/visual capture stop. FastAPI runs as an owned child on a random loopback port, protected with an in-memory per-launch token. Packaged mode uses an onedir PyInstaller backend; development mode uses the current workspace Python environment.

Use `scripts/start-desktop-dev.ps1` for the hot-reload desktop session and `scripts/build-desktop.ps1` for a Windows executable and per-user NSIS installer. The packaged app uses `%APPDATA%\Vaikunth`; development uses ignored `.local/dev/desktop-data`. There is no automatic migration from browser/development records. Ollama/models and optional FFmpeg/Tesseract/Poppler/eSpeak tools remain external dependencies. Installer signing, install/upgrade/uninstall qualification, native device acceptance and production release approval remain open. See `DESKTOP-QA.md`, `DESKTOP-ARCHITECTURE.md`, `WINDOWS-DEVELOPMENT.md`, `WINDOWS-BUILD.md`, `SECURITY.md`, and `FEATURE-ROADMAP.md`.


## Advanced Chat Workspace
Open Chat from the grouped main sidebar to organize persistent conversations in nested folders, link existing projects/tasks, manage versions and collections, and inspect scoped context. Existing saved conversation IDs remain unchanged. Auto-save is opt-in. The new source is tested at the backend level; see [CHAT-WORKSPACE-QA.md](CHAT-WORKSPACE-QA.md) for precise implementation, limitations and Windows acceptance gates. Existing desktop release version remains 0.7.0 until requalification.
