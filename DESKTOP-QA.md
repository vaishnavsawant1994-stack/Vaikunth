## Update 2026-12-21 - Later exact-source cross-build update check

A later isolated Windows test used 0.7.0 baseline artifact 17397751794 and exact-source 0.7.0 artifact 17407932734. The current installer exited successfully over the baseline install path and changed the installed executable hash; the same synthetic Chat and two messages reopened in the updated package. After uninstall, reinstall of artifact 17407932734 also preserved the same Chat and passed SQLite integrity / foreign-key checks. This supersedes the earlier observation below for the exercised same-version cross-build path only. It does not prove a semantic-version/schema upgrade or qualify v0.8.

# Native Windows desktop QA

**Current status note (2026-12-15):** this file retains historical native QA evidence. Current project/phase status is in [PROJECT-STATUS.md](PROJECT-STATUS.md) and [CHAT-DEVELOPMENT-TRACKER.md](CHAT-DEVELOPMENT-TRACKER.md). Windows CI run [49532022261](https://github.com/vaishnavsawant1994-stack/Vaikunth/actions/runs/49532022261) passed for source `ad5073598db507cdfb4ce1f859067533d97ea125`; successful build/artifact generation does not close installed-package feature acceptance, signing, or v0.8 qualification.

**Latest CHAT-O package evidence (2026-12-21):** the current checkout at tracker head `726d49c1117b1d2ff29c7b41abcc9e3332d4723f` passed exact-HEAD Windows CI run [50763203770](https://github.com/vaishnavsawant1994-stack/Vaikunth/actions/runs/50763203770). A locally built installer from that checkout was installed under an isolated `.local` QA profile. The actual installed Tauri/WebView2 UI completed a synthetic local Qwen Chat with 0 page errors; the bundled backend bound to loopback, rejected unauthenticated health requests with 403, rotated its random port on relaunch, and exited when its owned app window closed. The installer and installed-executable hashes and full details are recorded in `CHAT-DEVELOPMENT-TRACKER.md`. This adds current-source install/runtime/inference evidence; it does not close semantic-version/schema upgrade and rollback, the complete current-candidate installed feature matrix, or signing/release qualification.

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

The rebuilt per-user NSIS installer exited successfully and left the prior `window-state.json` SHA-256 unchanged (`34A2DB2EBDC42BF38EAEE54E8F4BD3991B41D736A1094FE5EC5BB13391CD2321`). It registered version 0.7.0, but its silent same-version run did not replace the older installed executable. I copied the rebuilt unsigned app executable into the existing per-user install folder and verified the installed hash matches the build. That installed window launched, displayed the Vaikunth interface, and connected to its authenticated local backend. A previous direct release build completed local Ollama chat; this final rebuild was not separately exercised with Ollama unreachable. Installer: `web/src-tauri/target/release/bundle/nsis/Vaikunth Desktop_0.7.0_x64-setup.exe` (115.90 MiB), SHA-256 `99CADF2684C0D473DA5238E77F8182427EF3FA3D535D564B20574E844703D1F3`. Unsigned executable: `web/src-tauri/target/release/vaikunth-desktop.exe`, SHA-256 `6F6A1763173F13BE95344A24591DD533C75B9E08CDF756CB76D80335148CC4D0`; the installed executable matches this hash. Checksums are in the ignored local `web/src-tauri/target/release/SHA256SUMS.txt`. The Settings test button returned `Windows notification sent.` The registered global shortcut hid the window while the process remained running. Uninstall preservation remains untested. Code signing is not configured. `Gemini Live` WebSocket trust integration has not been qualified for the native origin. Native notification preferences and reminder scheduling are not integrated; notifications do not run when the app is closed. Do not call the app production-ready.

## Commands

## 2026-12-20 current-source WebView2 screen-capture picker investigation

- The isolated current-source Tauri build now sets the authenticated local API's allowed origin to `http://tauri.localhost` in both debug and packaged modes. Before this correction, the debug runtime allowed `http://127.0.0.1:5173` while the real Tauri page origin was `http://tauri.localhost`, and Voice/Vision API requests failed with 403. In an isolated QA profile, `/api/health` returned 200 after the correction.
- Enabled WebView2's `msWebOOUI` browser UI for the configured main window and app-created detached/Mini windows while retaining Wry's other disabled features and autoplay policy. The compiled child command line contained the expected flags. Current-source Tauri build and Rust suite passed (**26 tests**); `backend/tests/test_desktop_runtime.py` passed (**4 tests**).
- Retested `getDisplayMedia()` through the native Screen Vision UI with installed local `qwen2.5vl:3b`. The request remained pending, no source picker/window appeared, and no frame was captured or analyzed. The isolated app closed and its backend/WebView exited; unrelated app processes were untouched. Native Windows screen/window Vision remains unaccepted; the source-picker flag is an investigated workaround, not a verified fix. Browser Web Vision evidence is separate.

```powershell
.\scripts\test-desktop.ps1
.\scripts\build-desktop.ps1
.\scripts\start-desktop-dev.ps1
```


## Isolated native QA profile override

- Set `VAIKUNTH_QA_PROFILE_ROOT` only for a disposable QA launch. The value must be an absolute local Windows path; the app rejects relative, traversing, and UNC paths. The opt-in overrides Tauri/WebView2 data and redirects the packaged backend setup, AI, Voice, Vision, and log stores below the QA root. With the variable absent, normal app paths are unchanged.
- Current-source Tauri development verification on 2026-12-22 used `.local/qa-webview-profile-dev-20261222/root`. The WebView2 process command line pointed to its `EBWebView` directory there; the authenticated backend wrote `setup/platform.sqlite3` under the same root. Database integrity was `ok`, foreign-key violations `0`, and records `0`. Rust: 33/33; cargo check and formatting check passed. This is development-window profile evidence, not installed-package acceptance.
