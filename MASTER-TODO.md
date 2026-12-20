# Master To-do - current execution queue

**Latest application source checkpoint:** `999a5abd5b4feb9d5d249c3f923ea40d976fd06c` on `main`; exact-source Windows CI run [`50665324421`](https://github.com/vaishnavsawant1994-stack/Vaikunth/actions/runs/50665324421) passed: **559 backend passed / 7 skipped** for hosted-runner media dependencies, **299 frontend passed**, TypeScript/Vite, Rust **28/28**, desktop runtime/security **4/4**, NSIS build, checksum and artifact upload. Unsigned installer: **109.17 MiB**; uploaded artifact ZIP SHA-256 `61d816540e211c129cbafdfa396af49bdb49fd5eee565d63b7c1eb015461fc22`. Current `main` HEAD is docs-only commit `b2004b4c75b141e19e14fa9c7c0dcf171c146048`. Notification Centre now refreshes delivered history every 15 seconds while visible; actual isolated Web network evidence and the 299-test/build results are recorded in `VUAE-DEVELOPMENT-TRACKER.md` and `VUAE-ACCEPTANCE-REGISTER.md`. CHAT-M remains accepted for its defined scope; OS toast visibility is still unconfirmed. CHAT-N/O and CHAT-P remain open. Phase totals: CHAT **13/16 accepted**, 2 partial, 1 pending; VUAE 73/77 rows accepted, 4 partial; VUWE 27/93 accepted, 6 partial, 60 not accepted. v0.8 remains unqualified.

## Current phase counts

- CHAT: **13/16 accepted**, 2 partial, 1 pending. CHAT-A through CHAT-M are accepted for their defined phase scopes.
- VUAE: **73/77 registered requirements accepted**, 4 partial. Package-level VUAE-09 requirement coverage remains incomplete.
- VUWE: **27/93 reconstructed requirements accepted**, 6 partial, 60 not accepted.
- These are different registers; do not add them into an unverified major-package aggregate.

## CHAT-J - accepted

The only deferred CHAT-J-specific acceptance gate in the consolidated matrix (installed protected MP3/MP4 upload and local-only transcription) passed in the isolated package. Additional installed protected PNG OCR and scanned-PDF page-specific OCR passed; the protected archive path and backup regressions are recorded. Tiny Whisper word errors have no approved numeric quality threshold. Installer upgrade/reinstall remains CHAT-O/P; whole-database and derived-data boundaries remain CHAT-M. The synthetic protected media QA profile contains only its generated folder and Chat data; no owner content was used.

## CHAT-M - accepted for defined scope

- Current-source native Vision selected-window preview, local analysis, synthetic-text recognition, and Stop/clear were confirmed by the owner. This was a Tauri development window; installed-package acceptance remains CHAT-O/P. No Gemini Live repeat is needed.
- Implemented: protected-to-protected private attachment re-encryption with integrity checks and transactional cleanup; unexecuted Agent-plan and validated consented Agent-output rekeying; canonical content/draft/metadata migration; folder-key encryption and scope rekeying for retained inference-recovery inputs; safe refusal for Master Chat references and ordinary linked Knowledge files. Exact-source Windows CI for the recovery-input change passed as run `50648695078`.
- The source-level derived-data review and installed native privacy/restart acceptance are recorded in `CHAT-WORKSPACE-QA.md`. Unsupported Master Chat, active-inference, and ordinary linked Knowledge scope changes remain explicitly fail-closed because shared/linked rows are not protected by the folder key. Non-empty protected-folder deletion remains guarded; move content out first. Whole-SQLite/profile encryption is not claimed.

## Independent next work

1. Continue VUWE-R023: Web and current-source Tauri grouped-tab transfers, Web split docking, Web split-to-tab transfer, and current-source Tauri detached-window transfer passed with draft/history retention. Installed-package detached-to-main draft return, existing-tab latest-history refresh (4/4 to 6/6), and conflicting-draft preservation passed. New current-source guards block transfer while inference, save or paging is active and block detach with unsaved messages; focused regressions passed. This does not transfer an in-flight request, so completion/cancellation ownership and remaining package gates keep R023 Partial. Evidence is in `VUWE-DEVELOPMENT-TRACKER.md` and `VUWE-ACCEPTANCE-REGISTER-RECONSTRUCTED.md`.
2. CHAT-N: continue approved registered-tool workflows, remaining cancellation/recovery and native/package acceptance through the shared Action Engine. Current-source Web pending-plan cancellation passed with no task/receipt writes; installed/native coverage remains open. Arbitrary code execution remains out of scope.
3. Continue CHAT-O install/upgrade/reinstall data-preservation, uninstall and backend/token lifecycle checks using an isolated dataset; document the unsigned release decision.
4. Continue remaining VUAE partial rows: VUAE-03-05 packaged native reminder notification (the package scheduler acknowledgement is verified, readable OS toast is not), VUAE-04-07 installed calendar-event delivery/OS notification, VUAE-12-02 physical microphone acceptance, and VUAE-12-03 remaining split/detached/native cross-surface workflow acceptance. Synthetic dictation-to-preview does not count as human-mic acceptance. Manual record mutations now publish generic cross-window invalidation; the Web two-tab task flow is accepted as one sub-scenario.
5. Continue the remaining VUWE reconstructed register and package journeys; distinguish implementation, browser/native evidence, and acceptance.
6. Reconcile approved Setup/everyday/roadmap requirements and finish integrated CHAT-P qualification only after dependencies close.

## Release gate

Vaikunth v0.8 remains unqualified. Keep version baseline at v0.7.0 until mandatory CHAT, VUAE, VUWE, security, native installer, exact-source CI and integrated acceptance gates pass. Never claim blocked or untested requirements as accepted.
