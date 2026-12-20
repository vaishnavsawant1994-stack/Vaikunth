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
| B-10 | Floating Chat to tab transfer does not yet have successful UI acceptance | VUWE-R023 | OPEN - runtime behavior | Unit tests and exact-source CI pass, but disposable-browser clicks did not produce the split pane. Diagnose actual handler/state routing, then verify draft/settings/identity preservation in Web and Native.

No risk justifies bypassing permissions, owner data isolation or explicit cloud consent. A blocked hardware or service test does not stop independent software work.


## Current execution environment - 2026-12-20 (refreshed)

- The original artifact/three-registration safety issue is addressed for an isolated local QA build by using a unique product identifier, Start Menu folder and separate app data/WebView/backend paths. Existing registrations were preserved. This does not validate installer upgrade/reinstall or uninstall preservation.
- The latest documentation source is `692055eb929242ced9e3dd4238c6a45a4d0287db`; exact-source CI run `50571728018` was in progress at last check. Prior run `50570421369` passed for `b2a22e7415f7ce9bbeb31a62682c4931368decaa`.
- CHAT-J installed protected media path has partial functional evidence; native Windows Vision picker is still unobserved. The computer-use skill is installed but its required `node_repl`/`sky` tool is unavailable in this session; do not bypass this with terminal-based Windows UI automation.
