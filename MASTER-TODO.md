# Master To-do - current execution queue

**Source baseline:** `09f1bee14b223efaaa78c301a5469578552dc6ed`, `main`; exact-source Windows CI `50566679015` passed. Its unsigned artifact was safely installed side-by-side in a disposable current-user profile; protected media workflow acceptance is still open.

## Active package: CHAT-J - installed protected MP3/MP4

1. Fetch and verify exact-source CI artifact (done: run `50566679015`; CI completed successfully).
2. Side-by-side current-user install (done): uniquely identified `Vaikunth CHAT-J QA`, separate Start Menu folder, install path `web/.local/qa-chatj-installed-current/app`; installer SHA-256 `B30C3212CE3CAA3AEF858791049B7610935B95AADB03D213E6A04935604FEF07`. Existing per-user registrations were preserved. App and bundled backend launched with separate setup, voice, vision, logs, and WebView data paths.
3. Whisper Tiny is now installed through the app's explicit model-download UI in the isolated profile (`voice/models/whisper-tiny/model.bin`, 75,538,270 bytes). Synthetic MP3/MP4 fixtures are present under `web/.local/qa-chatj-installed-current/fixtures`; upload, ciphertext, round-trip, local transcription, no-cloud/no-Knowledge checks, lock denial, and cleanup are still pending.
4. Installed UI acceptance: created and protected a synthetic empty folder with passphrase plus current-account protection; accepted native confirmations during the earlier delete drill. That drill ended with SQLite `integrity_check=ok` and zero folder/key/message rows. The current preparation run has recreated one synthetic empty protected folder/key and zero message rows; final cleanup remains pending.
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
