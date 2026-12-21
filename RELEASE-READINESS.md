# Release readiness

**Target:** v0.8 Advanced Chat / approved Vaikunth project completion. **Status: NOT READY.** Keep application version baseline at v0.7.0 until required release gates pass.

Latest application source commit: `7efe3dbf114029bca642d50bba01aab5668c1ca2`; current main HEAD `d8bd70559d0ae974171be7924384d8861dfca16c`. Exact-source Windows CI `50696133827` passed for `b0d04e8`; current docs HEAD run `50697597614` is in progress. v0.8 remains unqualified.

## Gate checklist

- [ ] Exact-source CI run `50697597614` for current main `d8bd70559d0ae974171be7924384d8861dfca16c` is in progress. Previous exact-source run `50696133827` passed for `b0d04e8`; the separate integrated v0.8 release-candidate gate remains open.
- [x] CHAT-J consolidated attachment phase accepted. Protected installed MP3/MP4 local transcription, protected PNG and scanned-PDF page OCR, attachment archive/backup evidence and focused restore regressions are recorded. Tiny transcript errors are documented without an approved numeric accuracy threshold.
- [x] CHAT-L accepted for its defined phase scope: Web media workflows and owner-confirmed current-source native selected-window Vision/local analysis/Stop-clear, plus local and Gemini Live Voice. Installed-package matrix remains CHAT-O/P.
- [x] CHAT-M accepted for its documented private-folder/privacy scope, including isolated installed restart/lock/unlock. Unsupported cross-scope operations remain fail-closed; whole-SQLite/profile encryption is not claimed. Integrated installer qualification remains CHAT-O/P.
- [x] CHAT-N functional phase accepted for its defined supervised-Agent scope. Packaged Undo and post-restart panel redisplay remain part of CHAT-O/P native release acceptance.
- [ ] CHAT-O fresh install, upgrade, reinstall, uninstall/data preservation, backend/token lifecycle and Windows feature matrix accepted.
- [ ] CHAT-P integrated Chat release journey passes.
- [ ] VUAE 12 approved packages and all registered plus missing approved item requirements accepted; VUAE-09 requirement coverage defined.
- [ ] VUWE 20 packages and all 93 reconstructed rows accepted, or original register reconciled if recovered.
- [ ] Approved Setup/everyday module requirements traced and accepted; inert future integration references remain clearly distinguished.
- [ ] Full backend/frontend/type/build, Rust, runtime/security, UI, recovery and performance suite passes on exact candidate.
- [ ] Security, backup/restore, migration/rollback, privacy and performance evidence reviewed.
- [ ] Release notes, user/install/recovery instructions, version and signing status are accurate.
- [ ] No mandatory open to-do, unresolved blocker, owner-data risk, or unsupported completion claim remains.

## Current known state

- CI can build an unsigned development installer; this is not release qualification.
- Current main HEAD `d8bd70559d0ae974171be7924384d8861dfca16c` has exact-source Windows CI run `50697597614` in progress. The prior run `50696133827` passed for `b0d04e8`; these build checks do not qualify the integrated release.
- CHAT-O and CHAT-P remain open. CHAT-N functional phase acceptance is recorded; the package feature matrix and integrated release qualification remain outstanding.
- The current master checklist intentionally does not declare a completion percentage because the package-level aggregate cannot yet be reconciled from source registers.
