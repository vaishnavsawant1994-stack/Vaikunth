# Release readiness

**Target:** v0.8 Advanced Chat / approved Vaikunth project completion. **Status: NOT READY.** Keep application version baseline at v0.7.0 until required release gates pass.

Latest application source commit: `999a5abd5b4feb9d5d249c3f923ea40d976fd06c`; exact-source Windows CI run [50665324421](https://github.com/vaishnavsawant1994-stack/Vaikunth/actions/runs/50665324421) passed. That workflow reports **559 backend passed / 7 skipped** (Tesseract, Poppler, FFmpeg, eSpeak and text-shaping dependencies unavailable on the hosted runner), **299 frontend passed**, Rust **28/28**, desktop runtime/security **4/4**, TypeScript/Vite, NSIS build, checksums, and artifact upload. The unsigned installer is **109.17 MiB**; artifact ZIP SHA-256 is `61d816540e211c129cbafdfa396af49bdb49fd5eee565d63b7c1eb015461fc22`. Documentation-only commit `b2004b4c75b141e19e14fa9c7c0dcf171c146048` is the current `main` HEAD. This successful build does not qualify v0.8; the application remains at the v0.7.0 baseline.

## Gate checklist

- [x] Exact-source Windows CI passed for application source `999a5ab`; installer/checksum artifact uploaded in run `50665324421`. The separate integrated v0.8 release-candidate gate remains open.
- [x] CHAT-J consolidated attachment phase accepted. Protected installed MP3/MP4 local transcription, protected PNG and scanned-PDF page OCR, attachment archive/backup evidence and focused restore regressions are recorded. Tiny transcript errors are documented without an approved numeric accuracy threshold.
- [x] CHAT-L accepted for its defined phase scope: Web media workflows and owner-confirmed current-source native selected-window Vision/local analysis/Stop-clear, plus local and Gemini Live Voice. Installed-package matrix remains CHAT-O/P.
- [x] CHAT-M accepted for its documented private-folder/privacy scope, including isolated installed restart/lock/unlock. Unsupported cross-scope operations remain fail-closed; whole-SQLite/profile encryption is not claimed. Integrated installer qualification remains CHAT-O/P.
- [ ] CHAT-N approved Agent actions/recovery/cancellation and native package acceptance complete.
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
- Exact-HEAD Windows CI run `50600314642` is in progress for `a100c4ea393a1e08a3e69b63030361040ddb2b7b`. Earlier run `50597294614` passed for source `6309ef6`; run `50595925756` passed for older source `040bfc4`, not the current commit. This is build evidence, not integrated release qualification.
- CHAT-N, CHAT-O and CHAT-P remain open. CHAT-O still needs the isolated fresh install/upgrade/reinstall/uninstall preservation matrix and feature matrix; CHAT-P still needs the integrated release-candidate journey. The exact-source CI artifact is a development installer, not release qualification.
- The current master checklist intentionally does not declare a completion percentage because the package-level aggregate cannot yet be reconciled from source registers.
