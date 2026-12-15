# Universal Action Engine development tracker

## 2026-12-15 persistent reminder delivery slice

- Added a SQLite-backed delivery identity and lease queue for overdue local reminders. An open browser or desktop window claims an event before sending a generic notification; only one window can hold its lease, successful delivery is acknowledged idempotently, and unavailable permission releases the event for retry. Due records remain canonical Setup Platform records; the scheduler stores no duplicate reminder text.
- The Chat due-reminder banner now offers an explicit notification-permission action. Desktop delivery uses the installed Tauri notification plugin; Web delivery uses the browser Notification API only after permission is granted. Notification text is generic so reminder titles are not exposed on lock screens. Due items are polled while the app is open; past-due records remain available after restart, but an OS background process for a closed app is not implemented.
- Focused tests: **3 reminder scheduler tests** and **4 Action Desk tests** passed. Full local regressions: **431 backend**, **215 frontend**, TypeScript/Vite passed (**621.05 KB JS / 181.18 KB gzip**; existing chunk warning); Rust **20/20**; runtime/security **3/3**. Actual web-app UI acceptance used an isolated synthetic reminder and a notification API test double: one window delivered once, a second window delivered zero duplicates, and deletion cleaned its claim. This is not proof of a real browser OS notification or native Windows toast.
- Package state: VUAE-03 and VUAE-10 have foreground delivery foundations and remain partial. Snooze, recurring schedule editing, persistent background runtime while the app is closed, Windows toast acceptance, and restart/missed-event interaction acceptance remain open. No alarm-delivery or VUAE completion claim is made.

Updated 2026-12-15. This tracker covers the approved VUAE scope; a package is not accepted solely because its API or interface exists.

| Package | Scope | Status | Current evidence / remaining gate |
|---|---|---|---|
| VUAE-01 | Instruction understanding and executable registry | Partial | Typed allowlist currently supports task, note and reminder creation with preview, explicit approval, canonical record writes, idempotency receipts, replay conflict detection and approved undo. Four backend tests pass. Browser and actual Tauri development-window preview/approve/receipt/undo flows passed with synthetic tasks. Broader validated instruction coverage and installed-package acceptance remain. |
| VUAE-02 | Tasks, lists and notes | Pending | Reuse canonical Workspace/Knowledge records; complete interfaces and shared-domain acceptance. |
| VUAE-03 | Alarms, timers and reminders | Partial | Canonical reminders now have persistent event identities, exclusive cross-window leases, ack/release and generic Web/native notification adapters while the app is open. Snooze, timer/alarm types, actual OS notification acceptance and background delivery while closed remain. |
| VUAE-04 | Calendar, meetings and planning | Pending | No complete calendar service/interface acceptance yet. |
| VUAE-05 | Project management | Pending | Reuse canonical project records; complete workflow/UI integration. |
| VUAE-06 | Files, document generation and Knowledge | Pending | Existing file/Knowledge services exist; action integration and full acceptance remain. |
| VUAE-07 | Memory and personal preferences | Pending | Existing local records/preferences exist; permissioned action integration remains. |
| VUAE-08 | Bounded computer and application actions | Pending | No arbitrary shell execution; approved bounded integrations remain. |
| VUAE-09 | Optional connected services | Pending | No new connections or third-party side effects accepted in this slice. |
| VUAE-10 | Persistent automation and scheduling | Partial | SQLite event claims persist and overdue records remain eligible for delivery when Vaikunth opens. A worker while all windows are closed, recurring scheduling UI, snooze, and missed-event restart acceptance remain. |
| VUAE-11 | Permissions, history, undo and recovery | Partial | Action receipts, idempotent retry, audit and approved undo exist for the three supported create actions. Backup/restore and broader recovery remain. |
| VUAE-12 | Complete assistant integration | Pending | Chat/Voice/Workspace-wide integration and Web/native acceptance remain. |

## Current slice evidence

- `backend/universal_actions.py` registers only `task.create`, `note.create`, and `reminder.create`. Preview parsing is bounded and deterministic; unsupported instructions return a validation error. No model-generated code or shell command can be executed.
- Every write requires an explicit `approved: true` execution request after preview. It writes one canonical Setup Platform record and stores a durable receipt in the existing SQLite database.
- UUID idempotency keys return the original record on an identical retry and reject changed content. Undo requires a separate explicit approval and deletes only the record created by that receipt.
- A Chat Actions entry point provides preview, approval, execution receipt, recent history and undo. The action text is entered separately; no conversation context is submitted to the action endpoint. Playwright acceptance created a synthetic task, displayed its canonical record and receipt IDs, then approved undo; the workspace QA profile has no remaining test task. Actual Tauri development-window acceptance repeated preview, approval, receipt display and undo on an isolated profile. Screenshots: `output/playwright/vuae-01-action-desk-2026-12-15.png` and `output/playwright/native-vuae-action-2026-12-15.png` (local isolated test artifacts). Browser console had zero errors/warnings (one informational React DevTools message); no native console claim is made.
- Verification on this source: complete local suite **428 backend**, **215 frontend**, TypeScript/Vite passed; Rust **20/20**, runtime/security **3/3**; x64 NSIS development installer built (**118.29 MiB**). Packaged installer execution, upgrade/reinstall, and action backup/restore acceptance have not run. Existing GitHub CI Run 531 passed on commit `e51378f`; this Action Engine slice still requires its own remote CI run after commit/push.
- Reminder records are not yet delivered by a persistent scheduler. Do not claim alarm/reminder delivery, automation, or VUAE qualification from this slice.
