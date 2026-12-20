# Master To-do - current execution queue

**Source baseline:** `a1e0229670619c7d587fa11f3cc6b089106bad14`, `main`; exact-source Windows CI `50572061126` was in progress at last check. Its parent source `692055eb929242ced9e3dd4238c6a45a4d0287db` CI `50571728018` was also in progress; prior `b2a22e7415f7ce9bbeb31a62682c4931368decaa` CI `50570421369` passed.

## Active package: CHAT-J - installed protected MP3/MP4

1. Fetch and verify exact-source CI artifact (done: run `50566679015`; CI completed successfully).
2. Side-by-side current-user install (done): uniquely identified `Vaikunth CHAT-J QA`, separate Start Menu folder, install path `web/.local/qa-chatj-installed-current/app`; installer SHA-256 `B30C3212CE3CAA3AEF858791049B7610935B95AADB03D213E6A04935604FEF07`. Existing per-user registrations were preserved. App and bundled backend launched with separate setup, voice, vision, logs, and WebView data paths.
3. Passed in the isolated installed QA package: Whisper Tiny was downloaded using the app UI; a local-only synthetic protected Chat used installed Qwen; synthetic MP3 (24,076 bytes) and audio-only MP4 (22,404 bytes) uploaded into encrypted private Files; both `/api/voice/transcribe` requests returned `200` with no cloud requests. MP3 decrypted download via the installed backend was `200`, byte-identical to source SHA-256. Tiny-model transcripts were inaccurate (`make unlocal...` / `make us local...`), so format/routing/privacy path passed but transcription accuracy did not.
4. Passed privacy/lifecycle checks: transcript text was transient and absent from searchable DB text; private attachment metadata used encrypted `v1.` envelopes and blobs had `VPA1` prefix with plaintext absent; folder lock cleared the open view; locked conversation-message and attachment-download reads returned `423`; UI removal plus API cleanup left zero private attachments/files. SQLite `integrity_check=ok`, FK violations `0`. The disposable profile currently retains one synthetic protected folder/key and one synthetic Chat with two encrypted messages; no owner data is present.
5. Still pending for CHAT-J: packaged OCR, supported media preview/playback breadth, other generated/archive/backup attachment cases, exact CI artifact install/upgrade/reinstall lifecycle, full QA-profile cleanup, and transcription-quality acceptance. This slice does not close CHAT-J or CHAT-O.
5. Update CHAT-J tracker and acceptance rows only for the passed scenario; run focused tests if source changes, then full suites before closing the package.

## Additional verified sub-gate: VUAE-12-02 - packaged Action Desk dictation

- The isolated installed app used Whisper Tiny and a synthetic eSpeak MediaStream to populate the real Action Desk dictation field; preview parsed the reminder correctly. Preview was not executed; action receipts remain `0`. Human microphone acceptance remains open; see `VUAE-ACCEPTANCE-REGISTER.md` and the dated tracker entry.

## Next package: CHAT-J residual media lifecycle, then CHAT-L - native Windows Vision

- Reuse the existing Tauri Graphics Capture picker and raw binary IPC. In isolated current-source app, select only the synthetic QA window, confirm the JPEG preview, run explicitly local Qwen Vision, inspect result, then stop/cancel and verify resources/results clear. Keep Gemini Live Voice recorded as accepted. The computer-use skill's required `node_repl`/`sky` tool is absent in this session; do not replace it with terminal-driven Windows UI automation. Continue independent work meanwhile.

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
