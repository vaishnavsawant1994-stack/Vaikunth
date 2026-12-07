# Vaikunth capability register

Status reflects checked-in source at the v0.7.0 Windows desktop foundation. Each next milestone requires feature-specific security review and live acceptance; a setup record or UI reference is not an implementation.

| Capability | Existing source and gap | Dependencies / security / completion evidence | Order |
|---|---|---|---:|
| Advanced memory | Local memory records and opt-in local-context retrieval exist; automatic extraction and semantic ranking are absent. | Define consent, retention, deletion and source references; test cross-record isolation, retrieval quality and cloud exclusion. | 1 |
| Knowledge | Imported text records and lexical search exist; robust ingestion, chunking, embeddings and vector search are absent. | Local parsers, embedding model and vector index; defend against prompt injection, validate file limits and test retrieval. | 2 |
| Owner personalization | Local owner profile preferences can be opted into local context; adaptive preferences are absent. | Explicit review/edit/forget controls; never send to cloud without per-request approval; test data minimization. | 3 |
| Personality | Voice/personality instructions are preferences only; no versioned safe profile lifecycle. | User-owned profiles, prompt boundaries and deterministic reset/preview tests. | 4 |
| Skills and executable tools | Skills and tool records are inert references/prompts; no execution engine exists. | Isolated sandbox, narrow schemas, per-action approval and adversarial tool tests before execution. | 5 |
| Tool registry | Some tool references are stored in local setup modules; no executable permission registry. | Capability metadata, provenance, revocation and negative authorization tests. | 6 |
| Native computer interaction | No mouse, keyboard or arbitrary computer control. | Separate explicit action-preview/approval design, least privilege and safe rollback; not a desktop-shell shortcut. | 7 |
| Browser research | Browser references/URLs can be opened by the user; no controlled research browser or automation. | Sandboxed browser, prompt-injection defense, domain consent and recorded evidence tests. | 8 |
| MCP / REST / OpenAPI / OAuth | Connection inventories exist without live external integrations. | Secret storage, OAuth state/PKCE, per-server scopes, SSRF defenses, user consent and mock plus real account tests. | 9 |
| Agents / multi-agent | Agent prompts/profiles are manually saved; no execution or orchestration. | Tool permissions, budget/stop control, isolation, audit trails and adversarial multi-agent tests. | 10 |
| Background automation | Tasks/reminders and app-open Today view exist; no persistent service/scheduler. | Opt-in Windows service/task, secure IPC, duplicate suppression, pause/stop and closed-app tests. Startup stays disabled by default. | 11 |
| Projects and workspaces | Local project/task records and filtered pages exist; advanced dependencies/planning are absent. | Local schema/versioning and migration tests; preserve existing records. | 12 |
| Communication integrations | References to communication apps can be stored; no email/calendar/messaging execution. | Provider OAuth scopes, preview/confirmation for sends and recipient/transaction safeguards; sandbox account tests. | 13 |
| Creation | Text drafts/creation records exist; no complete image/audio/video/document generation pipeline. | Local/provider models and export validation; explicit cost/consent before any cloud generation. | 14 |
| Devices and sync | Connected Devices is an inventory only; no pairing or synchronization. | Cryptographic device identity, key rotation, replay prevention, end-to-end encryption and recovery tests. | 15 |
| Hardware management | AI setup detects/selects local models; no robust GPU/VRAM scheduler or multi-GPU runtime. | Hardware telemetry permission, safe resource limits and reproducible inference benchmarks. | 16 |
| Storage | SQLite and user data directories exist; advanced user-controlled storage routing is absent. | Preflight, backup, atomic migration and rollback; avoid revealing arbitrary filesystem contents. | 17 |
| Authentication / at-rest encryption | OS keyring for credentials and encrypted setup backup exist; SQLite is plaintext and there is no multi-user authentication. Desktop local API has a per-launch token. | Threat model, OS-protected key management, migration/backup recovery, lock-screen behavior and tamper tests. | 18 |
| Appearance / accessibility | Themes and responsive navigation exist; advanced contrast, screen reader and accessibility qualification remain. | WCAG/Windows high contrast, keyboard/focus and assistive-technology acceptance. | 19 |
| Avatar / lip sync | No 3D avatar or lip synchronization. | Optional local rendering/runtime, explicit camera/voice boundaries, accessibility and performance tests. | 20 |
| Diagnostics / repair | Health/status views exist; no autonomous repair. | User-reviewed diagnosis, allowlisted reversible repairs and audit/rollback tests; never execute arbitrary commands. | 21 |
| Backup / recovery | Encrypted setup-record backup/restore exists; it excludes databases outside scope, credentials and models. | Whole-profile snapshot plan, integrity checks, restore simulation and user-approved migrations. | 22 |
| Production qualification | Current desktop build and unsigned installer are generated; install lifecycle, native device, signing, update, crash and security qualification remain. | Reproducible CI, signed provenance, install/upgrade/uninstall/data-preservation, accessibility and release approval. | 23 |
