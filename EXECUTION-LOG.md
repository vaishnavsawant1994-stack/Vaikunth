# Vaikunth execution log

## 2026-12-20 - packaged local Action Desk dictation slice

- In the isolated installed QA app, routed an offline synthetic eSpeak WAV through the actual Action Desk `Dictate locally` control and installed Whisper Tiny. The field received `Remind me to review Vaikunth tomorrow at 9 a.m.`; after text normalization, preview parsed a `reminder.create` for `review Vaikunth` due 21/12/2026 09:00 Asia/Kolkata.
- Did not approve or execute the preview. Local API request evidence only; action receipts `0`, no reminder record created, SQLite integrity `ok`, FK violations `0`. Screenshot: `qa-evidence/vuae-action-dictation-installed-synthetic-2026-12-20.png`.
- VUAE-12-02 remains Partial because this uses a synthetic stream and does not resolve the previous real microphone recognition failure. No source code changed; VUAE row count remains 73 Accepted / 4 Partial / 0 Pending.

## 2026-12-20 - installed protected-media functional slice

- Current `main` source `692055eb929242ced9e3dd4238c6a45a4d0287db`; exact-source Windows CI `50571728018` was in progress at last check. Its parent source `b2a22e7415f7ce9bbeb31a62682c4931368decaa` passed run `50570421369`.
- Safely installed an isolated local QA build with a unique product identifier and Start Menu folder, preserving all existing per-user installs. Whisper Tiny was downloaded through the app's explicit model UI. A local-only synthetic Chat used installed Qwen, then a protected passphrase + current-account folder accepted synthetic media.
- Protected MP3 and MP4 uploads appeared encrypted; both local transcription API calls returned `200`, with no cloud route. MP3 unlocked download returned `200`, 24,076 bytes and source-matching SHA-256. Tiny transcript quality was poor. While locked, message and attachment-content requests returned `423`. Removed the private blobs; final media check was SQLite integrity `ok`, FK `0`, attachment rows/files `0`. Isolated profile retains one synthetic folder/key and two-message Chat.
- CHAT-J remains PARTIAL for broader media, OCR/playback, archive/backup, installer lifecycle and transcription quality. Native CHAT-L picker interaction remains open. The required Computer Use skill's `node_repl`/`sky` tool is unavailable in this session, so no OS picker interaction was attempted.
- Documentation-only source commits in this slice: `eec75e9`, `2b89436`, `b2a22e7`, `692055e`; the project worktree is clean. No source implementation changed in this installed acceptance slice.

## 2026-12-20 - master execution baseline

- Read the supplied master prompt and repository `AGENTS.md`; confirmed repository `F:\Vaikunth`, branch `main`, clean worktree, HEAD `67e943dbd6b498d91d0b04ec52e3872c4f7f033e`, origin `vaishnavsawant1994-stack/Vaikunth`.
- Exact-source Windows CI run `50559750169` for this commit completed successfully. GitHub lists the unsigned installer artifact as available (118,911,626 bytes; digest `sha256:7de996c571318b811c2790df35bf9cdd4959e4009c148a58fa69a5d670ac1319`). Runs `50558925536`, `50558356108` and `50557857775` are earlier checks and do not substitute for this run.
- Current row registers: VUAE **77 rows: 73 Accepted, 4 Partial, 0 Pending**; VUWE **93 rows: 27 Accepted, 5 Partial, 61 Not accepted**. CHAT latest phase state in the supplied audit is 10/16 accepted, 5 partial, 1 pending; tracker confirms CHAT-J/L/M/N/O partial and CHAT-P pending.
- Found no master completion checklist, master todo, execution log, requirements traceability, acceptance evidence, blockers/risk or release-readiness artifact. Added the initial documents in this commit.
- The external aggregate 11/48 accepted, 33 partial, 4 pending is not derivable from checked-in package-level records; the new checklist marks this discrepancy rather than silently endorsing a count. The VUAE item register has no VUAE-09 rows.
- Current highest-priority work remains installed protected MP3/MP4 CHAT-J acceptance, followed by native Windows Vision. Gemini Live is recorded as accepted from user confirmation.
- No source implementation was changed in this initial documentation slice. Tests are not rerun for documentation-only edits; exact-source Windows CI is the verification gate.


## 2026-12-20 - exact-source artifact verified and install safety checked

- Confirmed Windows CI `50559750169` passed for exact source `67e943dbd6b498d91d0b04ec52e3872c4f7f033e`. GitHub reports unsigned artifact `vaikunth-windows-unsigned` (118,911,626 bytes; digest `sha256:7de996c571318b811c2790df35bf9cdd4959e4009c148a58fa69a5d670ac1319`). Downloaded the artifact to ignored `.local/qa-chatj-installed-505597` and verified local ZIP SHA-256 `7DE996C571318B811C2790DF35BF9CDD4959E4009C148A58FA69A5D670AC1319`, matching GitHub.
- Read-only Windows inspection found three existing per-user uninstall registrations (`Vaikunth CHAT-I QA`, `Vaikunth Desktop`, `Vaikunth Desktop QA`) and an IDE-open CHAT-I executable. No NSIS installer was run and no existing install/profile was modified. A side-by-side installed-package method that preserves those registrations is still required before CHAT-J installed protected MP3/MP4 can be accepted.
- No source implementation or tests changed in this slice. Documentation now records the exact CI result and artifact. CHAT-J/L/M/N/O remain partial and CHAT-P is pending; v0.8 is not qualified.

## 2026-12-20 - native VUWE-R023 grouped-tab transfer and master-ledger reconciliation

- In an isolated current-source Tauri development profile, exercised the native UI route that moves a floating Chat back into its existing grouped tab. The synthetic conversation remained canonical, the unsaved composer draft and saved message survived transfer and tab switching, and no page errors were observed. Local screenshots are `.local/qa-vuwe-r023-native-cdp-20261220/r023-native-transfer.png` and `r023-native-transfer-restored.png`; these ignored QA artifacts are not committed.
- Purged the synthetic R023 records through the app and checked the isolated DB: integrity `ok`, no foreign-key violations, and no matching fixtures remained. No owner content or remote model call was used.
- Updated master checklist, active to-do, release readiness, blockers and evidence index to source commit `0a664bd373e4935589c52ce1d774628c50701764` and current phase/item counts. Corrected stale CHAT-J Partial wording and old VUWE-R023 failure wording. CHAT-J remains Accepted; VUWE-R023 remains Partial pending native detached-window and installed-package paths.
- Exact-source Windows CI `50579079257` was still in progress when checked. No new runtime acceptance is claimed by these documentation changes; no tests were rerun for documentation-only edits.

## 2026-12-20 - prepared native CHAT-L synthetic screen-selection acceptance

- Built and launched the current-source Tauri app from isolated profile `.local/qa-chatl-native-vision-20261220`; its first run required a cold Rust build. A disposable Notepad window shows only the synthetic phrase `VAIKUNTH NATIVE VISION QA - 2026-12-20`.
- Opened Vision through the native Chat UI, then invoked `Select window or display`. Windows shows the `Windows Capture Picker` process and the UI reports it is waiting for the source picker. Owner selection is pending. No frame was captured, analyzed, saved or uploaded; CHAT-L remains Partial.
- Local `ollama list` returned the installed `qwen2.5vl:3b` model. This checks availability only and is not inference evidence.
- Exact-source CI passed for `0a664bd` in run `50579079257` and for `91526ef` in run `50579729377`. The next source changes require a new exact-source run.

## 2026-12-20 - native CHAT-L picker request did not resolve

- Revalidated the isolated native Vision attempt after the prior turn. The picker window was no longer present, while the UI still displayed `Waiting for the browser or Windows source picker`; no preview image or analysis response appeared. No user selection was confirmed.
- Stopped the Tauri process owned by the isolated QA launch. Verified its WebView debug port closed. Closed only the synthetic Notepad window launched for this test. Owner profiles and unrelated Vaikunth processes were left untouched.
- Microsoft documents `GraphicsCapturePicker.PickSingleItemAsync` as a UI-thread API. The current `windows-capture` 2.0.1 wrapper creates its own hidden owner window and message pump on the capture worker; whether this satisfies the API threading requirement is not established. The diagnosis is open, not a confirmed root cause.
- No source change was kept from an experimental draft because it lacked a correct capture-item handoff and had not compiled or passed UI testing. CHAT-L remains Partial; the next fix must preserve Windows user-mediated selection and add observable cancellation/error completion.

## 2026-12-20 - VUWE-R023 native detached-window draft handoff implementation

- Added a one-time in-memory native draft handoff keyed to canonical conversation ID, with a 60-second expiry and 12,000 UTF-16 code-unit bound. The matching detached WebView consumes it through runtime config. No draft is written to disk or included in URLs or logs.
- Detach now refuses while a request/save/page load or unsaved message batch is active. A nonempty draft is not sent to an already-open detached window; the source pane remains available.
- Validation: frontend tests 295/295; TypeScript and Vite production build passed; Rust tests 28/28. The native QA route reached an existing detached window and exercised the safe refusal. Newly-created-window draft receipt and installed-package transfer remain unverified; R023 stays Partial.
- Next: run the actual current-source native flow using a conversation with no existing detached window, verify the exact draft appears there and remains absent from persistent draft storage, then close/purge only the synthetic fixtures. Reconcile exact-source CI after the source commit.

## 2026-12-20 - VUWE-R023 current-source native draft transfer accepted

- Repeated the native UI test after closing the previous detached fixture. Opened the saved synthetic conversation in a split pane, typed `R023 one-time draft reaches new native window`, and detached it. The newly created Tauri window showed the exact draft and retained the same two saved messages; the source split pane closed after successful creation.
- Captured `.local/qa-vuwe-r023-native-cdp-20261220/r023-native-detached-draft-received.png` for sanitized local evidence. The screenshot is not committed.
- Verified SQLite had 0 persistent draft rows. Purged both synthetic chats via the canonical Chat API; afterward `integrity_check=ok`, foreign-key violations 0, message rows 0 and draft rows 0.
- This accepts the current-source Tauri detached-window route only. Installed-package transfer still remains open, so VUWE-R023 stays Partial. Source implementation: `d4e7fa6aff74a0422624202ce51338faf535d861`.
- Full local regression was then run through `scripts/test-all.ps1`: backend **547 passed**, frontend **295 passed**, TypeScript and Vite production build passed. Native suite: **28 Rust tests passed**; `scripts/test-desktop.ps1` passed profile checks and **4 runtime/security tests**. Exact-HEAD GitHub CI run `50585686074` passed on `109176dbf22c773963b916bcfe5487cf66b2333a`, including NSIS, checksum, and artifact upload.

## 2026-12-20 - VUWE-R023 installed-package dock-back with an unsaved draft

- Fixed the installed native return path: the detached WebView sends a bounded transient draft with its canonical Chat ID; the main window restores it into the matching tab. Recovery data is no longer deleted before the handoff. Docking remains blocked while editing, saving, or inference is active/queued, or while saved messages differ.
- Rebuilt and installed `Vaikunth VUWE R023 QA_0.7.0_x64-setup.exe` (118.40 MiB) in a unique side-by-side QA location. Actual local inference used `smollm2:135m`; the synthetic 2-message conversation was saved, branched, split, detached, and docked back. The detached window closed; the exact text `R023 installed package detached draft survives transfer` appeared in the main-window composer with the same 2/2 saved messages. No page errors were observed. QA SQLite integrity was `ok`, foreign-key check was empty, and `chat_drafts` contained 0 rows. The screenshot is `.local/qa-vuwe-r023-installed-20261220/detached-draft.png` and is not committed.
- `web/npm test` passed **295/295**; `web/npm run build` passed TypeScript and Vite; `cargo test --manifest-path web/src-tauri/Cargo.toml` passed **28/28**; `scripts/test-desktop.ps1` passed profile checks, Rust **28/28**, Cargo check and runtime/security **4/4**.
- R023 remains Partial because request-in-flight/cancellation state preservation across movement is not yet accepted. The QA profile contains only synthetic fixtures; the user setup DB `C:\Users\omgaj\.vaikunth\setup\platform.sqlite3` retained its pre-test timestamp and was not changed.
- Next: commit and push this source/evidence slice, then verify exact-source Windows CI. Continue the remaining R023 request-state case and other approved project work without reopening accepted phases.


## 2026-12-20 - VUWE-R023 dock receiver refresh and handoff queue

- The dock receiver now refreshes the latest canonical 50-message page and revision when its Chat is already open, preserving the detached composer draft. New-chat handoffs arriving while the main workspace is busy are bounded and queued for later application.
- Frontend regression: **295/295**; TypeScript and Vite production build passed (**689.92 KB JS / 200.51 KB gzip**, existing chunk-size advisory). The installed QA profile opened its synthetic four-message Chat successfully, but had no eligible second conversation and disabled Add pane; the new refresh-through-detach path therefore remains unaccepted. Existing installed draft-return acceptance remains valid.
- VUWE-R023 remains Partial, with request/cancellation preservation also open. The owner's database was not used. Exact-source CI for this follow-up commit is pending after push.


## 2026-12-20 - installed VUWE-R023 existing-tab latest-history refresh accepted

- Used two synthetic saved Chats in the isolated installed profile. Detached `R023 acceptance required`, held an unsaved draft in that window, then appended and saved a synthetic user/assistant pair through the already-open canonical Chat in the main window. Dock returned the exact draft and refreshed the existing tab from 4/4 to 6/6 messages, including the new saved message; detached window closed, and no UI alerts appeared.
- Read-only QA SQLite check: 6 canonical messages, integrity `ok`, no FK violations, no persistent drafts. Screenshot `.local/qa-vuwe-r023-installed-20261220/existing-tab-refresh-dock.png` is local and ignored. Owner database was not used.
- Installed-package latest-history refresh is accepted. In-flight/cancelled request-state transfer remains open, so VUWE-R023 remains Partial.


## 2026-12-20 - installed detached request routing follow-up

- In the same isolated installed profile, ran a local synthetic request from a detached conversation. The user/assistant pair was stored under that detached conversation's canonical ID; the unrelated main Chat's SQLite history remained unchanged. After explicit Save, docking restored the target tab and preserved its draft. The package still blocks docking while local messages are unsaved.
- This is request-origin routing evidence, not acceptance of cancellation or moving an in-flight request. VUWE-R023 remains Partial. SQLite integrity remained `ok`, with no FK violations or persistent drafts.


## 2026-12-20 - installed VUWE-R023 conflicting composer drafts

- Added conflict handling: when the existing canonical tab and a detached view both contain different nonempty drafts, docking creates another view of the same canonical Chat instead of replacing either composer. Focused helper regression and full frontend suite passed **4/4** and **296/296**; TypeScript/Vite passed.
- Rebuilt the isolated NSIS package (**118.40 MiB**) from this working source, reinstalled to the QA-only path, and used its real Tauri UI. With different synthetic drafts in the original Chat tab and detached split view, docking produced a second tab; switching proved the exact original draft and exact detached draft were independently retained. Read-only SQLite showed one canonical record for both views, 4 saved messages, integrity `ok`, no FK violations, 0 persistent drafts. Screenshot `.local/qa-vuwe-r023-installed-20261220/conflicting-drafts-two-tabs.png` is local and ignored.
- Active-request and cancellation transfer remain open; R023 remains Partial. Source commit `6309ef6`; exact-source Windows CI run `50597294614` is in progress.

## 2026-12-20 - current master checkpoint reconciliation

- Refreshed current master/release checkpoints to pushed HEAD `74c4a0431d6edaff980a6313f4f9b413ca70cc2a`. Exact-HEAD CI `50597385188` and source implementation CI `50597294614` were both in progress at the time of this reconciliation; prior success `50595925756` applies only to `040bfc4`.
- Recounted the 93 VUWE status cells directly: **27 Accepted, 6 Partial, 60 Not accepted**. Corrected the stale table footer that said 5 Partial / 61 Not accepted; no requirement status changed.
- CHAT remains 11/16 accepted, 4 partial, 1 pending; VUAE remains 73/77 accepted, 4 partial. Release remains NOT READY. Native selected-frame Vision remains an outstanding user-interaction and implementation acceptance gate.
- Documentation-only reconciliation; application source and acceptance evidence were not changed.

## 2026-12-20 - protected local AI derived-data slice

- Implemented unlocked-only protected-folder local analysis and auto-title. Canonical message content is decrypted in memory for loopback Ollama; suggestion, summary-version and conversation metadata/title writes use the existing folder-key encryption. Locked calls return HTTP 423 before model requests.
- Regression: protected API analysis, summary acceptance and title update with a mocked loopback model, ciphertext checks and lock denial. The full `scripts/test-all.ps1` passed **548 backend tests**, **296 frontend tests**, TypeScript and Vite (690.41 KB JS / 200.61 KB gzip; existing chunk advisory). `scripts/test-desktop.ps1` passed profile isolation, Rust **28/28**, Cargo check and runtime/security **4/4**.
- No live local-model or Web/native UI acceptance was claimed. CHAT-M remains Partial; cross-scope move/delete/migration, restart and installed-package acceptance are outstanding.

## 2026-12-20 - isolated native Vision Vite watcher fix

- Reproduced a real isolated QA launch failure: Vite terminated with `EBUSY` while watching a locked WebView2 `Cookies` database under `web/.local`, leaving the Tauri window on `ERR_CONNECTION_REFUSED`.
- Added `**/.local/**` to Vite's ignored watch paths. With the existing installed WebView profiles still open, Vite remained listening on `127.0.0.1:5173`, returned HTTP 200 and the Vaikunth page; the Vite error log stayed empty. The fresh isolated native window then loaded and the Setup → Vision → Screen route opened the Windows Capture Picker.
- Frontend **296/296** passed; TypeScript and Vite production build passed (690.41 KB JS / 200.61 KB gzip; existing chunk advisory). Native frame selection/analysis has not yet been observed; CHAT-L remains Partial.

## 2026-12-20 - real local protected Chat model exercise

- Used the isolated local Ollama endpoint and synthetic protected Chat data with `qwen2.5:0.5b-instruct` (no cloud call). Protected auto-title returned HTTP 200, stored title metadata remained encrypted, a locked analysis request returned HTTP 423, and SQLite integrity was `ok`.
- The same small model's structured analysis response failed validation; the API returned HTTP 502 without saving a suggestion. Evidence is sanitized in ignored `.local/qa-chatm-protected-local-title-20261220/result.json`; the failed structured-analysis attempt used a separate disposable profile and left only synthetic QA data there.
- This is an API/model exercise, not installed UI acceptance or broad model-quality qualification. CHAT-M remains Partial for protected scope migration/deletion, full derived-data review, restart and installed-package gates. Whole-database encryption is not claimed.

## 2026-12-20 - constrain protected Chat analysis output to schema

- The first real Qwen 0.5B analysis used Ollama JSON mode and returned an incomplete object, correctly rejected with HTTP 502. Changed the local analysis request to send `ChatAnalysis.model_json_schema()` as Ollama's structured-output format. The exact schema is asserted in backend regression coverage.
- Repeated the complete protected local API path in a fresh synthetic profile. Analysis returned 200 and validated; its suggestion was encrypted at rest; summary acceptance returned 200; auto-title returned 200; locked analysis returned 423; SQLite integrity was `ok`. Evidence: ignored `.local/qa-chatm-protected-schema-20261220/result.json`. The focused analysis and protected-folder regressions passed **2/2**.
- This verifies one small local model and synthetic scenario only. `scripts/test-all.ps1` then passed **548 backend** and **296 frontend** tests, TypeScript and Vite production build (690.41 KB JS / 200.61 KB gzip; existing advisory). `scripts/test-desktop.ps1` passed desktop profile isolation, Rust **28/28**, Cargo check, and runtime/security **4/4**. Exact-source Windows CI is still required after push. CHAT-M remains Partial for protected scope migration/deletion, complete derived-data review, restart and installed-package gates.

## 2026-12-20 - owner-confirmed native Vision source selection and cleanup

- In the isolated current-source Tauri window, the owner selected the synthetic Notepad window in the Windows Capture Picker, confirmed the frame preview appeared, and confirmed that local Vision analysis identified the synthetic Notepad text. After Stop, the owner confirmed Vision showed off and the preview was cleared.
- This closes the native selected-window Vision workflow for CHAT-L's current-source phase scope. The required Computer Use `node_repl` runtime was unavailable, so no independent screenshot was captured; the acceptance record is explicitly owner-confirmed. This was not installed-package acceptance. CHAT-L is accepted; CHAT-O/P release checks remain open.

## 2026-12-20 - inherited protected-folder lock refusal

- Fixed `/folders/{id}/lock` so an inherited child folder returns HTTP 409 with guidance to lock the key-owning ancestor, rather than reporting a false success while leaving the actual key unlocked. Added a regression that checks refusal, ancestor still unlocked, and ancestor lock propagation.
- Focused regression passed **1/1**. Full `scripts/test-all.ps1` passed **548 backend / 296 frontend**, TypeScript and Vite (690.41 KB JS / 200.61 KB gzip; existing advisory). `scripts/test-desktop.ps1` passed profile isolation, Rust **28/28**, Cargo check and runtime/security **4/4**.
- This corrects one API security-state inconsistency but does not complete CHAT-M. Cross-key migration is still securely rejected; protected deletion, full derived-data review, restart and installed-package acceptance remain open.

## 2026-12-20 - protected-folder deletion key-cache cleanup

- Deleting an empty protected folder now evicts its unlocked key from process memory after the folder/key-wrapper deletion commits. Inherited child deletion does not evict an ancestor's key.
- Focused protected-folder lock/deletion tests passed **2/2**. Full `scripts/test-all.ps1` passed **549 backend / 296 frontend**, TypeScript and Vite (**690.41 KB JS / 200.61 KB gzip**, existing advisory). `scripts/test-desktop.ps1` passed profile isolation, Rust **28/28**, Cargo check and runtime/security **4/4**.
- CHAT-M stays partial: protected content migration, non-empty protected-scope deletion, derived-data review and installed/restart acceptance remain open.

## 2026-12-20 - inherited private metadata search acceptance

- Added a regression for a chat in a child folder inheriting its parent key. It checks encrypted/redacted title and tags, exclusion from message/info/folder FTS, safe search-index rebuild, locked library hiding, and exact metadata recovery after unlocking the ancestor.
- Focused regression passed **1/1**. Full `scripts/test-all.ps1` passed **550 backend / 296 frontend**, TypeScript and Vite (**690.41 KB JS / 200.61 KB gzip**, existing advisory). `scripts/test-desktop.ps1` passed profile isolation, Rust **28/28**, Cargo check and runtime/security **4/4**.
- This adds inherited-scope acceptance evidence; it does not implement protected-content migration or close CHAT-M/CHAT-P.
