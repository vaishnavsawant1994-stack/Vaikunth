# Release readiness

**Target:** v0.8 Advanced Chat / approved Vaikunth project completion. **Status: NOT READY.** Keep application version baseline at v0.7.0 until required release gates pass.

Latest application source commit: `51b4e6f0578e9f7ed5661f8b5aff81fcae83d7dc`; tracker head: `726d49c1117b1d2ff29c7b41abcc9e3332d4723f`. Exact-HEAD Windows CI run [50763203770](https://github.com/vaishnavsawant1994-stack/Vaikunth/actions/runs/50763203770) passed, including unsigned installer build, checksum generation, and artifact upload. This is not the integrated v0.8 release-candidate gate.

## Gate checklist

- [x] Exact-source Windows CI run `50737746370` passed for source/main commit `87ec68d136e478a108ff4db3166588f0d2fe9be5`; this is not the integrated v0.8 release-candidate gate.
- [x] CHAT-J consolidated attachment phase accepted. Protected installed MP3/MP4 local transcription, protected PNG and scanned-PDF page OCR, attachment archive/backup evidence and focused restore regressions are recorded. Tiny transcript errors are documented without an approved numeric accuracy threshold.
- [x] CHAT-L accepted for its defined phase scope: Web media workflows and owner-confirmed current-source native selected-window Vision/local analysis/Stop-clear, plus local and Gemini Live Voice. Installed-package matrix remains CHAT-O/P.
- [x] CHAT-M accepted for its documented private-folder/privacy scope, including isolated installed restart/lock/unlock. Unsupported cross-scope operations remain fail-closed; whole-SQLite/profile encryption is not claimed. Integrated installer qualification remains CHAT-O/P.
- [x] CHAT-N functional phase accepted for its defined supervised-Agent scope. Packaged Agent Undo and pending-run redisplay passed at the exact-source package checkpoint recorded in `CHAT-DEVELOPMENT-TRACKER.md`.
- [x] CHAT-O accepted for the v0.7.0 native/installer scope: current-source installed Chat and selected-window Vision/local analysis, token rejection, per-launch port rotation, clean backend shutdown, same-version update/reinstall preservation, and prior packaged Voice/Agent/protected-data evidence are recorded. The current artifact is explicitly unsigned development software. Future v0.8 versioned migration/rollback and final exact-candidate integration remain CHAT-P.
- [ ] CHAT-P integrated Chat release journey passes.
- [ ] VUAE 12 approved packages and all registered plus missing approved item requirements accepted; VUAE-09 requirement coverage defined.
- [ ] VUWE 20 packages and all 93 reconstructed rows accepted, or original register reconciled if recovered. Current reconstructed count: 32 accepted, 9 partial, 52 not accepted.
- [ ] Approved Setup/everyday module requirements traced and accepted; inert future integration references remain clearly distinguished.
- [ ] Full backend/frontend/type/build, Rust, runtime/security, UI, recovery and performance suite passes on exact candidate.
- [ ] Security, backup/restore, migration/rollback, privacy and performance evidence reviewed.
- [ ] Release notes, user/install/recovery instructions, version and signing status are accurate.
- [ ] No mandatory open to-do, unresolved blocker, owner-data risk, or unsupported completion claim remains.

## Current known state

- CI can build an unsigned development installer; no code-signing certificate is configured. The current decision is to keep the v0.7.0 artifact explicitly unsigned and treat signing as a release gate, not claim it is signed.
- Application source `51b4e6f0578e9f7ed5661f8b5aff81fcae83d7dc` at tracker head `726d49c1117b1d2ff29c7b41abcc9e3332d4723f` has exact-HEAD Windows CI run [`50763203770`](https://github.com/vaishnavsawant1994-stack/Vaikunth/actions/runs/50763203770) passed, including installer build and artifact upload. These checks do not qualify the integrated release.
- CHAT-O is accepted for the v0.7.0 native/installer scope. CHAT-P remains open for one integrated v0.8 candidate, its versioned upgrade/schema rollback, full release matrix, and final release decision.
- VUWE-R025 is accepted for the current-source native development-window lifecycle and controls. Installed-package checks and remaining VUWE requirements remain open. The current master checklist intentionally does not declare a completion percentage because the package-level aggregate cannot yet be reconciled from source registers.
