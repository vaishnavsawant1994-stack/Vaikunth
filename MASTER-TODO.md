# Master To-do - current execution queue

**Source checkpoint:** `91526ef64f06b076bdad8835a694d02d9185dc92` on `main`. Exact-source Windows CI run `50579729377` passed; its parent `0a664bd373e4935589c52ce1d774628c50701764` passed run `50579079257`.

## Current phase counts

- CHAT: **11/16 accepted**, 4 partial, 1 pending. CHAT-J is accepted for its consolidated phase scope.
- VUAE: **73/77 registered requirements accepted**, 4 partial. Package-level VUAE-09 requirement coverage remains incomplete.
- VUWE: **27/93 reconstructed requirements accepted**, 6 partial, 60 not accepted.
- These are different registers; do not add them into an unverified major-package aggregate.

## CHAT-J - accepted

The only deferred CHAT-J-specific acceptance gate in the consolidated matrix (installed protected MP3/MP4 upload and local-only transcription) passed in the isolated package. Additional installed protected PNG OCR and scanned-PDF page-specific OCR passed; the protected archive path and backup regressions are recorded. Tiny Whisper word errors have no approved numeric quality threshold. Installer upgrade/reinstall remains CHAT-O/P; whole-database and derived-data boundaries remain CHAT-M. The synthetic protected media QA profile contains only its generated folder and Chat data; no owner content was used.

## Active task - CHAT-L native Windows selected-frame Vision

- The approved Windows Graphics Capture picker is now open in the isolated current-source Tauri app with a synthetic Notepad target. The owner must select that target and choose Share; after that, verify the transient preview, local analysis result, cancellation/cleanup and integrity.
- Do not use terminal-driven Windows system-dialog automation. The current gate is waiting for the already-authorized user selection; continue other independent work if it remains unanswered.
- Gemini Live Voice remains accepted from the user-confirmed Web call; do not repeat the cloud-audio request.

## Independent next work

1. Continue VUWE-R023: Web and current-source Tauri grouped-tab transfers, Web split docking, and Web split-to-tab transfer passed with draft/history retention. Native detached-window transfer and installed-package acceptance remain open. Grouped-tab evidence is recorded in `VUWE-DEVELOPMENT-TRACKER.md` and commit `0a664bd`.
2. CHAT-M focused privacy regressions passed 6/6 for sealed summaries/analysis, no plaintext suggestion writes, protected drafts, locked metadata, unlock-gated semantic retrieval, and protected attachments. Continue safe cross-scope move/derived-data boundaries and isolated packaged/restart checks; whole-SQLite encryption is not claimed.
3. Continue CHAT-N approved registered-tool workflows, cancellation/recovery and native/package acceptance through the shared Action Engine. Arbitrary code execution remains out of scope.
4. Continue CHAT-O install/upgrade/reinstall data-preservation, uninstall and backend/token lifecycle checks using an isolated dataset; document the unsigned release decision.
5. Continue remaining VUAE partial rows: VUAE-03-05 packaged native reminder notification, VUAE-04-07 local calendar notification, VUAE-12-02 physical microphone acceptance, and VUAE-12-03 cross-surface workflow acceptance. Synthetic dictation-to-preview does not count as human-mic acceptance.
6. Continue the remaining VUWE reconstructed register and package journeys; distinguish implementation, browser/native evidence, and acceptance.
7. Reconcile approved Setup/everyday/roadmap requirements and finish integrated CHAT-P qualification only after dependencies close.

## Release gate

Vaikunth v0.8 remains unqualified. Keep version baseline at v0.7.0 until mandatory CHAT, VUAE, VUWE, security, native installer, exact-source CI and integrated acceptance gates pass. Never claim blocked or untested requirements as accepted.
