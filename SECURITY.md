# Security notes

- Development services bind to loopback only. Do not proxy or expose the FastAPI service to a public interface.
- Packaged Tauri API uses an unpredictable per-launch token, random loopback port, strict host/origin validation, restricted CORS, a restrictive CSP, and a narrow capabilities file. Tauri does not expose a shell plugin or generic filesystem command.
- The token is process memory and trusted-WebView IPC state. It is not a defense against a malicious local process running as the same user or a compromise of the frontend itself.
- API secrets remain in the OS credential store or environment variables. Do not log, commit, or place credentials in frontend source.
- Voice, camera and screen permissions are user initiated. The tray emergency stop releases active media tracks. There is no automatic capture or background screen recording.
- Local SQLite data is plaintext at rest. Existing encrypted setup backup behavior is separate and does not encrypt databases, downloaded models, or cloud credentials.
- Newly uploaded/restored managed attachment bytes use AES-256-GCM with a key in the OS credential store. Legacy managed attachment files remain plaintext until the user runs the explicit confirmed migration in My Files. Loss of the OS key makes encrypted managed files unrecoverable. Extracted text/knowledge records and the SQLite database are not covered by this file encryption. Password-encrypted exports decrypt files only inside the archive creation path.
- Native Tauri permissions are restricted to core defaults, global shortcut registration/unregistration, and notification permission/send. Review capability changes before adding native APIs.
- No cloud provider is called by builds or automated tests. Cloud calls require existing user configuration and explicit feature consent.
- Release builds are currently unsigned and have not completed installation qualification.

## Security scope and explicit limitations

Vaikunth is a local, single-owner application. It does not provide enterprise role-based access control (RBAC), multi-user tenancy or administration, or an enterprise audit/compliance system. Action receipts and local audit history support product workflows; they are not a compliance certification or tamper-proof enterprise audit service.

SQLite databases and the complete application profile are not encrypted at rest. Protected Chat folders encrypt the explicitly supported content surfaces described in `CHAT-WORKSPACE-QA.md`, but routing/status metadata and separately governed canonical records can remain outside that folder encryption. Managed attachment encryption is distinct from database encryption; legacy managed files remain plaintext until the explicit migration is completed.

Cross-protection migration is supported only for the specifically implemented and tested data types. Unsupported linked Knowledge, Master Chat, active-inference, or applied-action references are rejected/fail closed where coordinated migration is unavailable. A refusal is a safety boundary, not a claim that those records have been migrated or encrypted. These limitations remain release-visible and must not be represented as full-profile encryption or enterprise security.
