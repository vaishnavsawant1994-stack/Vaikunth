# Windows build and installer

Run `scripts/build-desktop.ps1` from any directory in the repository. It runs the TypeScript/Vite production build, packages the FastAPI backend as a PyInstaller onedir runtime, then invokes Tauri 2 to build the Windows executable and current NSIS target. Tauri verifies/downloads its pinned NSIS toolset when needed. The default installer mode is per-user; it does not require administrator rights. MSI is not configured.

Expected artifacts:

- Desktop executable: `web/src-tauri/target/release/vaikunth-desktop.exe`.
- NSIS installer: `web/src-tauri/target/release/bundle/nsis/`.
- Backend runtime: embedded in the Tauri app resources from `web/src-tauri/resources/backend/` (generated, ignored).

Hash release files after a successful bundle:

```powershell
Get-ChildItem .\web\src-tauri\target\release\bundle\nsis -File | Get-FileHash -Algorithm SHA256
```

The installer expects Ollama and one supported local model for AI. FFmpeg, Tesseract, Poppler and eSpeak are optional separately installed tools for their features; models are not bundled. This package is unsigned unless a legitimate organization signing certificate and secure CI signing workflow are configured. First-install, upgrade, uninstall and data-preservation qualification remain required before distribution.
