# Blockers and risks

| ID | Risk / blocker | Scope | Status | Mitigation / next action |
|---|---|---|---|---|
| B-01 | Exact-source Windows CI for source `0924cb6` passed; unsigned artifact generated | All release work | OPEN | Run `50564819414` passed; artifact digest is `sha256:30eb99ff5df63d46a6e8a18cbf881e4186ae6cfdcb996992930ffd8d6521b803`. Future candidate commits need their own exact-source run.
| B-02 | Native Windows Graphics Capture picker has not yielded an observed frame and local result | CHAT-L | OPEN - interaction/evidence | Use isolated Tauri profile and synthetic window; inspect picker owner/thread/permissions/IPC if failure recurs.
| B-03 | Installed protected MP3/MP4 workflow remains an explicit CHAT-J gate | CHAT-J | OPEN - acceptance | Exact-source artifact is downloaded and hash-verified. Resolve safe side-by-side installation without overwriting existing registrations, then verify local/transient/encrypted lifecycle.
| B-04 | VUAE-09 is named but has no item-level requirements in the checked-in register | VUAE | OPEN - scope/traceability | Define minimal approved connected-service acceptance; require explicit provider credentials, scopes and consent. Keep inert references non-executable.
| B-05 | Supplied 11/48 aggregate is not reproducible from checked-in package-level statuses | Overall | OPEN - bookkeeping | Maintain separate phase and item counts; add package-acceptance records before publishing aggregate.
| B-06 | Installer upgrade/reinstall and data-preservation acceptance is incomplete | CHAT-O/P | OPEN - release | Use isolated install/data locations and checksummed synthetic DB fixtures; preserve current owner installation registration.
| B-07 | Physical user interaction may be required for OS picker/device/toast acceptance | CHAT-L, VUAE, CHAT-O | OPEN - external interaction | Continue software work; ask only for the specific interaction and use synthetic sources.
| B-08 | Historical project summaries are stale | Project | OPEN - documentation | Add dated current-state summary and keep historical checkpoint intact.
| B-09 | Entire SQLite profile is not encrypted; some extracted Knowledge is ordinary local data | CHAT-M/security | Known limitation | Match actual approved threat model; do not claim full-profile encryption; preserve protected-folder and backup encryption guarantees.
| B-10 | Floating Chat to tab transfer does not yet have successful UI acceptance | VUWE-R023 | OPEN - runtime behavior | Unit tests and exact-source CI pass, but disposable-browser clicks did not produce the split pane. Diagnose actual handler/state routing, then verify draft/settings/identity preservation in Web and Native.

No risk justifies bypassing permissions, owner data isolation or explicit cloud consent. A blocked hardware or service test does not stop independent software work.


## Current execution environment - 2026-12-20

- The exact-source installer artifact is available and hash-verified. Three existing Vaikunth per-user uninstall registrations are present, and an IDE-open CHAT-I installation must be preserved. A new install must not overwrite their registrations or shared Start Menu shortcuts. No safe side-by-side NSIS path has yet been established; use an isolated Windows user/profile or another verified non-colliding package workflow before installed acceptance. Continue Web/native development while this gate is addressed.
- Source `0924cb60ef40579edb6015e5584b6f6746ea373c` passed exact-source Windows CI run `50564819414`; it produced an unsigned development installer artifact. This improves build evidence but does not clear B-03, B-06 or release qualification.
