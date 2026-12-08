# Advanced Chat development tracker

Baseline: `e56627dd35c06efe9b04da5201b64e509a85f724` on `main`. Track implementation slices independently; this is not a project completion percentage. Phase 1 is partially implemented and verified against isolated test databases.

| Phase | Scope | Status | Evidence / remaining work |
| --- | --- | --- | --- |
| CHAT-A | Existing workspace and folders | Implemented | Existing functionality and focused API regression suite. |
| CHAT-B | Local environment and frontend build | Passed | Latest full regression script: **138 passed**; TypeScript check and Vite production build passed (bundle 375.60 KB). |
| CHAT-C | Normalized conversation storage | Partial | Indexed message rows, stable IDs/timestamps, legacy JSON migration, 1,001-message API roundtrip, offset pagination, v2 restore, v3 encrypted backup and idempotent create/append/edit are covered. The React view opens metadata plus the latest 50-message page, loads older pages with scroll anchoring, stable-key rendering, counts, stale-response rejection, jump-to-latest and jump-to-bookmark. Saved-chat edits are revision-checked and idempotent: the edited user message remains stable, the previous full branch is retained as a version, later messages/bookmarks/provenance leave the active branch, and the UI can continue inference without duplicating the stored prompt. Fork, import and merge tests verify stable bookmark attachment through prefix truncation and fresh-ID remapping. A simulated interrupted legacy migration rolls back message/schema writes and retries successfully on an isolated DB. Prior browser acceptance on synthetic data rendered 50 initially and 1,005 after paging/inference; this slice browser-tested saved editing and real local inference, with prior branch visible in Versions. Query/performance measurements, 5k/10k histories and native long-history acceptance remain. |
| CHAT-D | Automatic saving and crash recovery | Partial | Global opt-in autosave exists after completed responses. New opt-in local composer recovery stores up to 12,000 characters in browser localStorage, keyed by saved chat ID or the unsaved-chat slot; it restores on reload/open, clears when disabled, and skips Temporary Chat. Browser reload acceptance verified recovery, Temporary Chat exclusion and opt-out clearing. Durable backend drafts, per-chat autosave, interrupted-response recovery and process-termination/restart acceptance remain. |
| CHAT-E | Multiple chat tabs and split screen | Pending | Separate conversations currently replace the active view. |
| CHAT-F | AI summaries, titles and intelligent organization | Pending | First-user-message title and manual summaries only. |
| CHAT-G | Advanced search and bookmarked-message library | Partial | New bookmarks use stable message IDs, legacy indices convert on metadata save, the standalone library shows bookmarked excerpts and exact-message jumps work. Indexed search and comprehensive filters remain. |
| CHAT-H | Semantic and cross-chat retrieval | Pending | Context is explicit-link/folder-instruction scoped only. |
| CHAT-I | Multi-model comparison/collaboration | Pending | One selected model per conversation; no parallel comparison. |
| CHAT-J | Attachment manager | Pending | Image input affordance is not a complete managed attachment system. |
| CHAT-K | PDF and folder exports | Pending | JSON, Markdown and text conversation export only. |
| CHAT-L | Scoped Voice and Vision | Pending | Protected chat shortcuts remain disabled pending scoped routing and device acceptance. |
| CHAT-M | Private folders and data protection | Pending | No owner authentication or database encryption at rest. |
| CHAT-N | Supervised agent execution | Pending | Agent is a mode label; no governed task execution. |
| CHAT-O | Native interaction and installer acceptance | Partial | Native Windows Chat generated a real local Ollama reply, manually saved it, and reopened the conversation with both messages present. Windows CI run 14 passed on `c9da57c`, including an unsigned installer artifact (115,257,167 bytes; artifact SHA-256 `c2d88405c51c94db01acd394e26a0aacba2bd6ff235a0c01a7a3632321fd3f6f`). Installer upgrade/data preservation and physical-device acceptance remain. |
| CHAT-P | Final v0.8 qualification | Pending | Do not version or describe this source as a qualified v0.8 release until mandatory gates pass. |

## Phase 1 test record

- Starting commit for this slice: `e56627dd35c06efe9b04da5201b64e509a85f724`. Current implementation slice is not yet committed. `.\scripts\test-all.ps1`: **138 passed**; TypeScript check and Vite build passed (375.60 KB). `.\scripts\test-desktop.ps1`: Rust tests **2/2**, `cargo check`, runtime/security tests **3/3**. Focused `backend/tests/test_chat_workspace.py`: **26 passed**.
- Saved-chat edit acceptance in browser: edited a saved user prompt, received the bounded updated page/count, used Generate response with local Ollama, saw the new response on the active branch and the previous response preserved in Versions. The prior session also verified 1,005-message browser paging and local inference. No 5k/10k benchmark or native long-history acceptance was performed in this slice.
- Isolated migration interruption test confirms SQLite rollback of partial message rows/schema version and successful retry from the untouched legacy record. This is failure-path regression coverage; it is not a full operational backup/restore rollback drill.
- Stable bookmarks are regression-tested across fork, import and merge. Import and merge create fresh message IDs and remap parent/bookmark references; fork filters bookmarks beyond its retained prefix.

- `.\scripts\test-all.ps1`: **131 passed**; `tsc --noEmit` and Vite production build passed.
- `.\scripts\test-desktop.ps1`: Rust tests **2/2**, `cargo check`, runtime/security tests **3/3**.
- Pagination, stable bookmark conversion/library/jump, incremental appends and server-built bounded inference context were added in this slice. `backend/tests/test_chat_workspace.py`: **22 passed**; latest full `scripts/test-all.ps1`: **134 passed**; frontend TypeScript and Vite build passed (bundle 374.45 KB). Browser acceptance used an isolated synthetic conversation and returned a real local model response.
- Opt-in composer draft recovery was verified in a browser on isolated development data: an ordinary unsent draft survived reload; Temporary Chat text did not replace or persist over it; turning the preference off cleared it and the next reload showed an empty composer. The current implementation stores drafts in browser localStorage and is not encrypted or shared with the desktop WebView profile.
- Native desktop runtime acceptance generated a local Ollama response, saved it, and reopened the saved chat with `2 of 2 messages loaded`. This verifies native interaction and persistence for a short conversation, not long-history paging or installer upgrade behavior.
- GitHub Windows Desktop CI completed successfully for commits `8d09a7bdc0ef827a41b4c23741ef711a9d352004` (run 12) and `c27779c18e185a63dee09aacc50f460f492268ce` (run 13).
- GitHub Windows Desktop CI run 14 passed for `c9da57c0ac48f7c9cc84a0c55294d45ca8229cb3`; the unsigned installer artifact was uploaded at 115,257,167 bytes with artifact digest `sha256:c2d88405c51c94db01acd394e26a0aacba2bd6ff235a0c01a7a3632321fd3f6f`.
- New isolated tests exercise a 1,001-message create/edit/page/branch/reopen flow, stable message IDs through an edit, append-only database writes, idempotent create retry, one-time migration of a legacy 40-message conversation, and encrypted v2 legacy-chat restore. Existing backup coverage exercises v3 normalized message restore, folders, links, bookmarks and message revisions.
- No packaged or owner database was migrated during these tests. The migration runs lazily when Chat Workspace opens a database; test databases were isolated under pytest temporary directories.

## Next Phase 1 work

1. Validate whether message editing should support assistant edits/branch selection; user-prompt edit persistence and bookmark remapping through fork/import/merge/version restore now have regression coverage.
2. Add indexed search and comprehensive bookmark/search filters.
3. Document and exercise a reversible migration/recovery procedure.
4. Measure query count and latency for thousands of synthetic messages, then test long-history behavior in browser and native windows.
5. Move opt-in draft recovery from per-browser localStorage into a reviewed durable/recovery design, add per-chat preferences and interrupted-response recovery, and retain Temporary Chat non-persistence and manual-save default.
