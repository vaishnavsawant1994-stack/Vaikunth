# Requirements traceability

| Scope | Authoritative detailed source | Current checked count | Master mapping |
|---|---|---:|---|
| CHAT-A through CHAT-P | `CHAT-DEVELOPMENT-TRACKER.md`, `CHAT-WORKSPACE-QA.md` | 16 phases: 15 accepted for their defined phase scopes, 1 pending (CHAT-P). This phase-status count is not a claim that every optional or package-wide release gate is closed | `MASTER-COMPLETION-CHECKLIST.md` CHAT table |
| VUAE | `VUAE-ACCEPTANCE-REGISTER.md`, `VUAE-DEVELOPMENT-TRACKER.md` | 98 registered item rows: 98 accepted; package matrix: 11 accepted, 1 pending. VUAE-09 has no item rows or approved executable connector scope | Master VUAE table; VUAE-09 remains Pending at package level despite all currently registered rows being accepted |
| VUWE | `VUWE-ACCEPTANCE-REGISTER-RECONSTRUCTED.md`, `VUWE-DEVELOPMENT-TRACKER.md` | 93 reconstructed rows: 34 accepted, 7 partial, 52 not accepted | Master VUWE table |
| Voice | `VOICE-COMPLETION-QA.md`, `VOICE-QA.md` | Current deltas are in dated CHAT-L / VUAE tracker entries | CHAT-L, VUAE-12 |
| Vision | `VISION-QA.md`, dated CHAT-L tracker entries | Web and current-source native selected-window frame, local analysis and Stop/clear accepted for CHAT-L; installed-package feature matrix is tracked under CHAT-O/P | CHAT-L |
| Protected installed media | `CHAT-WORKSPACE-QA.md`, `CHAT-DEVELOPMENT-TRACKER.md` 2026-12-20 addendum | Installed local QA package: encrypted MP3/MP4 upload; local Whisper requests; MP3 exact-byte hash round-trip; transient/no-cloud checks; lock denial; cleanup/integrity; plus protected PNG and scanned-PDF page OCR. CHAT-J is accepted; Tiny transcript quality is poor and no numeric threshold is approved. | CHAT-J |
| Native desktop | `DESKTOP-QA.md`, `DESKTOP-ARCHITECTURE.md` | Tauri source/build evidence exists; installed lifecycle/release gates remain | CHAT-O, CHAT-P, VUWE-R093 |
| Setup platform and navigation | `PLATFORM-QA.md`, `SIDEBAR-QA.md`, `AGENTS.md` | 25 Settings modules must be preserved; inert connection/agent references are not executable | Project scope audit; do not claim beyond recorded evidence |
| Project roadmap | `FEATURE-ROADMAP.md` | Contains both approved work and future proposals; reconcile scope before implementation | `RELEASE-READINESS.md` and `BLOCKERS-AND-RISKS.md` |

New requirements must cite their existing source, exact acceptance evidence and parent task. Do not duplicate or silently change approved requirements. VUAE-09 requirements must be added after confirming the approved minimal connected-service scope and permission model.
