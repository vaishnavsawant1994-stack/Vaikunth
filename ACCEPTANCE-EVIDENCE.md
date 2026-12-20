# Acceptance evidence index

| Evidence area | Current source | Latest evidence / boundary |
|---|---|---|
| CHAT-J installed attachments | `CHAT-DEVELOPMENT-TRACKER.md` dated entries; `CHAT-WORKSPACE-QA.md` | Protected text, archive/backup and protected OCR/media slices have recorded package evidence. Installed protected MP3/MP4 upload + local transcription is the current named gate.
| CHAT-L Live Voice | CHAT tracker 2026-12-20 entry | Real Gemini Live call completed; user confirmed audible reply. Do not list Gemini Live as pending.
| CHAT-L native Vision | CHAT tracker 2026-12-20 entries | Native Graphics Capture source/encoding/raw IPC are implemented and unit/build checked; no selected frame + local model answer observed. Acceptance remains open.
| CHAT-M privacy | CHAT tracker and `SECURITY.md` | Protected-folder safeguards exist; SQLite-wide encryption is not implemented. Validate derived-data and package boundaries.
| VUAE items | `VUAE-ACCEPTANCE-REGISTER.md` | 73/77 item rows accepted; 4 partial. Acceptance rows do not imply package completion.
| VUWE items | `VUWE-ACCEPTANCE-REGISTER-RECONSTRUCTED.md` | 27/93 accepted, 5 partial, 61 not accepted. Requirement IDs are reconstructed; retain this limitation.
| Exact-source CI | GitHub Windows workflow | Run 50559750169 passed for exact HEAD `67e943d`. Artifact `vaikunth-windows-unsigned` is available (118,911,626 bytes; digest `sha256:7de996c571318b811c2790df35bf9cdd4959e4009c148a58fa69a5d670ac1319`).
| Prior Windows CI | GitHub Windows workflow | Run 50558925536 succeeded for `a4698af`; does not verify later source automatically.
| Local regression evidence | CHAT/VUAE/VUWE trackers | Counts are from different source checkpoints; always label exact source and do not combine as one current full-suite result.

Sanitized screenshots, synthetic profiles and generated installer artifacts are local ignored QA artifacts unless explicitly linked by a committed evidence entry. Never commit private data, credentials, real owner screenshots or local databases.
