# Master To-do - current execution queue

**Latest application source checkpoint:** `cf1f5d2f46acd9bde8a7ee7341d95dc96f3afcd4` on `main`; Exact-source Windows CI run [`50673297861`](https://github.com/vaishnavsawant1994-stack/Vaikunth/actions/runs/50673297861) is in progress. Preceding source `fa133add0b7c688a2c8f105fe5537e9ddbc097ce` run `50672076978` also remains in progress. On `cf1f5d2`, full frontend suite passed **299/299**, TypeScript/Vite passed (**695.99 KB JS / 202.18 KB gzip**, existing large-chunk advisory), and actual isolated Web workspace create/appearance/project-link/archive/restore/removal interaction passed. Evidence is in `VUWE-ACCEPTANCE-REGISTER-RECONSTRUCTED.md`. VUWE-R047/R048 remain partial because Native UI, rename/duplicate, multi-workspace project-scope, and complete preservation checks are open. Previous successful exact-source CI remains run `50665324421` for source `999a5abd5b4feb9d5d249c3f923ea40d976fd06c` (**559 backend passed / 7 skipped, 299 frontend, Rust 28/28, desktop runtime/security 4/4, installer/checksum artifact**). CHAT-M is accepted for its defined scope; CHAT-N/O and CHAT-P remain open. Phase totals: CHAT **13/16 accepted**, 2 partial, 1 pending; VUAE 73/77 rows accepted, 4 partial; VUWE **27 accepted, 8 partial, 58 not accepted**. v0.8 remains unqualified.

## Current phase counts

- CHAT: **13/16 accepted**, 2 partial, 1 pending. CHAT-A through CHAT-M are accepted for their defined phase scopes.
- VUAE: **73/77 registered requirements accepted**, 4 partial. Package-level VUAE-09 requirement coverage remains incomplete.
- VUWE: **27/93 reconstructed requirements accepted**, 8 partial, 58 not accepted.
- These are different registers; do not add them into an unverified major-package aggregate.

## CHAT-J - accepted

The only deferred CHAT-J-specific acceptance gate in the consolidated matrix (installed protected MP3/MP4 upload and local-only transcription) passed in the isolated package. Additional installed protected PNG OCR and scanned-PDF page-specific OCR passed; the protected archive path and backup regressions are recorded. Tiny Whisper word errors have no approved numeric quality threshold. Installer upgrade/reinstall remains CHAT-O/P; whole-database and derived-data boundaries remain CHAT-M. The synthetic protected media QA profile contains only its generated folder and Chat data; no owner content was used.

## CHAT-M - accepted for defined scope

- Current-source native Vision selected-window preview, local analysis, synthetic-text recognition, and Stop/clear were confirmed by the owner. This was a Tauri development window; installed-package acceptance remains CHAT-O/P. No Gemini Live repeat is needed.
- Implemented: protected-to-protected private attachment re-encryption with integrity checks and transactional cleanup; unexecuted Agent-plan and validated consented Agent-output rekeying; canonical content/draft/metadata migration; folder-key encryption and scope rekeying for retained inference-recovery inputs; safe refusal for Master Chat references and ordinary linked Knowledge files. Exact-source Windows CI for the recovery-input change passed as run `50648695078`.
- The source-level derived-data review and installed native privacy/restart acceptance are recorded in `CHAT-WORKSPACE-QA.md`. Unsupported Master Chat, active-inference, and ordinary linked Knowledge scope changes remain explicitly fail-closed because shared/linked rows are not protected by the folder key. Non-empty protected-folder deletion remains guarded; move content out first. Whole-SQLite/profile encryption is not claimed.

## Independent next work

1. Continue VUWE-R023 and VUWE-R047/R048: R023 remains Partial for transfer/request ownership and acceptance combinations; R047 now has isolated Web creation, appearance, canonical project association, archive/restore and removal evidence. Native UI, rename/duplicate, multi-workspace project scope, and preservation checks remain open.
2. CHAT-N: continue approved registered-tool workflows, remaining cancellation/recovery and native/package acceptance through the shared Action Engine. Current-source Web pending-plan cancellation passed with no task/receipt writes; installed/native coverage remains open. Arbitrary code execution remains out of scope.
3. Continue CHAT-O install/upgrade/reinstall data-preservation, uninstall and backend/token lifecycle checks using an isolated dataset; document the unsigned release decision.
4. Continue remaining VUAE partial rows: VUAE-03-05 packaged native reminder notification (the package scheduler acknowledgement is verified, readable OS toast is not), VUAE-04-07 installed calendar-event delivery/OS notification, VUAE-12-02 physical microphone acceptance, and VUAE-12-03 remaining split/detached/native cross-surface workflow acceptance. Synthetic dictation-to-preview does not count as human-mic acceptance. Manual record mutations now publish generic cross-window invalidation; the Web two-tab task flow is accepted as one sub-scenario.
5. Continue the remaining VUWE reconstructed register and package journeys; distinguish implementation, browser/native evidence, and acceptance.
6. Reconcile approved Setup/everyday/roadmap requirements and finish integrated CHAT-P qualification only after dependencies close.

## Release gate

Vaikunth v0.8 remains unqualified. Keep version baseline at v0.7.0 until mandatory CHAT, VUAE, VUWE, security, native installer, exact-source CI and integrated acceptance gates pass. Never claim blocked or untested requirements as accepted.
