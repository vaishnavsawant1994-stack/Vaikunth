# Advanced Chat development tracker

Baseline: `79c98a0b07fa8c1468c487c390b1322f3b446371` on `main`; this pagination/bookmark slice is uncommitted. Track implementation slices independently; this is not a project completion percentage. Phase 1 is partially implemented and verified against isolated test databases.

| Phase | Scope | Status | Evidence / remaining work |
| --- | --- | --- | --- |
| CHAT-A | Existing workspace and folders | Implemented | Existing functionality and focused API regression suite. |
| CHAT-B | Local environment and frontend build | Passed | Latest full regression script: **134 passed**; TypeScript check and Vite production build passed (bundle 372.97 KB). |
| CHAT-C | Normalized conversation storage | Partial | Indexed message rows, stable IDs/timestamps, legacy JSON migration, 1,001-message API roundtrip, offset pagination, v2 restore, v3 encrypted backup and idempotent create/retry are covered. The React view opens metadata plus the latest 50-message page, loads older pages with scroll anchoring, stable-key rendering, counts, stale-response rejection, jump-to-latest and jump-to-bookmark. Saved-chat appends use an idempotent revision/count-checked endpoint. Saved-chat inference context is assembled server-side from the latest 39 canonical messages plus the current user message. Partial pages are protected from full-replacement writes. Browser acceptance on a synthetic chat rendered 50 messages initially, 100 after paging and 1,005 after two real local inference/append turns; bookmark library opened exact message 1,000 in a 50-message page; no browser console errors. Migration recovery evidence, query/performance measurements and native long-history acceptance remain. |
| CHAT-D | Automatic saving and crash recovery | Pending | Global opt-in autosave exists after completed responses. Per-chat preferences, durable unsent drafts, interrupted-response recovery and termination/restart acceptance remain. |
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
| CHAT-O | Native interaction and installer acceptance | Partial | Native UI was inspected; Windows CI built an unsigned v0.7.0-baseline installer. Native Chat inference, installer upgrade/data preservation and physical-device acceptance remain. |
| CHAT-P | Final v0.8 qualification | Pending | Do not version or describe this source as a qualified v0.8 release until mandatory gates pass. |

## Phase 1 test record

- `.\scripts\test-all.ps1`: **131 passed**; `tsc --noEmit` and Vite production build passed.
- `.\scripts\test-desktop.ps1`: Rust tests **2/2**, `cargo check`, runtime/security tests **3/3**.
- Pagination, stable bookmark conversion/library/jump, incremental appends and server-built bounded inference context were added in this slice. `backend/tests/test_chat_workspace.py`: **22 passed**; latest full `scripts/test-all.ps1`: **134 passed**; frontend TypeScript and Vite build passed (bundle 372.97 KB). Browser acceptance used an isolated synthetic conversation and returned a real local model response.
- New isolated tests exercise a 1,001-message create/edit/page/branch/reopen flow, stable message IDs through an edit, append-only database writes, idempotent create retry, one-time migration of a legacy 40-message conversation, and encrypted v2 legacy-chat restore. Existing backup coverage exercises v3 normalized message restore, folders, links, bookmarks and message revisions.
- No packaged or owner database was migrated during these tests. The migration runs lazily when Chat Workspace opens a database; test databases were isolated under pytest temporary directories.

## Next Phase 1 work

1. Add patch/edit persistence and preserve bookmark references through every branch/import/restore path.
2. Add indexed search and comprehensive bookmark/search filters.
3. Document and exercise a reversible migration/recovery procedure.
4. Measure query count and latency for thousands of synthetic messages, then test long-history behavior in browser and native windows.
5. Preserve current manual-save default and temporary-chat non-persistence while implementing crash-safe drafts in CHAT-D.
