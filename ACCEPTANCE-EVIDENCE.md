# Acceptance evidence index

| Evidence area | Current source | Latest evidence / boundary |
|---|---|---|
| CHAT-J installed attachments | `CHAT-DEVELOPMENT-TRACKER.md` dated entries; `CHAT-WORKSPACE-QA.md` | Consolidated CHAT-J phase is recorded Accepted after installed protected MP3/MP4 local transcription, protected PNG OCR, scanned-PDF page-specific OCR, archive/backup and focused restore evidence. Tiny-model transcript errors have no approved numeric threshold. Installer lifecycle remains CHAT-O/P; wider security boundaries remain CHAT-M. |
| VUWE-R023 detached draft transfer | `VUWE-DEVELOPMENT-TRACKER.md` dated entries; local screenshot `.local/qa-vuwe-r023-installed-20261220/detached-draft.png`; `web/npm test`; desktop suite | Current-source Tauri and installed-package detach/dock round trips preserved the exact composer draft. The installed package also refreshed an existing canonical tab from 4/4 to 6/6 after messages were appended through the main window while detached; the exact draft returned and the detached window closed. Installed QA SQLite integrity `ok`, 0 FK violations and 0 persistent drafts. A synthetic local request in a detached window was saved under its originating canonical Chat; main-window history remained separate. Conflicting unsaved drafts in the existing and detached views were both retained by opening a second tab for the same canonical record; SQLite still had one conversation row. Request-active/cancellation transfer remains open, so R023 remains Partial. |
| CHAT-L Live Voice | CHAT tracker 2026-12-20 entry | Real Gemini Live call completed; user confirmed audible reply. Do not list Gemini Live as pending.
| CHAT-L native Vision | CHAT tracker and `CHAT-WORKSPACE-QA.md` 2026-12-20 owner-confirmed entry; isolated profile `.local/qa-chatl-native-vision-20261220-relaunched` | Owner confirmed selecting the synthetic Notepad window in the Windows picker, seeing a frame preview, receiving local Vision analysis that identified its synthetic text, then pressing Stop and seeing Vision off with the preview cleared. This was current-source Tauri development-window acceptance; no screenshot was independently captured because the required Computer Use runtime was unavailable. Installed-package lifecycle remains CHAT-O/P.
| CHAT-M protected local AI and folder lifecycle | `CHAT-DEVELOPMENT-TRACKER.md` and `CHAT-WORKSPACE-QA.md` dated 2026-12-20 entries; isolated `.local/qa-chatm-protected-schema-20261220/result.json`; backend tests `test_unlocked_protected_chat_uses_local_ai_for_sealed_analysis_and_auto_title`, `test_inherited_private_folder_status_tracks_ancestor_lock`, `test_deleting_empty_protected_folder_clears_cached_key`, and `test_inherited_private_chat_metadata_stays_out_of_search_indexes` | Real loopback `qwen2.5:0.5b-instruct` protected analysis and auto-title passed with the Pydantic JSON schema; suggestion/summary were encrypted at rest, locked analysis returned 423, and SQLite integrity was `ok`. Locking an inherited child returns 409 until its ancestor is locked. Deleting an empty key-owning folder removes its key wrapper and evicts the in-memory key after commit. An inherited protected child title/tag test verifies record redaction, exclusion from FTS before and after rebuild, hidden locked library state, and exact values after unlock. Full local suite passed: 550 backend/296 frontend, TypeScript/Vite, Rust 28/28 and runtime/security 4/4. CHAT-M remains Partial; transactional migration now covers supported message, version, suggestion, summary, inference-result, idempotency, draft and metadata rows. Non-empty scope deletion, wider derived-data review, restart and installed acceptance remain open. |
| VUAE-12-03 global Chat Action Desk Web | `VUAE-DEVELOPMENT-TRACKER.md` and `VUAE-ACCEPTANCE-REGISTER.md` dated 2026-12-20; disposable `.local/qa-vuae-global-actions-web-20261220` | Actual current-source Web UI previewed a synthetic task without writing, required approval, showed a canonical execution receipt, then successfully Undid the record. SQLite integrity `ok`, FK violations `0`, record count `0`; exactly the expected execute/undo audit pair remained. Playwright CLI console errors/warnings `0`. This accepts one main Chat Web scenario; VUAE-12-03 remains Partial for other surfaces and installed/native routing. |
| VUAE-12-02 packaged Action Desk | `VUAE-ACCEPTANCE-REGISTER.md`, `VUAE-DEVELOPMENT-TRACKER.md`, `qa-evidence/vuae-action-dictation-installed-synthetic-2026-12-20.png` | Installed package synthetic eSpeak stream passed local Whisper dictation into Action Desk; local preview parsed correctly and was not executed. Human mic capture remains open; item remains Partial.
| CHAT-M privacy | CHAT tracker and `SECURITY.md` | Protected-folder safeguards exist; SQLite-wide encryption is not implemented. Validate derived-data and package boundaries.
| VUAE items | `VUAE-ACCEPTANCE-REGISTER.md` | 73/77 item rows accepted; 4 partial. Acceptance rows do not imply package completion.
| VUWE items | `VUWE-ACCEPTANCE-REGISTER-RECONSTRUCTED.md` | 27/93 accepted, 6 partial, 60 not accepted. Requirement IDs are reconstructed; retain this limitation. Web, Tauri source and installed-package draft/history transfer evidence is recorded for R023; request-state transfer remains open. |
| Exact-source CI | GitHub Windows workflow | Run 50579729377 passed for `91526ef64f06b076bdad8835a694d02d9185dc92`, including installer/checksum artifact generation. Run 50581088807 for current source `2b6e62b3765aa61f22b2cfa0b8e43a93884078d7` was in progress at last check. CI artifacts are unsigned development builds, not installed-package or release qualification. |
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

| CHAT-M protected-scope migration | `CHAT-DEVELOPMENT-TRACKER.md`, `CHAT-WORKSPACE-QA.md`, synthetic pytest regressions | Bidirectional protected/plain migration passed with IDs/content/version/draft/title/tag preservation, encrypted-at-rest and FTS assertions, and database integrity. Linked attachments, active inference and Agent-derived references fail closed; integrated verification passed 551 backend/296 frontend, TypeScript/Vite, Rust 28/28 and runtime/security 4/4; exact-source CI remains pending. |

| CHAT-M Master Chat migration boundary | `CHAT-DEVELOPMENT-TRACKER.md` and `CHAT-WORKSPACE-QA.md` 2026-12-20; `test_chat_scope_migration_refuses_linked_master_chat_workflows` | An isolated migration attempt with a linked synthetic Master Chat step returned 409 without changing the conversation scope/messages or workflow link; SQLite integrity remained `ok`. Focused tests 4/4; integrated 552 backend/296 frontend and TypeScript/Vite passed. CI for the exact guard source is pending. |

| CHAT-M protected inference diagnostics | CHAT tracker/QA 2026-12-20; `test_protected_inference_errors_are_sealed_and_migrate_with_the_chat` | Synthetic provider error marker is absent from protected SQLite error storage, returned exactly by the authorized request API, upgrades a synthetic legacy plaintext row back to ciphertext on authorized read, then migrates to plaintext in an ordinary folder and back to ciphertext in the protected folder. Focused 2/2; integrated 553 backend/296 frontend and TypeScript/Vite passed. Exact-source CI pending. |

| CHAT-M protected Agent diagnostics | CHAT tracker/QA 2026-12-20; `test_protected_agent_step_errors_are_sealed_at_rest` | With explicit private-action export approval, a synthetic Agent failure diagnostic was absent from SQLite plaintext, present in the authorized run response, and the existing retry/backup test stayed green. Focused tests 2/2; integrated 554 backend/296 frontend, TypeScript/Vite passed. Exact-source CI pending. |

| CHAT-M protected-folder relocation and cleanup | CHAT tracker/QA 2026-12-20; `test_protected_folder_can_be_deleted_after_moving_its_chat_scope` | Synthetic conversation moved between separate protected keys, source folder was deleted after becoming empty, source cached key/wrapper removed, and destination history decrypted intact. SQLite integrity `ok`, no FK violations. Focused 1/1. Non-empty direct delete remains refused. |

| CHAT-M protected process restart | CHAT tracker/QA 2026-12-20; `test_protected_folder_requires_unlock_after_real_process_restart` | Two separate Python processes shared only a temporary profile; process two started locked, denied chat read with 423, then returned exact content after explicit passphrase unlock. SQLite marker absent, integrity `ok`, no FK violations. Focused 1/1; complete Chat workspace module 166/166. This does not establish installed-package restart acceptance. |
