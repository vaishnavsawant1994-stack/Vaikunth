# Master To-do - current execution queue

**Latest application source checkpoint:** `4f25f532e21c679bbbb29499435e77736baaa9b4`. Local regression after this source change: backend **574**, frontend **322**, TypeScript/Vite passed (706.39 KB JS / 205.40 KB gzip; existing chunk-size advisory). Exact-source Windows CI Run **50881344421** passed for parent documentation commit `0f18a2b2c44688a9cf6506a05deab6e988d311c7`; its workflow does not include application commit `4f25f53`, so exact-source Windows/installer CI for the new Memory expiry change remains pending. CHAT: **15/16 accepted** (CHAT-A through CHAT-O), CHAT-P pending. v0.8 remains unqualified.

## Current phase counts

- CHAT: **15/16 accepted**, 1 pending (CHAT-P). CHAT-A through CHAT-O are accepted for their defined phase scopes; CHAT-O is accepted for the v0.7.0 native/installer scope.
- VUAE: **85/86 registered requirements accepted**, 1 partial: VUAE-12-02 local dictation-to-review still lacks a verified human transcript and Action Desk preview. VUAE-07-02 now accepts optional Memory expiry and local-context exclusion. Package scope: VUAE-03 through VUAE-06 and VUAE-10 are accepted; VUAE-01/02/07/08/11/12 remain partial; VUAE-09 is pending and has no item-level rows yet. VUAE-12-03 is accepted as a requirement while broader VUAE-12 integration remains partial.
- VUWE: **37/93 reconstructed requirements accepted**, 7 partial, 49 not accepted. VUWE-R049 and VUWE-R050 are accepted on isolated current-source Web and Native evidence; VUWE-R051 remains accepted. The 93 IDs are reconstructed tracking rows, not a recovered original register.
- These are different registers; do not add them into an unverified major-package aggregate.

## CHAT-J - accepted

The only deferred CHAT-J-specific acceptance gate in the consolidated matrix (installed protected MP3/MP4 upload and local-only transcription) passed in the isolated package. Additional installed protected PNG OCR and scanned-PDF page-specific OCR passed; the protected archive path and backup regressions are recorded. Tiny Whisper word errors have no approved numeric quality threshold. Installer upgrade/reinstall remains CHAT-O/P; whole-database and derived-data boundaries remain CHAT-M. The synthetic protected media QA profile contains only its generated folder and Chat data; no owner content was used.

## CHAT-M - accepted for defined scope

- Current-source native Vision selected-window preview, local analysis, synthetic-text recognition, and Stop/clear were confirmed by the owner. This was a Tauri development window; installed-package acceptance remains CHAT-O/P. No Gemini Live repeat is needed.
- Implemented: protected-to-protected private attachment re-encryption with integrity checks and transactional cleanup; unexecuted Agent-plan and validated consented Agent-output rekeying; canonical content/draft/metadata migration; folder-key encryption and scope rekeying for retained inference-recovery inputs; safe refusal for Master Chat references and ordinary linked Knowledge files. Exact-source Windows CI for the recovery-input change passed as run `50648695078`.
- The source-level derived-data review and installed native privacy/restart acceptance are recorded in `CHAT-WORKSPACE-QA.md`. Unsupported Master Chat, active-inference, and ordinary linked Knowledge scope changes remain explicitly fail-closed because shared/linked rows are not protected by the folder key. Non-empty protected-folder deletion remains guarded; move content out first. Whole-SQLite/profile encryption is not claimed.

## Independent next work

1. Continue VUWE-R023 and the remaining VUWE register. R047/R048/R049/R050 are accepted. R050 current-source native restart restored only the active Development detached Chat, then switching to Research restored its independent detached Chat; Web and Native each created/switched the five local workspace examples. R023 remains Partial for transfer/request ownership and acceptance combinations; broader WM-11 package integration remains open.
2. CHAT-O is accepted for the v0.7.0 installed native/installer scope after current-source local Chat and Vision tests, packaged runtime/token lifecycle, prior installed Voice/Agent/protected-data evidence, same-version update/reinstall preservation, and exact-HEAD CI. The explicit signing status is unsigned development software; no certificate is configured. CHAT-P owns the future v0.8 versioned upgrade/schema rollback and integrated candidate feature matrix. See dated current-source evidence in `CHAT-DEVELOPMENT-TRACKER.md`. CHAT-N functional acceptance is recorded; arbitrary code execution remains out of scope.
3. Continue remaining VUAE partial work. VUAE-12-02 is the only partial item row: human local dictation must yield a verified transcript and Action Desk preview before execution. VUAE-12-03 is accepted; its package remains partial for other integration workflows. VUAE-04-07 is accepted on installed one-time and recurring Calendar delivery into Windows notification storage. VUAE-03-05 verified a due synthetic reminder from the isolated installed package through Windows notification-center storage; Focus Assist suppressed the transient banner, so banner appearance remains an OS preference. Synthetic dictation-to-preview does not count as human-mic acceptance. Manual record mutations and one reviewed Summary-to-Knowledge action have accepted Web peer-window refresh sub-scenarios; native/installed and other cross-surface scenarios remain open.
4. Continue the remaining VUWE reconstructed register and package journeys; distinguish implementation, browser/native evidence, and acceptance. Current R051 evidence: manual snapshots, opt-in automatic layout updates, opt-out stopping writes, and draft-content exclusion passed in Web and Native development windows with zero page errors. Screenshots: `.local/qa-vuwe-r051-web/` and `.local/qa-vuwe-r051-native/`.
5. Reconcile approved Setup/everyday/roadmap requirements and finish integrated CHAT-P qualification only after dependencies close.

## Release gate

Vaikunth v0.8 remains unqualified. Keep version baseline at v0.7.0 until mandatory CHAT, VUAE, VUWE, security, native installer, exact-source CI and integrated acceptance gates pass. Never claim blocked or untested requirements as accepted.
