# Universal Action Engine development tracker

Updated 2026-12-15. This tracker covers the approved VUAE scope; a package is not accepted solely because its API or interface exists.

| Package | Scope | Status | Current evidence / remaining gate |
|---|---|---|---|
| VUAE-01 | Instruction understanding and executable registry | Partial | Typed allowlist currently supports task, note and reminder creation with preview, explicit approval, canonical record writes, idempotency receipts, replay conflict detection and approved undo. Four backend tests pass. Browser and actual Tauri development-window preview/approve/receipt/undo flows passed with synthetic tasks. Broader validated instruction coverage and installed-package acceptance remain. |
| VUAE-02 | Tasks, lists and notes | Pending | Reuse canonical Workspace/Knowledge records; complete interfaces and shared-domain acceptance. |
| VUAE-03 | Alarms, timers and reminders | Pending | Reminders are created as canonical records; delivery, snooze, restart recovery and scheduling remain. |
| VUAE-04 | Calendar, meetings and planning | Pending | No complete calendar service/interface acceptance yet. |
| VUAE-05 | Project management | Pending | Reuse canonical project records; complete workflow/UI integration. |
| VUAE-06 | Files, document generation and Knowledge | Pending | Existing file/Knowledge services exist; action integration and full acceptance remain. |
| VUAE-07 | Memory and personal preferences | Pending | Existing local records/preferences exist; permissioned action integration remains. |
| VUAE-08 | Bounded computer and application actions | Pending | No arbitrary shell execution; approved bounded integrations remain. |
| VUAE-09 | Optional connected services | Pending | No new connections or third-party side effects accepted in this slice. |
| VUAE-10 | Persistent automation and scheduling | Pending | Background scheduler and restart/missed-event acceptance remain. |
| VUAE-11 | Permissions, history, undo and recovery | Partial | Action receipts, idempotent retry, audit and approved undo exist for the three supported create actions. Backup/restore and broader recovery remain. |
| VUAE-12 | Complete assistant integration | Pending | Chat/Voice/Workspace-wide integration and Web/native acceptance remain. |

## Current slice evidence

- `backend/universal_actions.py` registers only `task.create`, `note.create`, and `reminder.create`. Preview parsing is bounded and deterministic; unsupported instructions return a validation error. No model-generated code or shell command can be executed.
- Every write requires an explicit `approved: true` execution request after preview. It writes one canonical Setup Platform record and stores a durable receipt in the existing SQLite database.
- UUID idempotency keys return the original record on an identical retry and reject changed content. Undo requires a separate explicit approval and deletes only the record created by that receipt.
- A Chat Actions entry point provides preview, approval, execution receipt, recent history and undo. The action text is entered separately; no conversation context is submitted to the action endpoint. Playwright acceptance created a synthetic task, displayed its canonical record and receipt IDs, then approved undo; the workspace QA profile has no remaining test task. Actual Tauri development-window acceptance repeated preview, approval, receipt display and undo on an isolated profile. Screenshots: `output/playwright/vuae-01-action-desk-2026-12-15.png` and `output/playwright/native-vuae-action-2026-12-15.png` (local isolated test artifacts). Browser console had zero errors/warnings (one informational React DevTools message); no native console claim is made.
- Verification on this source: complete local suite **428 backend**, **215 frontend**, TypeScript/Vite passed; Rust **20/20**, runtime/security **3/3**; x64 NSIS development installer built (**118.29 MiB**). Packaged installer execution, upgrade/reinstall, and action backup/restore acceptance have not run. Existing GitHub CI Run 531 passed on commit `e51378f`; this Action Engine slice still requires its own remote CI run after commit/push.
- Reminder records are not yet delivered by a persistent scheduler. Do not claim alarm/reminder delivery, automation, or VUAE qualification from this slice.
