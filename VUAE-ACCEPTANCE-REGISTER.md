# VUAE item-level acceptance register

Updated 2026-12-15. Statuses here refer only to the concrete requirements listed below. Package and release status remain separate.

| ID | Requirement | Status | Evidence / remaining work |
|---|---|---|---|
| VUAE-01-01 | Typed allowlisted action mapping for local task, note and reminder creation | Accepted | `backend/universal_actions.py::REGISTRY`; preview tests verify a supported task and reject unsupported shell/download instructions. |
| VUAE-01-02 | Preview has no write side effect and each execution requires explicit approval | Accepted | `test_preview_interprets_supported_commands_without_writing_records`; `test_execute_needs_explicit_approval_and_reminder_due_time`. |
| VUAE-01-03 | Execution creates the corresponding canonical Workspace/Knowledge/Automation record | Accepted | `test_execute_creates_one_canonical_task_and_replay_is_idempotent`; reminder creation tested. |
| VUAE-01-04 | Durable receipt and identical retry return the same execution result without duplicate records | Accepted | `action_receipts` SQLite table; idempotent replay test verifies the same canonical record ID and exactly one task. |
| VUAE-01-05 | Reusing an idempotency key with changed content is rejected | Accepted | Same test verifies HTTP 409 for changed task content. |
| VUAE-01-06 | Undo requires explicit approval, removes only the action-created record and is idempotent | Accepted | `test_action_receipt_undo_removes_only_its_record_and_is_idempotent`. |
| VUAE-01-07 | Main Chat action UI, actual browser behavior, and native acceptance | Accepted | Browser and actual Tauri development-window preview, explicit approval, canonical record receipt and approved undo passed on isolated synthetic profiles. Screenshots: `output/playwright/vuae-01-action-desk-2026-12-15.png` and `output/playwright/native-vuae-action-2026-12-15.png`. Installed-package lifecycle remains a separate release gate. |
| VUAE-01-08 | Natural-language interpretation beyond the bounded supported command grammar | Pending | Parser intentionally rejects unsupported or ambiguous instructions; expand only with validated deterministic mappings and confirmation UX. |
| VUAE-11-02 | Persist action receipt without duplicating note/task content in receipt JSON | Accepted | Receipt stores canonical record ID plus request hash; focused test verifies synthetic note content is not copied into receipt payload. Backup/restore retention remains separately pending. |
| VUAE-11-01 | Action receipts survive backup export/import and interrupted restore | Pending | The existing v3 setup backup does not yet serialize action receipts. |

Do not infer acceptance for VUAE packages that have no rows yet. Add requirement rows as implementation and evidence become available.
