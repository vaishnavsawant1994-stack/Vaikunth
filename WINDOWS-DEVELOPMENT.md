# Windows development

## Prerequisites observed on the development machine

- Windows 11 x64.
- Rust stable MSVC `x86_64-pc-windows-msvc`, Cargo and rustup.
- Visual Studio Build Tools 2022 with the x64 C++ compiler components; Windows SDK `10.0.26100.0`.
- WebView2 Runtime is present. Tauri's Windows prerequisites page states WebView2 is included on supported Windows 10/11 systems. [Tauri Windows prerequisites](https://v2.tauri.app/start/prerequisites/)
- Python 3.12 virtual environment, Node.js 24/npm 11, Ollama and local model(s).
- Tauri CLI 2.13.x, Rust Tauri 2.13.x and native plugins are pinned by npm and Cargo lockfiles.

## Start the desktop development window

From PowerShell at `F:\Vaikunth`:

```powershell
.\scripts\start-desktop-dev.ps1
```

The launcher sets isolated ignored data folders under `.local/dev/desktop-data`, starts/reuses the workspace Vite server on `127.0.0.1:5173`, then starts the Tauri debug app. React HMR is provided by Vite. The FastAPI runtime starts inside the native host process lifecycle on a random loopback port and uses Uvicorn without reload. Python code changes require closing and reopening the app; Rust changes recompile through Tauri CLI. Closing the app requests an authenticated backend shutdown. The development launcher then stops only the Vite process it started.

The native app requires Ollama separately. Default model is `llama3.2:latest`; change it in Setup AI if unavailable. The browser workflow remains `scripts/start-dev.ps1` and is independent. It normally uses API port 8000 and web port 5173. If another local service occupies either port, choose free ports explicitly, for example:

```powershell
.\scripts\start-dev.ps1 -ApiPort 8002 -WebPort 5175
```

The launcher validates that the ports differ and binds both services to loopback. Vite proxies API requests to the configured API port, and the backend allows the matching configured loopback web origin. Use `scripts/stop-dev.ps1` to stop only processes recorded by this launcher.

In VS Code, use `Terminal > Run Task` and select `Vaikunth: Start Desktop Dev`, `Vaikunth: Test Desktop`, or `Vaikunth: Build Desktop Installer`.

## Development data and logs

Desktop development preferences, SQLite records, models and data are isolated under `.local/dev/desktop-data`. Packaged data uses `%APPDATA%\Vaikunth\{setup,ai,voice,vision}`. No automatic migration from existing web or development data occurs. Back up and inspect before designing a future explicit migration. Secrets remain in the OS credential store or environment variables. Existing SQLite records are not encrypted at rest; backup exports use their existing encrypted backup flow.

## Troubleshooting

- Port 5173 occupied: the desktop launcher reuses a valid local Vaikunth Vite server. It refuses unrelated listeners. For the separate browser development workflow, select free ports with `-ApiPort` and `-WebPort`.
- Backend startup: packaged runtime logs are stored in `%APPDATA%\Vaikunth\logs`; development startup errors are shown by the Tauri CLI.
- Build Tools: ensure the Visual Studio Build Tools C++ x64 components and a Windows 10/11 SDK are installed and restart the terminal after changing the installation.
- Camera/screen access depends on Windows privacy settings and WebView2 support; see `DESKTOP-QA.md` for observed device results.
- Local AI requires Ollama and a downloaded model. No cloud fallback occurs automatically.


## Isolated native QA profile override

- Set `VAIKUNTH_QA_PROFILE_ROOT` only for a disposable QA launch. The value must be an absolute local Windows path; the app rejects relative, traversing, and UNC paths. The opt-in overrides Tauri/WebView2 data and redirects the packaged backend setup, AI, Voice, Vision, and log stores below the QA root. With the variable absent, normal app paths are unchanged.
