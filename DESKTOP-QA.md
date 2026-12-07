# Native Windows desktop QA

## Current implementation

- Tauri 2 window reuses the existing React app and has native decorations, minimum dimensions, app icons, high-DPI WebView rendering, and saved/restored geometry.
- FastAPI starts as a Tauri-owned child on a random 127.0.0.1 port. Each run gets a new token; the API rejects missing/wrong tokens and untrusted preflight origins. Exit requests graceful authenticated shutdown, then waits and kills only that owned child if it fails to exit.
- Tray, safe global shortcut, Windows notification plugin, emergency capture-stop event and desktop resource capabilities are implemented.
- Browser mode remains operational.

## Automated evidence

- Backend: full Windows suite: 103 passed, 7 skipped. Desktop runtime/security suite: 3 passed, including five authenticated start, health, shutdown, and port-reuse cycles.
- Frontend: `npm run build` passed TypeScript checks and Vite 7.3.8 production bundling.
- Rust: `cargo fmt --check`, `cargo test` (2 unit tests), and `cargo check` passed in `scripts/test-desktop.ps1`.
- PyInstaller: `scripts/build-backend.ps1` successfully generated an onedir runtime under ignored `.local/desktop-python/dist` and staged it under ignored `web/src-tauri/resources/backend`.
- Voice dependency compatibility: `faster-whisper 1.2.1` still calls `av.open(..., metadata_errors=...)`, removed by PyAV 19. `backend/requirements-voice.txt` now constrains `av>=11,<19`; PyAV 18.1.1 decoded and transcribed a local WAV sample successfully. The sample result was intelligible but not exact, so this proves the decoder path works, not speech-quality acceptance.
- Windows prerequisites: Rust MSVC, C++ x64 Build Tools, SDK 10.0.26100.0, and WebView2 present. NSIS is not preinstalled; Tauri's Windows bundler can download its pinned toolset and verify its hash.

## Native runtime gates

The actual Tauri window launched, rendered the existing Vaikunth interface, and connected to its per-launch authenticated local API. A local Ollama chat returned `VAIKUNTH NATIVE LOCAL CHAT OK`. A direct release runtime also launched, showed `Local AI connected`, and returned `Package run time is OK.` from local Ollama. Read Aloud played speech. The screen share picker was exercised, a single `Jarvis` window was selected, and Windows confirmed that Vaikunth was sharing a window; the selected preview was black, so local vision inference was not qualified. The camera permission prompt was accepted for the authorized local test, but the camera stream did not become active. No selected images are retained or uploaded.

Microphone capture was activated in the native app; a completed short user utterance was not verified, so live dictation acceptance remains pending. Offline Whisper decoder/transcription was verified from a local WAV file as above. Tray interaction, global shortcut, Windows notification test, successful camera capture, screen-frame analysis, geometry persistence, and window restart remain pending. Install, upgrade, uninstall, and preservation of existing user data have not been tested.

The final per-user NSIS install/upgrade exited successfully, registered version 0.7.0, launched the installed window, and left the prior `window-state.json` SHA-256 unchanged. The release runtime connected to the local backend; its direct build completed local Ollama chat. The Settings test button returned `Windows notification sent.` The registered global shortcut hid the window while the process remained running. Installer: `web/src-tauri/target/release/bundle/nsis/Vaikunth Desktop_0.7.0_x64-setup.exe` (115.90 MiB), SHA-256 `202CC03CD1D9A55017F45523596DF3E10F40EAEC5D484AACB4A7FE216E8C44DD`. Unsigned executable: `web/src-tauri/target/release/vaikunth-desktop.exe`, SHA-256 `A3DC1A5C45D6D6E53D47845ECA24EAB07F50D6B03968F114D2B2EB9494C10E59`. Checksums are in the ignored local `web/src-tauri/target/release/SHA256SUMS.txt`. Uninstall preservation remains untested. Code signing is not configured. `Gemini Live` WebSocket trust integration has not been qualified for the native origin. Native notification preferences and reminder scheduling are not integrated; notifications do not run when the app is closed. Do not call the app production-ready.

## Commands

```powershell
.\scripts\test-desktop.ps1
.\scripts\build-desktop.ps1
.\scripts\start-desktop-dev.ps1
```
