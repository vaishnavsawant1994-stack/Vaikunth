# Master To-do - current execution queue

**Latest application source checkpoint:** `418c977de43b1a4e8a82ae5443e60c3f8d3dad8d` on `main`. Local and exact-source frontend suites: **301/301 passed**; TypeScript/Vite passed. Exact-source Windows CI Run [`50702707880`](https://github.com/vaishnavsawant1994-stack/Vaikunth/actions/runs/50702707880) passed **564 backend tests (7 skipped)**, **301 frontend tests**, **28 Rust tests**, **4 runtime/security tests**, NSIS build, checksum generation, and artifact upload. Unsigned artifact: **118,939,930 bytes**; ZIP SHA-256: `080821f88d70cb655b8baad550daca5d685e7deadfa8535c091bc8bef57106fd`. CHAT: **14/16 accepted**, 1 partial (CHAT-O), 1 pending (CHAT-P); CHAT-N is accepted for its defined functional scope. VUAE: **73/77 accepted**, 4 partial. VUWE: **27/93 accepted**, 8 partial, 58 not accepted. v0.8 remains unqualified.

## Current phase counts

- CHAT: **14/16 accepted**, 1 partial (CHAT-O), 1 pending (CHAT-P). CHAT-A through CHAT-N are accepted for their defined phase scopes.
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
2. CHAT-O: a same-version cross-build update and uninstall/reinstall preservation path passed for an isolated v0.7.0 CI installer pair; this is recorded in `CHAT-DEVELOPMENT-TRACKER.md`. Remaining: latest-source/release-candidate upgrade and rollback coverage, installed feature matrix, packaged Agent Undo and pending-run panel redisplay, backend/token lifecycle, hardware-dependent acceptance, and signing decision. CHAT-N functional acceptance is recorded; arbitrary code execution remains out of scope.
3. Continue remaining VUAE partial rows: VUAE-03-05 packaged native reminder notification (the package scheduler acknowledgement is verified, readable OS toast is not), VUAE-04-07 installed calendar-event delivery/OS notification, VUAE-12-02 physical microphone acceptance, and VUAE-12-03 remaining split/detached/native cross-surface workflow acceptance. Synthetic dictation-to-preview does not count as human-mic acceptance. Manual record mutations and one reviewed Summary-to-Knowledge action now have accepted Web peer-window refresh sub-scenarios; native/installed and other cross-surface scenarios remain open.
4. Continue the remaining VUWE reconstructed register and package journeys; distinguish implementation, browser/native evidence, and acceptance.
5. Reconcile approved Setup/everyday/roadmap requirements and finish integrated CHAT-P qualification only after dependencies close.

## Release gate

Vaikunth v0.8 remains unqualified. Keep version baseline at v0.7.0 until mandatory CHAT, VUAE, VUWE, security, native installer, exact-source CI and integrated acceptance gates pass. Never claim blocked or untested requirements as accepted.
