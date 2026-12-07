# Advanced Chat development tracker

Baseline: `d6f59bbd4b17672d2ad5b55a80c83b21bd077fe8` on `main`. Track implementation slices independently; this is not a project completion percentage. Phase 1 is partially implemented and verified against isolated test databases.

| Phase | Scope | Status | Evidence / remaining work |
| --- | --- | --- | --- |
| CHAT-A | Existing workspace and folders | Implemented | Existing functionality and focused API regression suite. |
| CHAT-B | Local environment and frontend build | Passed | 131 tests, TypeScript check and Vite build pass on current working tree. |
| CHAT-C | Normalized conversation storage | Partial | Indexed message rows, stable IDs/timestamps, legacy JSON migration, 1,001-message API roundtrip, offset pagination, long branch, v2 restore, v3 encrypted backup, idempotent create/retry and append-only row writes are covered. React still loads and submits a complete history. Add migration rollback/recovery evidence, bookmarks keyed by stable IDs, query-count/performance checks and browser/native long-history acceptance. |
| CHAT-D | Automatic saving and crash recovery | Pending | Global opt-in autosave exists after completed responses. Per-chat preferences, durable unsent drafts, interrupted-response recovery and termination/restart acceptance remain. |
| CHAT-E | Multiple chat tabs and split screen | Pending | Separate conversations currently replace the active view. |
| CHAT-F | AI summaries, titles and intelligent organization | Pending | First-user-message title and manual summaries only. |
| CHAT-G | Advanced search and bookmarked-message library | Partial | Basic title/message text filters and chat-level bookmarked view exist. Indexed search, exact-message bookmark library/jump and comprehensive filters remain. |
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
- New isolated tests exercise a 1,001-message create/edit/page/branch/reopen flow, stable message IDs through an edit, append-only database writes, idempotent create retry, one-time migration of a legacy 40-message conversation, and encrypted v2 legacy-chat restore. Existing backup coverage exercises v3 normalized message restore, folders, links, bookmarks and message revisions.
- No packaged or owner database was migrated during these tests. The migration runs lazily when Chat Workspace opens a database; test databases were isolated under pytest temporary directories.

## Next Phase 1 work

1. Switch the React conversation screen to bounded page retrieval and append/patch writes so it does not hold or submit the entire history for each save. Backend append-only row writes are already implemented for full-prefix saves.
2. Add stable-message-ID bookmark storage with compatibility conversion from existing message-index bookmarks.
3. Document and exercise a reversible migration/recovery procedure.
4. Measure query count and latency for thousands of synthetic messages, then test long-history behavior in browser and native windows.
5. Preserve current manual-save default and temporary-chat non-persistence while implementing crash-safe drafts in CHAT-D.
