# Vaikunth Desktop architecture

## Shared application

The existing React/TypeScript/Vite interface is compiled once and used by both the browser and Tauri 2 WebView. Native code and permissions live in `web/src-tauri`. The desktop shell uses Tauri 2.13 with a decorated, resizable 1280x850 window, 900x650 minimum dimensions, an application icon, and saved window geometry. The web app remains available.

## Runtime ownership

Tauri starts one FastAPI process on a random loopback port. Development starts the workspace Python interpreter; release starts a PyInstaller onedir backend resource. The backend binds only to `127.0.0.1`, uses a per-launch 256-bit random token inherited through the child environment, and only accepts that token plus the configured Tauri origin. HTTP CORS allows the named web development origins and Tauri's packaged origin without credentials. The React bridge obtains the token through a narrowly scoped Tauri invoke command and injects it only into `/api/` requests. No arbitrary shell/filesystem command is exposed to the frontend.

Tauri sends a token-authenticated `/api/desktop/shutdown` request on application exit and waits up to five seconds before terminating the owned child as a fallback. The app does not kill a pre-existing Ollama service. Packaged records use `%APPDATA%\Vaikunth`; desktop development records use ignored `.local/dev/desktop-data`. Existing data is not migrated automatically.

## Native features

- System tray menu: open/show/hide, New Chat, Search, Today, Settings, capture stop, and Exit; a runtime status item is shown after the backend becomes ready.
- Global shortcut: `Ctrl+Alt+Shift+V` toggles the window. If registration conflicts, the app continues without the shortcut and emits a status event. Shortcut editing is not yet implemented.
- Windows notification plugin is registered with narrow capability permissions. Notifications are not yet connected to due reminders or a persistent background scheduler.
- Stop Capture stops browser microphone playback/dictation and requests active vision streams to release. Closing/hiding the app does not start capture.
- Native window position and size are saved under Tauri's per-user config directory and restored only when the saved position intersects an available monitor.

## Packaged backend tradeoff

PyInstaller builds a Windows onedir backend with the existing FastAPI, voice and vision Python runtime dependencies. Tauri bundles the files as private application resources. Models and Ollama are intentionally external and can be large; FFmpeg, Poppler, Tesseract and eSpeak remain separately installed system tools. This is not a self-contained offline installer. Backend model downloads are user initiated. Some optional cloud adapters and WebSocket Realtime paths still require additional packaged validation; no cloud provider is invoked during build or tests.

## Trust boundary and limitations

The desktop token protects the local HTTP API against unrelated websites and local processes that do not control the Tauri UI. It is held in host memory and delivered to the trusted WebView over Tauri IPC. A WebView compromise or arbitrary code executing in the Vaikunth frontend can use that token. The API is not an OS security boundary against the same user's processes. CSP, CORS, local host checks and strict Tauri capabilities reduce exposure. Browser development mode keeps its existing loopback-only model. The app does not offer unrestricted shell execution, computer control, background screen capture, or automatic startup with Windows.
