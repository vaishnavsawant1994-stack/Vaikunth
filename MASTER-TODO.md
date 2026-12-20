# Master To-do - current execution queue

**Source checkpoint:** Pushed HEAD `9bcf31d20fbf9e8bcfc24cd35c811ddef3284b34` on `main`; the schema-constrained local-analysis source change is in the working tree and ready for commit. Full local checks passed on that source: 548 backend, 296 frontend, TypeScript/Vite, Rust 28/28, Cargo check, desktop runtime/security 4/4; the isolated real protected Qwen API path also passed. Exact-source Windows CI for the current pushed HEAD is still in progress; the new source needs its own CI run after push. The isolated 118.40 MiB NSIS QA package built, installed, and passed conflicting-draft and latest-history dock checks. Prior source `6309ef6c83a2727de815d29d1cc53dc0d890775e` passed exact-source CI `50597294614`; prior exact-source CI run `50595925756` passed for `040bfc4`.

## Current phase counts

- CHAT: **11/16 accepted**, 4 partial, 1 pending. CHAT-J is accepted for its consolidated phase scope.
- VUAE: **73/77 registered requirements accepted**, 4 partial. Package-level VUAE-09 requirement coverage remains incomplete.
- VUWE: **27/93 reconstructed requirements accepted**, 6 partial, 60 not accepted.
- These are different registers; do not add them into an unverified major-package aggregate.

## CHAT-J - accepted

The only deferred CHAT-J-specific acceptance gate in the consolidated matrix (installed protected MP3/MP4 upload and local-only transcription) passed in the isolated package. Additional installed protected PNG OCR and scanned-PDF page-specific OCR passed; the protected archive path and backup regressions are recorded. Tiny Whisper word errors have no approved numeric quality threshold. Installer upgrade/reinstall remains CHAT-O/P; whole-database and derived-data boundaries remain CHAT-M. The synthetic protected media QA profile contains only its generated folder and Chat data; no owner content was used.

## Active task - CHAT-L native Windows selected-frame Vision

- A current-source isolated native attempt opened the Windows picker, which disappeared without returning a selected frame; the UI remained pending. No user selection or local result was confirmed. Diagnose the capture command's picker completion/cancellation lifecycle before repeating; do not bypass the picker with terminal-driven system-dialog automation.
- Gemini Live Voice remains accepted from the user-confirmed Web call; do not repeat the cloud-audio request.

## Independent next work

1. Continue VUWE-R023: Web and current-source Tauri grouped-tab transfers, Web split docking, Web split-to-tab transfer, and current-source Tauri detached-window transfer passed with draft/history retention. Installed-package detached-to-main draft return, existing-tab latest-history refresh (4/4 to 6/6), and conflicting-draft preservation passed. Different main and detached drafts remain in separate tabs over one canonical conversation record. In-flight/cancelled request-state transfer remains open; keep R023 Partial. Evidence is in `VUWE-DEVELOPMENT-TRACKER.md` and `VUWE-ACCEPTANCE-REGISTER-RECONSTRUCTED.md`.
2. CHAT-M: the real local protected flow now passes with schema-constrained Qwen 0.5B analysis and auto-title; ciphertext-at-rest, summary acceptance, locked denial (423), and SQLite integrity were verified. Continue protected cross-scope move/delete/migration, other derived-data boundaries, and isolated packaged/restart checks. Whole-SQLite encryption is not claimed.
3. Continue CHAT-N approved registered-tool workflows, cancellation/recovery and native/package acceptance through the shared Action Engine. Arbitrary code execution remains out of scope.
4. Continue CHAT-O install/upgrade/reinstall data-preservation, uninstall and backend/token lifecycle checks using an isolated dataset; document the unsigned release decision.
5. Continue remaining VUAE partial rows: VUAE-03-05 packaged native reminder notification, VUAE-04-07 local calendar notification, VUAE-12-02 physical microphone acceptance, and VUAE-12-03 cross-surface workflow acceptance. Synthetic dictation-to-preview does not count as human-mic acceptance.
6. Continue the remaining VUWE reconstructed register and package journeys; distinguish implementation, browser/native evidence, and acceptance.
7. Reconcile approved Setup/everyday/roadmap requirements and finish integrated CHAT-P qualification only after dependencies close.

## Release gate

Vaikunth v0.8 remains unqualified. Keep version baseline at v0.7.0 until mandatory CHAT, VUAE, VUWE, security, native installer, exact-source CI and integrated acceptance gates pass. Never claim blocked or untested requirements as accepted.
