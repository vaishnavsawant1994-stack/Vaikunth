# Blockers and risks

| ID | Risk / blocker | Scope | Status | Mitigation / next action |
|---|---|---|---|---|
| B-01 | New changes require a fresh exact-source Windows CI result | All release work | OPEN - CI running | Current pushed HEAD `bc104e94c20ce404df829ba2d24cccd5167015f8`; exact-HEAD CI run `50599352433` is in progress. Prior source implementation commit `6309ef6c83a2727de815d29d1cc53dc0d890775e` passed run `50597294614`. Local frontend suite 296/296, detached-chat tests 4/4, and TypeScript/Vite build pass. Update this row after exact-head CI completes.
| B-02 | Native Windows selected-frame Vision requires owner selection and local-result verification | CHAT-L | OPEN - owner interaction/evidence | Fixed the Vite watcher crash on locked `web/.local` WebView2 databases. The fresh isolated Tauri UI is loaded at Setup ? Vision ? Screen and the system Capture Picker is open. Await selection of the synthetic Notepad window and verify the temporary frame/local analysis; do not claim completion before that result.
| B-03 | Installer upgrade/reinstall lifecycle remains open after CHAT-J phase acceptance | CHAT-O/P | OPEN - release acceptance | CHAT-J consolidated attachment scope is accepted. Use isolated install/data locations and checksummed synthetic records to verify upgrade, reinstall, uninstall and preservation without touching owner registrations.
| B-04 | VUAE-09 is named but has no item-level requirements in the checked-in register | VUAE | OPEN - scope/traceability | Define minimal approved connected-service acceptance; require explicit provider credentials, scopes and consent. Keep inert references non-executable.
| B-05 | Supplied 11/48 aggregate is not reproducible from checked-in package-level statuses | Overall | OPEN - bookkeeping | Maintain separate phase and item counts; add package-acceptance records before publishing aggregate.
| B-06 | Installer upgrade/reinstall and data-preservation acceptance is incomplete | CHAT-O/P | OPEN - release | Use isolated install/data locations and checksummed synthetic DB fixtures; preserve current owner installation registration.
| B-07 | Physical user interaction may be required for OS picker/device/toast acceptance | CHAT-L, VUAE, CHAT-O | OPEN - external interaction | Continue software work; ask only for the specific interaction and use synthetic sources.
| B-08 | Historical project summaries are stale | Project | OPEN - documentation | Add dated current-state summary and keep historical checkpoint intact.
| B-09 | Entire SQLite profile is not encrypted; some extracted Knowledge is ordinary local data | CHAT-M/security | Known limitation | Match actual approved threat model; do not claim full-profile encryption; preserve protected-folder and backup encryption guarantees.
| B-10 | Floating Chat transfer is only partially accepted | VUWE-R023 | OPEN - installed-package acceptance | Current-source Web and Tauri grouped-tab, split and detached-window draft transfer passed. The new native window retained the exact draft and saved history, and the isolated DB passed integrity/FK checks after cleanup. Installed-package detached-to-main draft return and existing-tab latest-history refresh passed (4/4 to 6/6, exact draft retained). In-flight/cancelled request-state transfer remains open; keep R023 Partial. |

| B-11 | Detached-window request/cancellation state has not been accepted across dock/undock transfer | VUWE-R023 / CHAT-E | OPEN - acceptance | Draft and saved-history round trips now pass in the installed package. Add and verify explicit behavior for an in-flight request and cancellation before accepting the full reconstructed R023 row.

No risk justifies bypassing permissions, owner data isolation or explicit cloud consent. A blocked hardware or service test does not stop independent software work.


## Current execution environment - 2026-12-20 (refreshed)

- The original artifact/three-registration safety issue is addressed for an isolated local QA build by using a unique product identifier, Start Menu folder and separate app data/WebView/backend paths. Existing registrations were preserved. This does not validate installer upgrade/reinstall or uninstall preservation.
- Current pushed HEAD is `bc104e94c20ce404df829ba2d24cccd5167015f8`; exact-HEAD run `50599352433` is in progress. Earlier source run `50597294614` for `6309ef6` passed; prior run `50595925756` applies to `040bfc4`, not current source.
- CHAT-J consolidated phase-specific acceptance is recorded as accepted; installer lifecycle remains in CHAT-O/P and broader project security remains in CHAT-M. Native Windows Vision is still unaccepted. The isolated picker closed without returning a frame; the source-selection/runtime lifecycle needs diagnosis.
