# Vaikunth v0.5.0 — Shared setup platform

**Historical milestone snapshot:** this file records acceptance at its named milestone and may not reflect later source changes. For current project and Chat qualification, see [PROJECT-STATUS.md](PROJECT-STATUS.md) and [CHAT-DEVELOPMENT-TRACKER.md](CHAT-DEVELOPMENT-TRACKER.md).

This is a **foundation release**, not acceptance of the entire 25-module roadmap. It extends v0.4.0 (commit `41ac60494ce86112ef71631681f7870a149cbc9c`) without replacing the existing AI, Voice and Vision features. All 22 additional setup entries are routed to real configuration, data, or diagnostic functionality. Records describing external tools, agents, connections and devices are intentionally inert; a record is not an installed integration.

## Scope and gaps by module

| Module | Implemented in this release | Remaining |
|---|---|---|
| 04 Memory | Persistent local SQLite, manual capture/review/edit/delete, search, tag relationship graph, timeline, save/load conversations, opt-in local chat context | Automatic extraction, semantic search, cloud sync, richer visualization, retention policy |
| 05 Knowledge | Notes and UTF-8 text document import, search and opt-in lexical retrieval | Embedding models/vector database, web ingestion, retrieval evaluation, citation verification |
| 06 Owner | Name, language, preferences and goals | Identity verification/authentication, richer profile, recognition |
| 07 Personality | Style and custom instructions in opted-in local chat | Advanced profiles, per-project settings, cloud personalization |
| 08 Skills | Local prompt and reference library, manual reuse in chat | Executable skill installation, sandbox, signed packages, GitHub catalog |
| 09 Tools | Real bounded calculator and reference library | File, terminal, document and coding tool adapters with approvals |
| 10 Computer | Manual read-only procedures | Native runtime, mouse/keyboard, accessibility, action approvals and overlays |
| 11 Browser | HTTP(S) bookmark library, explicit user-opened links | Chromium control, browser research/automation and approved download execution |
| 12 Connections | Connection inventory and existing AI/Voice/Vision configuration shortcuts | General MCP, REST/OpenAPI discovery, OAuth, permissioned connector execution |
| 13 Agents | Agent prompt profiles, manual chat draft reuse | Agent execution engine, tool policies, orchestration, run monitoring |
| 14 Automation | Local due reminders, repeating interval and completion, foreground polling | Durable background scheduler, event triggers, action execution, OS notifications |
| 15 Workspace | Project, task, goal and note records | Project-scoped context, collaboration, richer project management |
| 16 Communication | Drafts, contacts and meeting records, text export | Email/calendar/chat connectors, authorized send and scheduling |
| 17 Creation | Editable text documents, briefs and code records with export | Image/video/audio engines, native Office artifacts, application build execution |
| 18 Devices | Manual device inventory | Native apps, authenticated pairing, synchronization, remote access |
| 19 Hardware | Platform, architecture, CPU threads, GPU utility presence | Actual GPU/VRAM inventory, benchmarking, multi-GPU scheduling, remote compute |
| 20 Storage | SQLite size, disk capacity, record counts | Cloud storage, vector/PostgreSQL integration, migrations and encryption at rest |
| 21 Security | Existing loopback guard, local-context opt-in, setup metadata audit, request size limits | Authentication, centralized permissions, tamper-evident audit, encryption at rest, global stop, independent review |
| 22 Appearance | Main-chat dark/light/system theme, accent, reduced motion | Complete theme coverage/visual QA and advanced editor; setup dialogs stay dark |
| 23 Avatar | Orb, minimal/hide and size options | 3D assets, expressions and lip-sync |
| 24 Diagnostics | SQLite quick check and executable detection | Full engine inference/performance and native diagnostics/repair |
| 25 Backup & Recovery | Actual password-encrypted AES-GCM backup, preview, atomic nonconflicting merge, password/tamper rejection | Scheduled backups, remote encrypted storage, full app/model/settings backup, native recovery |

## Security and privacy decisions

- Start the backend on `127.0.0.1` only. This remains an unauthenticated single-user development API; do not expose it on a LAN or the public internet. The existing Host/Origin checks are defense in depth, not authentication.
- New setup data is in `~/.vaikunth/setup/platform.sqlite3` (override `VAIKUNTH_SETUP_DIR`). No automatic memory extraction or chat persistence; explicitly save a conversation. Local memory/knowledge and profile use require both the saved setting and an explicit flag on each chat request. The UI checkbox applies for the current conversation only. Context is rejected for cloud or non-loopback Ollama. Stored context is marked untrusted; prompt-injection immunity is not guaranteed. Reviewed, archived, completed and saved-conversation records are excluded from recall. Retrieval is lexical and can be imperfect, particularly for complex multilingual queries.
- Do not store API keys, passwords or sensitive credentials in record contents. SQLite contents are plaintext; deletion is logical database deletion, not secure forensic erasure. API credentials continue to use existing OS keyring/environment pathways. Backups protect setup records/preferences only, using scrypt-derived AES-GCM with random salt and nonce. Passwords are not persisted. Choose a strong unique passphrase and keep it safe. Restore validates schema, refuses conflicting record IDs and disables context opt-in. Backup excludes model files, existing AI/Voice/Vision settings, keys and audit history. Restore preview is advisory and the confirmation request revalidates the merge.
- No arbitrary command execution, automatic remote interaction, background agent actions, cloud storage or new cloud calls were enabled. External integrations and native control require additional design, authorization and testing.

## Tests performed

- `python -m pytest backend/tests -q`: 102 passed, comprising 78 existing regression tests and 24 new setup platform cases (including 14 parametrized record-module cases). Existing real OCR/audio/PDF/video checks executed in this environment. Provider tests use controlled fixtures; not real cloud inference.
- Real SQLite create/read/update/delete, tag graph, preference persistence, chat-context isolation, reminder recurrence, arithmetic, audit metadata and actual encrypted backup/restore were exercised. Tests use temporary directories, not owner data.
- TypeScript syntax/transpilation: 9 files, no syntax errors. Full React type-check and Vite build blocked by unavailable dependencies (`registry.npmjs.org` DNS resolution failed). No live browser or native desktop acceptance.

## Local acceptance

1. Install the backend requirements including cryptography; start the loopback server and install web dependencies (`cd web; npm install; npm run dev`). Open Settings → Setup Vaikunth and verify all 25 entries; search and open each module. Verify keyboard focus, responsive layout, theme contrast, and controls using actual browsers.
2. Save two active memory/knowledge records with the same tag. Check graph, search, edit/delete, save and reload a chat. Enable local context, choose a local model and explicitly toggle context in chat. Verify the response and context source count. Repeat without the checkbox and with a cloud model; stored context must not be used. Do not rely on LLM output alone to verify privacy.
3. Create a past-due reminder and a repeating reminder; confirm completion and next date. Check workspace, prompt reuse, bookmarks, draft and document export. No automatic external actions should occur.
4. Export an encrypted backup using a strong temporary test passphrase. Restore into an isolated `VAIKUNTH_SETUP_DIR`, preview and confirm, reject the wrong password and conflicts, and verify records and disabled context. Do not restore into production data for testing.
5. Complete all unresolved AI/Voice/Vision checks in existing QA files and qualify native runtime, GPU/driver, microphone, camera, screen sharing and authorized provider inference. The current milestone is not full product acceptance.

Real server smoke: `qa-evidence/platform-http-check.json` records eleven successful loopback HTTP calls, including health and all three existing setup status routes, new setup status, record creation/search, calculation (12 × 7 = 84) and encrypted backup/restore preview. This used synthetic test data in an isolated temporary directory and no paid inference.
