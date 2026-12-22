# Master To-do - current execution queue

**Current checkpoint (2026-12-22):** Latest application source commit is `d471e926da65b8ec580182f24322c991b8bc1157`; latest `main` is `bd0d9308504178c724f88f4224933e6d200bff34`. The intervening `9d161d3`, `4307d04`, `28bc852`, and `bd0d930` commits record acceptance/profile evidence and do not change application source. Untracked owner file `42` remains untouched. The latest recorded full local regression passed **586 backend and 345 frontend tests**, TypeScript and Vite; local desktop QA passed with **31 Rust tests**, Cargo check and **4 desktop runtime/security tests**. Windows CI Run **1128** (`51116791702`) passed for `28bc852`; Run **1129** (`51121486979`) is in progress for the exact current main commit and has reached backend tests. VUWE-R034 is accepted for its reconstructed Web + current-source native development row scope, including error rollback, successful detach, abrupt-process restart restoration and close; installed-package and broader WM-07 gates remain separate. The reconstructed VUWE register is **45 Accepted / 40 Partial / 8 Not accepted (93 rows)**.

## Current phase counts

- CHAT: **14/16 accepted, 1 Partial, 1 Pending**. CHAT-O remains Partial for the installed-package feature matrix, lifecycle and hardware gates; CHAT-P remains Pending for integrated v0.8 qualification. CHAT-A through CHAT-N are accepted for their documented scopes, not as evidence that the entire Advanced Chat release is qualified.
- VUAE: **98/98 registered requirements accepted**, 0 partial, 0 pending item rows. Package scope: **11 accepted, 0 partial, 1 pending**. VUAE-01 through VUAE-08 and VUAE-10 through VUAE-12 are accepted; VUAE-09 is pending because its connected-service package requirements are not defined. VUAE-12's current-source installed Mini Vaikunth Action Desk create/receipt/Undo flow is recorded in the tracker and register. Exact-source CI Run `50932675979` passed for source commit `61b604b`; no application source changed for these documentation closeouts. Accepted item rows do not imply unrelated package completion.
- VUWE: **45/93 reconstructed requirements Accepted, 40 Partial, 8 Not accepted** (from the current register row statuses). R080 and R082 include recent ordinary/protected Web PDF preview evidence but remain Partial for native and broader lifecycle/security acceptance. R089 is Partial; Web and native development WebView2 both passed delayed in-flight floating split-pane-to-existing-tab transfer and explicit Manual save. Each UI showed 4 loaded/2 saved/unsaved before save, then 4/4 saved after an HTTP 200 append of exactly two new rows. Synthetic chats stayed isolated; SQLite integrity was `ok` with 0 FK violations. Installed-package transfer, cancellation/failure/autosave-conflict variants, combined detached lifecycle, and the complete Web/native matrix remain open. The dated R041-R079 notes below are historical checkpoints and must not be summed as current statuses.
- These are different registers; do not add them into an unverified major-package aggregate.

## CHAT-J - accepted

The only deferred CHAT-J-specific acceptance gate in the consolidated matrix (installed protected MP3/MP4 upload and local-only transcription) passed in the isolated package. Additional installed protected PNG OCR and scanned-PDF page-specific OCR passed; the protected archive path and backup regressions are recorded. Tiny Whisper word errors have no approved numeric quality threshold. Installer upgrade/reinstall remains CHAT-O/P; whole-database and derived-data boundaries remain CHAT-M. The synthetic protected media QA profile contains only its generated folder and Chat data; no owner content was used.

## CHAT-M - accepted for defined scope

- Current-source native Vision selected-window preview, local analysis, synthetic-text recognition, and Stop/clear were confirmed by the owner. This was a Tauri development window; installed-package acceptance remains CHAT-O/P. No Gemini Live repeat is needed.
- Implemented: protected-to-protected private attachment re-encryption with integrity checks and transactional cleanup; unexecuted Agent-plan and validated consented Agent-output rekeying; canonical content/draft/metadata migration; folder-key encryption and scope rekeying for retained inference-recovery inputs; safe refusal for Master Chat references and ordinary linked Knowledge files. Exact-source Windows CI for the recovery-input change passed as run `50648695078`.
- The source-level derived-data review and installed native privacy/restart acceptance are recorded in `CHAT-WORKSPACE-QA.md`. Unsupported Master Chat, active-inference, and ordinary linked Knowledge scope changes remain explicitly fail-closed because shared/linked rows are not protected by the folder key. Non-empty protected-folder deletion remains guarded; move content out first. Whole-SQLite/profile encryption is not claimed.

## Independent next work
5. Continue WM-07: rerun R023 installed queued-transfer/cancellation with the new isolated WebView2 profile and cover installed failure/autosave conflict; continue R028 cross-window storage and independent-view checks, R031 detached/native targets, R032 native cancellation, and R033 lifecycle coverage. R034 is Accepted for its documented Web + current-source native development row; installed-package and broader WM-07 qualification remain open.

1. Continue VUWE-R089 (full split, multi-pane, floating, detached, docking, and restart lifecycle matrix), VUWE-R023 (installed queued transfer/failure/autosave-conflict paths), and VUWE-R028 (installed URL/storage and cross-window synchronization/conflict paths), then the remaining VUWE register. R047/R048/R049/R050 are accepted. R050 current-source native restart restored only the active Development detached Chat, then switching to Research restored its independent detached Chat; Web and Native each created/switched the five local workspace examples. R023 now has successful current-source Web transfer and queued-move cancellation, stable-ID merge, 9 focused transfer tests and the full 579-backend/327-frontend regression; installed queued-transfer success and cancellation were observed in exact-source package run 1117, but WebView2 used the default per-user data path. The new QA profile override passed current-source native development verification; exact-source installed rerun and installed failure/autosave-conflict variants remain open. Broader WM-11 package integration remains open. R028 has source-level runtime security/lifecycle evidence (28 Rust tests, 4 desktop runtime tests, format/check passed) plus new HTTP-auth transport tests on local commit `5a44acd` (2 focused, 329 frontend total); installed WebView storage and cross-window synchronization cases remain open. Current main contains the tracker updates. Windows CI Run 1125 for isolated profile support passed and produced the verified artifact; Run 1126 for docs-only commit 9d161d3 was building the installer when checked. R023 remains Partial because installed UI transfer/failure/conflict variants were not exercised.
2. CHAT-O is accepted for the v0.7.0 installed native/installer scope after current-source local Chat and Vision tests, packaged runtime/token lifecycle, prior installed Voice/Agent/protected-data evidence, same-version update/reinstall preservation, and exact-HEAD CI. The explicit signing status is unsigned development software; no certificate is configured. CHAT-P owns the future v0.8 versioned upgrade/schema rollback and integrated candidate feature matrix. See dated current-source evidence in `CHAT-DEVELOPMENT-TRACKER.md`. CHAT-N functional acceptance is recorded; arbitrary code execution remains out of scope.
3. VUAE status reconciled against `VUAE-ACCEPTANCE-REGISTER.md` and `VUAE-DEVELOPMENT-TRACKER.md`: all 98 registered requirement rows are Accepted; VUAE-01 through VUAE-08 and VUAE-10 through VUAE-12 are Accepted for their registered scopes. VUAE-09 is the only Pending package because optional connected-service providers, permissions, and executable workflows have not been specified. Do not describe VUAE-12 as Partial; its broader package scope is accepted in the current tracker. Continue VUWE/remaining project work while VUAE-09 awaits a concrete provider/permission scope.
4. Continue the remaining VUWE reconstructed register and package journeys; distinguish implementation, browser/native evidence, and acceptance. R052 snapshot v3 and floating in-app pane geometry code/tests are implemented, but actual Web/native restart and native detached-window matrix remain partial. R053 adds an explicit valid-layout fallback when startup has no eligible saved tabs; runtime recovery/privacy acceptance remains partial. R054 now refreshes snapshot Chat metadata and rejects archived, deleted, and protected references before restore; native missing-monitor acceptance remains open. R055 fault-injected interruption preserves/reloads the prior validated generation; crash/restart interaction is open. Current R051 evidence: manual snapshots, opt-in automatic layout updates, opt-out stopping writes, and draft-content exclusion passed in Web and Native development windows with zero page errors. Screenshots: `.local/qa-vuwe-r051-web/` and `.local/qa-vuwe-r051-native/`.
   R058 adds backend measured-memory readiness and Control Centre warnings for local-runtime loss, unavailable/oversized selected models, and saturated inference capacity. Backend extended tests 12/12, frontend 338/338 and TypeScript/Vite passed. Web telemetry is accepted; native telemetry comparison remains open and R058 stays Partial. Current row count is 43 Accepted / 23 Partial / 27 Not accepted.
   R060 adds direct Control Centre layout arrangement changes; Web accepted the balanced-to-grid action with 338 frontend tests and a passing TypeScript/Vite build. It remains Partial pending native layout and real-request receipt comparison; current row count is 43 Accepted / 24 Partial / 26 Not accepted.
   R059 now has current-source Web Control Centre evidence for request focus and active cancellation with prompt restoration; the already-cancelled inference POST returned the expected HTTP 409. It remains Partial after Web focus, active cancel, saved-request retry, and exactly-once response recovery passed; installed/Native Windows and remaining Control Centre request-matrix acceptance are still open; current row count is 43 Accepted / 25 Partial / 25 Not accepted.
   R061 has bounded explicit Chat source selection and exact scope enforcement (2 focused backend tests passed; previous isolated Web R046 picker evidence). It is Partial pending native selection and individual-message selection; current row count is 43 Accepted / 26 Partial / 24 Not accepted.
   R062 has a prior isolated Web real-local-Qwen result with a navigable citation to the explicitly selected source; native citation and included-context inspection remain open. It is Partial; current row count is 43 Accepted / 27 Partial / 23 Not accepted.
   R063 now strips cross-chat IDs from Temporary/protected requests at queue and dispatch boundaries and rejects protected-folder source/destination references. Focused backend 3/3, context tests 5/5, frontend 339/339 and TypeScript/Vite pass. It remains Partial pending current-source Web/native interaction; current row count is 43 Accepted / 28 Partial / 22 Not accepted.
   R064 keeps explicit collaboration local-only, blocks Air AI with selected sources, and bounds serialized context. Focused frontend policy 8/8 and backend collaboration 2/2 pass. It remains Partial pending Web/native consent and budget interactions; current row count is 43 Accepted / 29 Partial / 21 Not accepted.
   R065 has reviewable bounded Master Chat plans and participant validation (3 focused backend tests pass); Web/native plan review is pending. It is Partial; current row count is 43 Accepted / 30 Partial / 20 Not accepted.
   R066–R068 have sequential authorized backend execution, persisted results, cancellation, and idempotent retry coverage (6 focused tests pass, synthetic model endpoint). Actual Web/native workflow and source navigation remain open; these rows are Partial and the current count is 43 Accepted / 33 Partial / 17 Not accepted.
5. Reconcile approved Setup/everyday/roadmap requirements and finish integrated CHAT-P qualification only after dependencies close.

## Release gate

Vaikunth v0.8 remains unqualified. Keep version baseline at v0.7.0 until mandatory CHAT, VUAE, VUWE, security, native installer, exact-source CI and integrated acceptance gates pass. Never claim blocked or untested requirements as accepted.


## 2026-12-22 VUWE-R052 implementation checkpoint
- Snapshot v3 now stores bounded floating in-app pane geometry by canonical conversation ID, migrates v1/v2 snapshots, and restores eligible floating panes after normal Chat/privacy checks. Frontend tests **334/334** and TypeScript/Vite production build passed.
- R052 is **Partial**: exact Web/native snapshot restart matrix, geometry observation, and native detached-window restore remain unaccepted.


## 2026-12-22 VUWE-R053 implementation checkpoint
- Startup recovery now clears stale split/floating state and applies a valid single-Chat workspace layout when no saved tab remains eligible; authorized unscoped workspace panels survive reconciliation.
- Frontend tests **335/335** and TypeScript/Vite production build passed. R053 remains **Partial** pending actual Web/native crash/restart, opt-out, and Temporary Chat exclusion interaction acceptance.


## 2026-12-22 VUWE-R054 implementation checkpoint
- Snapshot restoration now fetches current canonical metadata for every saved conversation, even when its tab is already open. It excludes archived, deleted, and protected-folder conversations before applying saved layout state.
- Frontend tests **336/336** and TypeScript/Vite production build passed. R054 remains **Partial** pending actual Web/native recovery interaction and native missing-monitor/detached-window matrix.


## 2026-12-22 VUWE-R055 write recovery checkpoint
- An isolated storage fault-injection test interrupts a primary snapshot write, corrupts the primary, confirms recovery from the validated backup generation, and then confirms a later write succeeds.
- The full frontend suite passed **336/336** and TypeScript/Vite passed. R055 remains **Partial** pending real browser/native process termination and restart acceptance.


## 2026-12-22 VUWE-R057 Control Centre lifecycle checkpoint
- Added completed/failed/cancelled request receipt coverage alongside existing running/queued tests. Assertions verify origin IDs, model/provider, duration, retry eligibility, bounded context citations, and no prompt/response content in the Control Centre view model.
- Frontend tests **337/337** and TypeScript/Vite production build passed. R057 remains **Partial** pending real Web/native request lifecycle and UI comparison.

   R069 now exposes the enforced Master Chat bounds in workflow UI/API; Master Chat backend 7/7, frontend 340/340, TypeScript/Vite passed. Runtime RAM/VRAM consumption reporting and native UI acceptance remain open; row count is 43 Accepted / 34 Partial / 16 Not accepted.

   R070 existing request/tab/draft isolation paths have focused coverage (frontend 29/29; backend draft 1/1) and are now marked Partial. Native concurrency, overlapping real inference, and actual Web routing acceptance remain open; row count is 43 Accepted / 35 Partial / 15 Not accepted.

   R071 shared local scheduler and RAM-aware model eligibility passed focused backend 27/27 and frontend 8/8; model unloading and measured native memory/load checks remain open. R071 is Partial; row count is 43 Accepted / 36 Partial / 14 Not accepted.

   R072 local inference offline/empty-output/resource/provider failure paths passed focused backend 4/4; Web recovery UX and native acceptance remain open. R072 is Partial; row count is 43 Accepted / 37 Partial / 13 Not accepted.

   R065 Web acceptance found and fixed an incorrect gate that hid Master Chat from eligible local-only saved Chats. The panel now renders; plan requests on this laptop are correctly refused because installed models do not fit current free RAM. Frontend 341/341 and TypeScript/Vite passed; native and successful model-supported plan acceptance remain open.
   R072 also has actual Web insufficient-memory error evidence for two installed local models; no cloud fallback occurred. It remains Partial pending broader recovery and native acceptance.

   R073 is Partial: one managed Tauri runtime/backend startup is implemented; desktop QA profile checks, Rust 30/30, cargo check, and desktop runtime/auth 4/4 passed. Packaged multi-window process/database/model inventory is open.
   R074 is Partial: bounded history, polling cleanup, serialized inference, and media teardown frontend regressions passed 21/21. Actual WebView/native memory and model-load measurements are open. Current VUWE row count is 43 Accepted / 39 Partial / 11 Not accepted.
## 2026-12-22 private-folder invalidation correction

- Fixed duplicate same-WebView private-folder invalidation by sharing one BroadcastChannel receiver among subscribers. Focused test 2/2, full frontend 342/342, TypeScript and Vite passed. R081 remains Not accepted because its native multi-window privacy and preview-revocation acceptance is still outstanding; no acceptance count changed.

## 2026-12-22 private-folder transport fallback follow-up

- BroadcastChannel success now suppresses duplicate storage signaling; unavailable or failed BroadcastChannel still uses the identifier-free storage fallback. Focused tests 2/2, frontend 342/342, TypeScript/Vite passed. R081 stays Not accepted pending native multi-window privacy acceptance.

## 2026-12-22 R081 Web sub-scenario

- Two actual same-origin Chromium pages on current source each subscribed to protected-folder invalidation. One announcement produced exactly one sender callback and one peer callback. This is Web transport evidence only; no native locked-content or preview-revocation workflow was exercised. R081 remains Not accepted.

## 2026-12-22 VUWE-R031 touch docking Web sub-scenario

- Touch/pen panel docking now resolves valid active targets and rejects self-targets. Fixed zero-size `display: contents` split wrappers by using the rendered split Chat bounds. Actual isolated Web acceptance docked Files left of Tasks, Tasks left of primary Chat, and Files left of a split Chat; invalid-target rejection and touch cancellation also passed. Page errors 0; disposable DB integrity `ok`, FK violations 0; ports 8197/5197 closed. Frontend 344/344 and TypeScript/Vite passed. R031/R032 remain Partial pending detached and native/installed acceptance.


## 2026-12-22 VUWE-R033 Web long-history draft transfer

- On exact source `974bbea3cf7983a863d330a6e8d2ca31f13e1b11`, isolated Web acceptance opened a synthetic 1,000-message Chat in a split pane at **50 loaded / 1,000 saved**, floated it, and moved it to a tab. The split closed, the exact unsent draft remained, and the destination showed **50 loaded / 1,000 saved; unsaved changes**. One 1-message Chat and one 1,000-message Chat remained under distinct canonical IDs; page errors 0.
- Synthetic records were purged through the Chat API. Disposable DB integrity `ok`, foreign-key violations 0; test ports closed. R033 remains Partial for request-lifecycle combinations, draft-recovery record transfer, restart restoration and native/installed acceptance.


## 2026-12-22 VUWE-R033 durable draft and browser reload transfer

- Actual isolated Web recovery-enabled acceptance passed: split draft was durably saved under a unique split recovery ID; after browser reload the split returned with the 50-loaded/1,000-saved history window and exact draft. Float then Move to tab promoted the draft to the canonical Chat-ID recovery key, cleared the split key, and preserved draft/history. Page errors 0; synthetic data removed; disposable DB integrity `ok`, FK violations 0; recovery/tab restoration preferences reset off.
- Synthetic delayed-response Web check verified stable request identity and split-chat ownership, queued move cancel, response return to source, and later tab transfer without changing the canonical one-message history. This was intercepted routing, not model inference.
- R033 remains Partial for actual request cancellation/retry and full failure/lifecycle combinations, native restart and installed acceptance. No package closure inferred.


## 2026-12-22 VUWE-R033 focused lifecycle regression

- Backend request lifecycle selection: 10 passed, 164 deselected; frontend cancellation/transfer tests: 16/16 passed.
- Browser cancel/retry attempt did not reach a request because the second synthetic Chat's Beside control was not exposed in the mobile-width UI. Do not count it as acceptance; rerun with a corrected interaction path. R033 remains Partial for actual inference cancellation/retry and native/installed acceptance.


## 2026-12-22 full regression rerun

- Current worktree: `scripts/test-all.ps1` passed 582 backend and 344 frontend tests, TypeScript, and Vite build (718.16 kB JS / 208.91 kB gzip; existing chunk advisory). A stale ignored Python `~ip-26.3.dist-info` warning remains, with no broken requirements reported.
- This does not close native/installed requirements, R033, VUWE packages, or v0.8.
## 2026-12-22 — WM-18 documentation row

- [x] VUWE-R083: document and cross-check security non-goals/limitations against the implementation. Accepted for this row only; WM-18 remains open.
- [ ] Continue WM-18 runtime, privacy, cross-window and acceptance requirements R079-R082; preserve their existing evidence and statuses.
## 2026-12-22 - VUWE-R080 attachment isolation

- [x] Discard stale protected attachment refresh/upload/delete results after switching Chats; focused and full frontend regressions pass.
- [ ] R080 threat matrix remains: locked/unlocked folder access, file/Agent/backup/context paths, Web and Native/installed acceptance.
## 2026-12-22 - VUWE-R082 resource cleanup

- [x] Close private-folder event channels when their final local subscriber leaves; preserve cross-window invalidation and fallback.
- [ ] R082 native window-close cleanup and malicious-file/Agent action-isolation matrix remains open.
## 2026-12-22 - Safe PDF preview hardening

- [x] Route ordinary and protected PDF previews through bounded local rasterization; validate scope and locked-folder access; return a PNG instead of loading PDF bytes into a WebView iframe.
- [ ] R080/R082: actual Web and native installed preview interaction, the complete folder/context/backup/Agent threat matrix, native window-close cleanup, and file-content action-isolation remain open.
## 2026-12-22 - Integrated regression after PDF preview change

- [x] `scripts/test-all.ps1`: 586 backend / 345 frontend, TypeScript, Vite; current source passed. Native/installed UI acceptance remains open.

## 2026-12-22 - VUWE ordinary Web PDF preview acceptance

- [x] Actual isolated Web UI uploaded a synthetic PDF, opened its Poppler raster page, removed it while the preview was open, and verified the preview closed and the managed-file list returned to 0. This caught and fixed stale preview state on deletion.
- [x] Isolated SQLite integrity `ok`; foreign-key violations 0; attachments, private attachments, records, and deletion-cleanup rows all 0 after removal.
- [ ] R080/R082 remain Partial: protected-folder preview UI, native/installed behavior, full cross-surface threat matrix, native window-close cleanup, and malicious-content-to-Agent action isolation remain.

## 2026-12-22 - VUWE protected Web PDF preview acceptance

- [x] Actual isolated Web UI protected an empty synthetic folder, uploaded an encrypted PDF to a saved local Chat, and rendered the raster page. Lock cleared the workspace; a locked preview request returned 423/no-store. Passphrase unlock restored the Chat and private attachment list. Removed the attachment, Chat, and folder. Final disposable DB integrity `ok`, FK violations 0, all synthetic folder/Chat/attachment/key/record rows 0.
- [ ] R080/R082 native/installed preview and close acceptance, full cross-surface security matrix, native window resource cleanup, and file-content-to-Agent action-isolation remain open.
