# Master To-do - current execution queue

**Source checkpoint:** Pushed HEAD `59184547e8249219c4a7486ef805b602261ca222` on `main`; exact-source Windows CI run `50616921308` is in progress at backend tests. Runs `50616601629` (`454e93a`) and `50616476409` (`aaa6466`) are also still in progress. Run `50614705181` passed for earlier source `45a78ee`, before the transfer-gate source. Integrated local backend suite passed 560 tests; focused protected-scope regressions passed 5/5. After the VUWE transfer-gate change, focused frontend tests passed 7/7, the full frontend suite passed 298/298, and TypeScript/Vite passed (690.64 KB JS / 200.67 KB gzip; existing advisory). Desktop suite passed profile isolation, Rust 28/28, Cargo check and runtime/security 4/4. CHAT-L current-source native selected-window Vision preview, local analysis, synthetic-text recognition and Stop/clear are owner-confirmed. Installer lifecycle remains CHAT-O/P. Current phase counts: CHAT 12/16 accepted, 3 partial, 1 pending; VUAE 73/77 rows accepted, 4 partial; VUWE 27/93 accepted, 6 partial, 60 not accepted. v0.8 remains unqualified.

## Current phase counts

- CHAT: **12/16 accepted**, 3 partial, 1 pending. CHAT-A through CHAT-L are accepted for their defined phase scopes.
- VUAE: **73/77 registered requirements accepted**, 4 partial. Package-level VUAE-09 requirement coverage remains incomplete.
- VUWE: **27/93 reconstructed requirements accepted**, 6 partial, 60 not accepted.
- These are different registers; do not add them into an unverified major-package aggregate.

## CHAT-J - accepted

The only deferred CHAT-J-specific acceptance gate in the consolidated matrix (installed protected MP3/MP4 upload and local-only transcription) passed in the isolated package. Additional installed protected PNG OCR and scanned-PDF page-specific OCR passed; the protected archive path and backup regressions are recorded. Tiny Whisper word errors have no approved numeric quality threshold. Installer upgrade/reinstall remains CHAT-O/P; whole-database and derived-data boundaries remain CHAT-M. The synthetic protected media QA profile contains only its generated folder and Chat data; no owner content was used.

## Active task - CHAT-M protected-scope security closeout

- Current-source native Vision selected-window preview, local analysis, synthetic-text recognition, and Stop/clear were confirmed by the owner. This was a Tauri development window; installed-package acceptance remains CHAT-O/P. No Gemini Live repeat is needed.
- Implemented: protected-to-protected private attachment re-encryption with integrity checks and transactional cleanup; unexecuted Agent-plan rekeying across protected and ordinary folders; existing canonical content/draft/metadata migration; safe refusal for completed Agent actions/receipts, Master Chat references and ordinary linked Knowledge files. These do not close CHAT-M.
- Remaining: coordinated migration or supported lifecycle for completed Agent records/receipts, linked Knowledge attachments and remaining applied derived data; broader derived-data boundary review; protected-scope deletion lifecycle beyond empty folders; packaged/restart security acceptance. Preserve fail-closed behavior where a safe coordinated migration is not implemented. Whole-SQLite encryption is not claimed.

## Independent next work

1. Continue VUWE-R023: Web and current-source Tauri grouped-tab transfers, Web split docking, Web split-to-tab transfer, and current-source Tauri detached-window transfer passed with draft/history retention. Installed-package detached-to-main draft return, existing-tab latest-history refresh (4/4 to 6/6), and conflicting-draft preservation passed. New current-source guards block transfer while inference, save or paging is active and block detach with unsaved messages; focused regressions passed. This does not transfer an in-flight request, so completion/cancellation ownership and remaining package gates keep R023 Partial. Evidence is in `VUWE-DEVELOPMENT-TRACKER.md` and `VUWE-ACCEPTANCE-REGISTER-RECONSTRUCTED.md`.
2. CHAT-M: real local protected flow passes with schema-constrained Qwen 0.5B analysis and auto-title; ciphertext-at-rest, summary acceptance, locked denial (423), and SQLite integrity were verified. Protected conversation and attachment migration plus unexecuted Agent-plan rekeying are implemented and regression-tested. Continue derived-data boundaries for completed actions/linked Knowledge files, safe deletion lifecycle, and installed/restart acceptance. Whole-SQLite encryption is not claimed.
3. Continue CHAT-N approved registered-tool workflows, remaining cancellation/recovery and native/package acceptance through the shared Action Engine. Current-source Web pending-plan cancellation now passed with no task/receipt writes; installed/native coverage remains open. Arbitrary code execution remains out of scope.
4. Continue CHAT-O install/upgrade/reinstall data-preservation, uninstall and backend/token lifecycle checks using an isolated dataset; document the unsigned release decision.
5. Continue remaining VUAE partial rows: VUAE-03-05 packaged native reminder notification, VUAE-04-07 local calendar notification, VUAE-12-02 physical microphone acceptance, and VUAE-12-03 cross-surface workflow acceptance. Synthetic dictation-to-preview does not count as human-mic acceptance.
6. Continue the remaining VUWE reconstructed register and package journeys; distinguish implementation, browser/native evidence, and acceptance.
7. Reconcile approved Setup/everyday/roadmap requirements and finish integrated CHAT-P qualification only after dependencies close.

## Release gate

Vaikunth v0.8 remains unqualified. Keep version baseline at v0.7.0 until mandatory CHAT, VUAE, VUWE, security, native installer, exact-source CI and integrated acceptance gates pass. Never claim blocked or untested requirements as accepted.
