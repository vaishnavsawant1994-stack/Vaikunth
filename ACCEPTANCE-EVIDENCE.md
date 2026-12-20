# Acceptance evidence index

| Evidence area | Current source | Latest evidence / boundary |
|---|---|---|
| CHAT-J installed attachments | `CHAT-DEVELOPMENT-TRACKER.md` dated entries; `CHAT-WORKSPACE-QA.md` | Isolated installed QA package passed protected MP3/MP4 encrypted upload and local-only Whisper Tiny routing; MP3 byte-roundtrip matched SHA-256, and locked message/file reads returned 423. Tiny-model transcript accuracy was poor. Broader formats, OCR/playback, recovery and installer lifecycle remain open; CHAT-J is Partial.
| CHAT-L Live Voice | CHAT tracker 2026-12-20 entry | Real Gemini Live call completed; user confirmed audible reply. Do not list Gemini Live as pending.
| CHAT-L native Vision | CHAT tracker 2026-12-20 entries | Native Graphics Capture source/encoding/raw IPC are implemented and unit/build checked; no selected frame + local model answer observed. Acceptance remains open.
| VUAE-12-02 packaged Action Desk | `VUAE-ACCEPTANCE-REGISTER.md`, `VUAE-DEVELOPMENT-TRACKER.md`, `qa-evidence/vuae-action-dictation-installed-synthetic-2026-12-20.png` | Installed package synthetic eSpeak stream passed local Whisper dictation into Action Desk; local preview parsed correctly and was not executed. Human mic capture remains open; item remains Partial.
| CHAT-M privacy | CHAT tracker and `SECURITY.md` | Protected-folder safeguards exist; SQLite-wide encryption is not implemented. Validate derived-data and package boundaries.
| VUAE items | `VUAE-ACCEPTANCE-REGISTER.md` | 73/77 item rows accepted; 4 partial. Acceptance rows do not imply package completion.
| VUWE items | `VUWE-ACCEPTANCE-REGISTER-RECONSTRUCTED.md` | 27/93 accepted, 5 partial, 61 not accepted. Requirement IDs are reconstructed; retain this limitation.
| Exact-source CI | GitHub Windows workflow | Run 50564819414 passed for source `0924cb6`; its unsigned artifact is 118,905,628 bytes with digest `sha256:30eb99ff5df63d46a6e8a18cbf881e4186ae6cfdcb996992930ffd8d6521b803`. This is development CI evidence, not installed-package or release qualification.
| Prior Windows CI | GitHub Windows workflow | Run 50558925536 succeeded for `a4698af`; does not verify later source automatically.
| Local regression evidence | CHAT/VUAE/VUWE trackers | Counts are from different source checkpoints; always label exact source and do not combine as one current full-suite result.

Sanitized screenshots, synthetic profiles and generated installer artifacts are local ignored QA artifacts unless explicitly linked by a committed evidence entry. Never commit private data, credentials, real owner screenshots or local databases.

### CHAT-J installed MP4 preview slice (2026-12-20)

- In the existing isolated side-by-side installed QA profile, uploaded a synthetic 22,404-byte audio-only MP4 through the actual protected Files UI. It appeared as encrypted private media.
- Opened Preview in the installed UI; the protected blob-backed media player reached `readyState=4`, duration 2.919229 seconds, and `paused=false` after play initiation. The fixture has an AAC audio stream and no video stream. Audible output and completed playback were not confirmed, so only preview/player initialization is accepted.
- Removed that exact synthetic attachment through the UI confirmation; the UI reported removal and its row disappeared.
- This does not close CHAT-J. Packaged OCR, audible media playback, wider formats, generated/archive/backup attachment cases, installer upgrade/reinstall acceptance, and remaining evidence stay open.

### CHAT-J archive/backup regression slice (2026-12-20)

- Focused current-source pytest run passed 2 tests: encrypted protected Chat archive restore with private attachment ID remapping; encrypted managed-attachment backup/restore with tamper and idempotent-restore checks.
- These are backend/API regression results, not installed UI acceptance. Other protected attachment backup/export/restore combinations and broader media lifecycle remain open.

### CHAT-J installed protected OCR slice (2026-12-20)

- Uploaded a generated synthetic 900×220 PNG through the installed protected Files UI; its metadata row showed it was encrypted. Local `Extract text locally` returned the exact fixture phrase, `VAIKUNTH PRIVATE OCR QA 2026`.
- Removed the exact fixture through the UI and observed the empty private attachments state. This accepts only the installed protected PNG OCR workflow; scanned PDF/page OCR and wider file lifecycle are still open.

### CHAT-J installed scanned-PDF page OCR slice (2026-12-20)

- A synthetic image-only two-page PDF was uploaded via the installed protected Files UI and shown as encrypted. Page 1 local extraction returned `PRIVATE SCANNED PAGE ONE QA`; selecting page 2 returned `PRIVATE SCANNED PAGE TWO QA`.
- The exact synthetic PDF was removed through the UI and the empty state verified. This accepts page-specific installed OCR for this fixture only; other PDF layouts and file lifecycle gates remain open.

### VUWE-R023 Web transfer slice (2026-12-20)

- Current-source isolated Web UI moved a synthetic floating split Chat into a selected tab. The two saved messages and a synthetic unsaved composer draft survived; switching away and back preserved the draft. One canonical record per original Chat remained. SQLite integrity was `ok`, FK violations were `0`, then both fixtures were purged.
- This is one Web route only. Other transfer destinations and Native acceptance remain open; R023 is Partial.

### CHAT-M focused derived-data privacy regression (2026-12-20)

- Six current-source tests passed for sealed AI analysis/summary backups, no plaintext cross-module suggestion writes, encrypted private drafts, locked metadata concealment, unlock-gated semantic candidates, and encrypted/non-indexed protected attachments. No source code changed in this test-only slice; CHAT-M remains Partial for the broader derived-data and packaged/restart gates.

### VUWE-R023 floating-to-split Web route (2026-12-20)

- In isolated current-source Web UI, floated a synthetic split Chat, selected the existing source Chat in the dock target, and docked beside it. The app returned to side-by-side panes with two saved messages and the synthetic draft intact. Canonical row counts were unchanged; DB integrity and FK checks passed, and fixtures were purged.
- Along with the previously recorded floating-to-tab route, this remains partial because main-workspace/tab-group targets and Native transfer acceptance are open.
