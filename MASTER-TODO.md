# Master To-do - current execution queue

**Source baseline:** `0924cb60ef40579edb6015e5584b6f6746ea373c`, `main`; exact-source Windows CI `50564819414` passed and produced an unsigned installer artifact (118,905,628 bytes, SHA-256 `30eb99ff5df63d46a6e8a18cbf881e4186ae6cfdcb996992930ffd8d6521b803`).

## Active package: CHAT-J - installed protected MP3/MP4

1. Fetch and hash-check the exact-source installer artifact (done: run `50559750169`; local ZIP SHA-256 `7DE996C571318B811C2790DF35BF9CDD4959E4009C148A58FA69A5D670AC1319` matches GitHub). Before running NSIS, establish a side-by-side install method that preserves three existing per-user registrations and the IDE-open CHAT-I install. No installer was launched.
2. Install/use it only in a new per-user disposable profile with isolated install/data/WebView/backend paths; do not reuse or overwrite the IDE-open `qa-chat-i-installer-current` directory.
3. Use synthetic protected Chat/folder and synthetic MP3/MP4 fixtures; verify upload, ciphertext at rest, unlocked round-trip, local Whisper transcription, no cloud requests, no Knowledge persistence, locked-folder denial, removal/journal cleanup and SQLite integrity.
4. After a safe side-by-side install is established, delete only synthetic records using the app UI/API and verify profile integrity; capture sanitized evidence.
5. Update CHAT-J tracker and acceptance rows only for the passed scenario; run focused tests if source changes, then full suites before closing the package.

## Next package: CHAT-L - native Windows Vision

- Reuse the existing Tauri Graphics Capture picker and raw binary IPC. In isolated current-source app, select only the synthetic QA window, confirm the JPEG preview, run explicitly local Qwen Vision, inspect result, then stop/cancel and verify resources/results clear. Keep Gemini Live Voice recorded as accepted. If the picker fails, diagnose API/owner-window/permission/thread/IPC behavior; do not repeatedly relabel an unobserved path as accepted.

## VUWE continuation checkpoint - R023

- Floating `Move to tab` is implemented in commits `5098b70` and `0924cb6`; frontend tests (295/295) and TypeScript/Vite passed. Browser interaction did not complete, so VUWE-R023 remains Not accepted and the VUWE total remains 27/93. Continue with the CHAT-J acceptance gate above, then CHAT-L; return to R023 for runtime diagnosis and acceptance.

## Other remaining Advanced Chat

- CHAT-M: complete the approved privacy/derived-data threat matrix and packaged/restart cases without adding whole-DB encryption claims.
- CHAT-N: close approved Agent action, restart, cancellation, recovery and native/package gates through the shared Action Engine.
- CHAT-O: isolated fresh install, upgrade/reinstall preservation, uninstall and recovery tests; document unsigned/signing decision.
- CHAT-P: integrated release candidate only after all required phases and exact-source CI pass.

## VUAE and VUWE

- Reconcile all 77 VUAE rows and add scoped VUAE-09 rows only after defining approved minimal connected-service acceptance and required external credentials/consent.
- Execute VUAE built-in productivity, scheduling, native notification, Voice and cross-surface integration gates; do not infer package acceptance from existing accepted row counts.
- Complete the 61 unaccepted and 5 partial VUWE rows, then all 20 WM package journeys; resolve the reconstructed-register limitation if original IDs/text become available.

## Release and project scope

- Reconcile stale `PROJECT-STATUS.md`, README pointers and roadmap milestone notes against current trackers.
- Inventory approved modules beyond CHAT/VUAE/VUWE; distinguish mandatory requirements from roadmap proposals and request only specific credentials/permissions where necessary.
- Continue independent tasks while CI or physical interaction is pending.

## Current owner action

Native Vision requires a person to select the synthetic QA window in the Windows capture picker if UI automation cannot access that picker. Do not use an owner screen or sensitive window.
