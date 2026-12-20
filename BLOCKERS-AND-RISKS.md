# Blockers and risks

| ID | Risk / blocker | Scope | Status | Mitigation / next action |
|---|---|---|---|---|
| B-01 | Exact-source Windows CI for latest source `2b6e62b` is in progress | All release work | OPEN - CI | Run `50581088807` is running. Parent `91526ef64f06b076bdad8835a694d02d9185dc92` passed `50579729377` and produced an unsigned development installer.
| B-02 | Native Windows Graphics Capture picker disappeared without returning a result | CHAT-L | OPEN - picker lifecycle/evidence | Isolated native UI remained pending after the picker window disappeared; no frame was produced. Inspect picker async state, thread/dispatcher, cancellation and IPC with a focused diagnostic before repeating.
| B-03 | Installer upgrade/reinstall lifecycle remains open after CHAT-J phase acceptance | CHAT-O/P | OPEN - release acceptance | CHAT-J consolidated attachment scope is accepted. Use isolated install/data locations and checksummed synthetic records to verify upgrade, reinstall, uninstall and preservation without touching owner registrations.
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
- The latest source at this checkpoint is `2b6e62b3765aa61f22b2cfa0b8e43a93884078d7`; exact-source Windows CI run `50581088807` was in progress at last check. Parent `91526ef64f06b076bdad8835a694d02d9185dc92` passed `50579729377`.
- CHAT-J consolidated phase-specific acceptance is recorded as accepted; installer lifecycle remains in CHAT-O/P and broader project security remains in CHAT-M. Native Windows Vision is still unaccepted. The isolated picker closed without returning a frame; the source-selection/runtime lifecycle needs diagnosis.
