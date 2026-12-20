# Blockers and risks

| ID | Risk / blocker | Scope | Status | Mitigation / next action |
|---|---|---|---|---|
| B-01 | Exact-source Windows CI for source `0924cb6` passed; unsigned artifact generated | All release work | OPEN | Run `50564819414` passed; artifact digest is `sha256:30eb99ff5df63d46a6e8a18cbf881e4186ae6cfdcb996992930ffd8d6521b803`. Future candidate commits need their own exact-source run.
| B-02 | Native Windows Graphics Capture picker has not yielded an observed frame and local result | CHAT-L | OPEN - interaction/evidence | Use isolated Tauri profile and synthetic window; inspect picker owner/thread/permissions/IPC if failure recurs.
| B-03 | Broader CHAT-J media and installer lifecycle remains open | CHAT-J/O | OPEN - remaining acceptance | A side-by-side local QA package passed protected MP3/MP4 encrypted upload, local transcription path, transient/no-cloud checks, MP3 hash round-trip, 423 lock denial and cleanup. Wider formats, OCR/playback, archive/restore, exact CI artifact install/upgrade and Tiny accuracy remain open.
| B-04 | VUAE-09 is named but has no item-level requirements in the checked-in register | VUAE | OPEN - scope/traceability | Define minimal approved connected-service acceptance; require explicit provider credentials, scopes and consent. Keep inert references non-executable.
| B-05 | Supplied 11/48 aggregate is not reproducible from checked-in package-level statuses | Overall | OPEN - bookkeeping | Maintain separate phase and item counts; add package-acceptance records before publishing aggregate.
| B-06 | Installer upgrade/reinstall and data-preservation acceptance is incomplete | CHAT-O/P | OPEN - release | Use isolated install/data locations and checksummed synthetic DB fixtures; preserve current owner installation registration.
| B-07 | Physical user interaction may be required for OS picker/device/toast acceptance | CHAT-L, VUAE, CHAT-O | OPEN - external interaction | Continue software work; ask only for the specific interaction and use synthetic sources.
| B-08 | Historical project summaries are stale | Project | OPEN - documentation | Add dated current-state summary and keep historical checkpoint intact.
| B-09 | Entire SQLite profile is not encrypted; some extracted Knowledge is ordinary local data | CHAT-M/security | Known limitation | Match actual approved threat model; do not claim full-profile encryption; preserve protected-folder and backup encryption guarantees.
| B-10 | Floating Chat transfer is only partially accepted | VUWE-R023 | OPEN - runtime/package acceptance | Current-source Web and Tauri grouped-tab transfers and Web split routes passed with draft/history retention. Native detached-window transfer and installed-package routes remain open; keep R023 Partial. |

No risk justifies bypassing permissions, owner data isolation or explicit cloud consent. A blocked hardware or service test does not stop independent software work.


## Current execution environment - 2026-12-20 (refreshed)

- The original artifact/three-registration safety issue is addressed for an isolated local QA build by using a unique product identifier, Start Menu folder and separate app data/WebView/backend paths. Existing registrations were preserved. This does not validate installer upgrade/reinstall or uninstall preservation.
- The latest source at this checkpoint is `91526ef64f06b076bdad8835a694d02d9185dc92`; exact-source Windows CI run `50579729377` passed, including the unsigned installer artifact. Its parent `0a664bd373e4935589c52ce1d774628c50701764` passed run `50579079257`.
- CHAT-J consolidated phase-specific acceptance is recorded as accepted; installer lifecycle and broader project security remain in CHAT-O/P and CHAT-M. Native Windows Vision is still unaccepted. The system picker is now open in the isolated profile and awaits the owner selecting the synthetic Notepad window; no frame has yet been captured or analyzed.
