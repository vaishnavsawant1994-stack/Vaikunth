# 2026-12-14 WM-11 virtual workspace state foundation

- Added a versioned local virtual-workspace registry model with bounded create, rename, icon/color, link-to-existing-project-ID, switch, archive/unarchive, remove, session-save and layout-configuration duplication operations. The model validates registry shape and limits, prevents removal/archiving of the final available workspace, keeps project/chat/tab references canonical, and duplicates layout topology without copying conversation, project, task, tab-group or detached-window identities.
- Workspace session save uses the existing validated reference-only layout serializer and strips Temporary Chat panel references. Registry persistence rejects unknown fields, malformed IDs/groups, unavailable colors/icons, archived active workspaces, excess records and oversized serialization; blocked localStorage falls back safely. This is a data/model foundation only: it is not wired into the live workspace switcher, Chat tab ownership, project lookup, detached-window lifecycle or restart restoration. It does not close WM-11.
- `web/npm test` passed **164/164**; `web/npm run build` passed TypeScript and Vite (**559.27 KB JS / 164.52 KB gzip**, existing >500 KB warning).
- No WM-11 acceptance requirement has passed. The reconstructed register remains authoritative and unchanged: VUWE-R047-R050 are Not accepted. VUWE remains **0/93 accepted**, and v0.8 remains unqualified.

# 2026-12-14 WM-10 live browser follow-up

- Isolated browser profile `.local/qa-wm10-20261214` was served on API port 8137 and Vite port 5175 because port 8000 was already occupied; the existing listener was left untouched. Playwright opened the actual Vaikunth UI and opened Files, Tasks, Memory, and Knowledge beside Chat. The snapshots showed the real Managed local files controls, task record form, Memory library/privacy controls, and Knowledge library/import form. A five-panel live composition rendered. No model prompt was sent and no user data was created.
- The first click exposed the strict layout validator rejecting the UI-only `page` field. The live-panel projection now passes only the serializable `{id,kind}` reference into the canonical layout tree. After this fix, the same four panel additions succeeded; Playwright reported zero browser console errors. Screenshot: `.local/qa-wm10-20261214/wm10-hybrid-panels.png` (ignored local evidence). Isolated Vaikunth browser/backend processes were stopped with the project stop script.
- After the boundary fix, `web/npm test` passed **160/160**, and `web/npm run build` passed TypeScript/Vite (**559.27 KB JS / 164.52 KB gzip**, existing >500 KB warning). The preceding full `scripts/test-all.ps1` run passed **408 backend / 160 frontend** and build before the one-line correction. `scripts/test-desktop.ps1` passed **Rust 14/14**, Cargo check and runtime/security **3/3**; Rust code was unchanged by the correction.
- WM-10 remains partial: only four of the requested support kinds are wired; Activity, Notes and Control Centre, scoped project/folder combinations and native desktop interaction are still open. Browser smoke testing did not exercise data authorization, panel close confirmation, persistence or model workflows. VUWE-R043-R046 remain Not accepted; VUWE remains **0/93 accepted** and v0.8 remains unqualified.

# 2026-12-14 WM-10 hybrid workspace implementation slice

- Added live workspace controls to open the existing Files, Tasks, Memory, and Knowledge module pages alongside the primary Chat and secondary Chat panes. The panels reuse `EverydayPage` and its existing local APIs/components; this slice adds no duplicate record store or mock module content. Panel references have stable per-open IDs and remain mounted when recursive layout order changes. Closing a panel explicitly warns that transient form fields will be discarded.
- The mixed Chat/module panel set participates in the existing validated recursive grid. Chat pane capacity accounts for supporting panels and the workspace enforces the existing nine-panel limit. Narrow layouts retain a vertical-scroll fallback.
- `web/npm test` passed **160/160**; `web/npm run build` passed TypeScript and Vite (**559.14 KB JS / 164.48 KB gzip**, existing >500 KB warning). `git diff --check` passed. No backend or Rust source changed in this slice.
- This is source/build evidence only. Actual browser/native interaction for each module, repeated add/close/reorder state checks, project/folder authorization when co-located, and representative composition acceptance have not been performed. WM-10 remains partial and VUWE-R043-R046 remain Not accepted. Activity, Notes, and Control Centre are not yet exposed as live hybrid panels. VUWE remains **0/93 accepted**; v0.8 remains unqualified.

# 2026-12-14 WM-11 virtual workspace live switching slice

- Connected the validated virtual-workspace registry to the Chat workspace with create, rename, archive, duplicate-layout setup and a workspace selector. Each workspace retains its own in-memory set of Chat tabs; switching transfers eligible tab IDs, tab-group membership and validated layout references to the reference-only registry, then restores that workspace's in-process tabs/groups. Switching is guarded while a request, queue item, split pane, recording or save is active; open module panels require confirmation before closing. Eligible tabs now carry a workspace ID through the existing opt-in tab-restoration store; a fresh-page synthetic API acceptance restored canonical saved-chat references into their respective workspace maps. Temporary Chat remains filtered by the existing restoration policy.
- A disposable real-browser run verified in-session tab separation and return. A separate fresh-page simulation preloaded the opted-in reference records and used synthetic chat API responses; it restored one canonical chat in each of two workspaces, switched between them, and returned to the original chat with zero console errors. No backend records were created. This verifies browser startup restoration logic with fixtures, not an actual process restart or a packaged/native restart. Tab-group restoration reads the registry refs but has not been browser-tested. Module panels are intentionally omitted until their scope can be revalidated. Chat split topology reapplies on switch when its saved canonical conversations are present in that workspace; stale Chat references are dropped. A synthetic browser acceptance restored a primary and split Chat pane and omitted a Files pane, with zero console errors. Duplicated layout templates without canonical conversations still do not create blank panes. Project linking/scoping, native UI and concurrent-request workspace switching remain open.
- `scripts/test-all.ps1` passed **408 backend / 170 frontend** on the current source; TypeScript and Vite passed (**577.77 KB JS / 169.96 KB gzip**, existing >500 KB chunk warning); `git diff --check` passed. `scripts/test-desktop.ps1` was not rerun because no Rust/native source changed. Windows CI run **49230924866** passed for preceding commit `b0f653d7645fb7ccf61c62b1c1232448cec89b7c`, including the Windows installer; it does not include this layout-reconciliation slice.
- WM-11 is **Partial**, not complete. VUWE-R047-R050 remain Not accepted pending project scope, restart restoration, native and full lifecycle acceptance. VUWE remains **0/93 accepted**, and v0.8 remains unqualified.
# Vaikunth Unified Workspace Engine (VUWE)

# 2026-12-14 WM-08 native Mini Vaikunth routing and lifecycle follow-up

- Native UI Automation fallback was used because the available computer-use package remains unavailable. On an isolated Tauri development profile, the main window opened Mini Vaikunth, and UI Automation verified its actual compact UI, local-model selector/status, conversation area, composer, opt-in autosave checkbox, Dictate/Send controls, and window actions. The window closed and reopened in the same process; saved compact geometry was applied. A sanitized native screenshot is in `.local/qa-mini-native-20261214/mini-native-window-accepted.png` and is intentionally untracked.
- The initial native window showed a blank WebView. Source/runtime investigation found that Mini window creation ran synchronously from a Tauri command. The command is now async; the window uses the trusted `App("index.html")` URL and the frontend selects Mini by the native window label (the browser query route remains supported). A second native run loaded the actual Mini interface. The Tauri dev and build scripts no longer bypass PowerShell execution policy.
- Verification on this source: `scripts/test-all.ps1` passed **408 backend tests** and **159 frontend tests**, TypeScript and Vite passed (557.66 KB JS / 164.16 KB gzip; existing >500 KB warning). `scripts/test-desktop.ps1` passed Rust **14/14**, Cargo check, and desktop runtime/security **3/3**. Native window launch, interface visibility, close/reopen, and isolated geometry restoration were observed. No local inference or dictation request was made because free RAM measured **1.32 GiB**, below the project's 2 GiB reserve.
- This does **not** accept VUWE-R035 through R038: local inference/message response, voice/microphone, reliable always-on-top persistence, shortcut interaction, full restart geometry/preferences, and packaged-installer acceptance remain unverified. WM-08 remains partial; VUWE remains 0/93 accepted; CHAT-P/VUWE v0.8 remains unqualified.
- GitHub Windows Desktop CI Run 436 (49214229620) passed for commit `1c647aa277da9d55b731551c8ca606ee1f88a757`, including the configured tests, Windows installer build, checksum generation, and artifact upload. The unsigned artifact is `vaikunth-windows-unsigned` (118,036,788 bytes; artifact ZIP SHA-256 `7c0db690d6f389f9c08ecc7b7dff2c249970fbba72e936129c8e0b78b2d52644`). This validates CI packaging, not installation/upgrade acceptance.

# 2026-12-14 WM-09 monitor geometry audit

- Native window restoration already selects a saved monitor when available, falls back to the primary/first available monitor, clamps off-screen geometry, and accounts for native frame size. Rust unit tests cover negative monitor coordinates, off-screen recovery, an undersized monitor, empty bounds, primary-display fallback, and selection among synthetic monitors.
- This laptop currently exposes one logical display (`\\.\DISPLAY1`, 1536x864 at 125% UI scale); no second physical monitor is attached. The geometry test suite passed as part of `scripts/test-desktop.ps1` (Rust 14/14). Actual cross-monitor movement, disconnected-monitor recovery, and mixed-DPI physical acceptance were not exercised. WM-09 is partial and VUWE-R039/R040 remain Not accepted.
# 2026-12-14 WM-07 live browser docking acceptance

- Added dockWorkspacePanel to transfer an existing identity-preserving panel into a tab group or split it before/after a selected group (left/right/top/bottom through horizontal/vertical axis). Operations work on validated immutable state and reject invalid destinations/duplicate node identities without corrupting the original layout.
- Added the live �Dock beside� control for a floating secondary Chat pane. Users select an open destination and left/right/top/bottom placement; the same keyed pane remains mounted while the workspace changes between column and row layouts. Added a reconciler that preserves active order and appends newly opened panels. This is a Chat-specific docking path, not yet universal panel docking.

# 2026-12-14 Current execution checkpoint - WM-05/WM-06

- WM-05 is partially implemented in the actual Chat workspace: secondary panes can float, move by pointer or keyboard, resize, minimize, maximize, raise, dock back, and restore eligible geometry after browser reload/process restart. Browser acceptance and abe3e1b Windows CI run 49198532998 passed. This remains an in-page browser overlay; multiple floating panes and native floating-window acceptance are open.
- WM-06 is partially implemented, not accepted: a Tauri command validates a saved, non-temporary, unscoped conversation against the authenticated existing loopback backend, focuses an existing window for the same chat ID, caps detached windows at eight, and opens a second WebView using the same packaged frontend/backend. A restricted detached-chat-* capability is added. Frontend/backend regression and Rust tests compile this path, but a real detached Tauri window has not been launched or interacted with; close/reopen, event synchronization, geometry, docking, cross-monitor and packaged acceptance remain open.
- Latest detached-window source verification before WM-07 model changes: scripts/test-all.ps1 passed 407 backend / 148 frontend tests; desktop checks passed Rust 11/11, Cargo check and runtime/security 3/3. WM-07 model changes separately pass the latest 407 backend / 151 frontend, TypeScript and Vite build (533.01 KB JS / 157.95 KB gzip; existing chunk-size warning). scripts/test-desktop.ps1 passed Rust 11/11, Cargo check and desktop runtime/security 3/3. git diff --check passed. These are source/build checks and do not constitute native-window UI acceptance.
- CI is green through abe3e1b (49198532998). The detached-window source and capability changes are committed as `2515773`; Windows CI run `49200596746` is in progress. Native UI automation is unavailable in this execution: the previously documented @oai/sky package/RPC is not installed/trusted, and the documented computer-use skill disallows switching to PowerShell UI Automation in the same active computer-use task. Do not claim native detached-window acceptance.
- VUWE remains 0/93 accepted; WM-05 through WM-07 remain partial, WM-08 through WM-09 are partial and WM-10 through WM-20 remain pending, and the combined Advanced Chat/VUWE release remains unqualified at v0.7.0.

# 2026-12-14 WM-04 saved arrangement presets slice

- Added up to 20 device-local named layout presets. A saved preset contains only its name, arrangement kind and bounded divider ratios; it stores no conversation text, titles or IDs. Users can save, apply, rename and delete presets. Invalid records and unavailable browser storage fail closed to an empty preset list.
- Browser acceptance exercised Save layout, switching arrangements, Apply restoring the saved arrangement, Rename and confirmed Delete using the isolated QA profile. Synthetic conversations were used and purged; the saved preset was deleted. The browser/server were stopped after acceptance.
- `web/npm test` passed **144/144**; TypeScript/Vite passed (**526.27 KB JS / 155.63 KB gzip**, existing chunk-size warning). Native preset acceptance is not verified.
- WM-04 remains partial: keyboard Focus Mode shortcut, explicit maximize/reset and workspace-wide restart integration remain. VUWE remains **0/93 accepted** and v0.8 remains unqualified.

# 2026-12-14 WM-03 minimum-size and 1–9 layout model slice

- Recursive tracks now enforce 360px minimum dimensions and the live workspace scrolls on shorter/narrower viewports. This prevents column layouts from shrinking every composer and control to unusable widths; hidden/offscreen panes remain open and can still be focused.
- Added regression coverage for all four arrangements with every pane count from 1 through 9. `web/npm test` passed **142/142**; TypeScript/Vite passed (**523.64 KB JS / 154.89 KB gzip**, existing chunk-size warning). Browser acceptance remains limited to the prior three-pane scenarios; nine-pane live UI and native display acceptance have not yet been performed.
- WM-03 remains partial: named presets, actual browser/native 4–9 pane interaction, keyboard pane switching, resource profiling and independent-state acceptance remain. VUWE stays **0/93 accepted**; v0.8 is unqualified.

# 2026-12-14 WM-04 Focus Mode slice

- Focus pane now expands a selected secondary Chat pane across the full desktop grid, hides surrounding panels without closing them, and restores the previous recursive placement when “Show primary” is selected. This works for desktop as well as compact layouts.
- Browser acceptance used two disposable synthetic saved chats: a split pane expanded to the full 1280x720 content area, its history/settings/composer remained functional, and “Show primary” restored both conversations to their prior tabs and split view. Fixtures were permanently purged; QA processes/browser were stopped.
- `web/npm test` passed **141/141** and TypeScript/Vite passed (**523.58 KB JS / 154.87 KB gzip**, existing chunk-size warning). Native focus acceptance remains unverified.
- WM-04 remains partial: saved custom layout CRUD, named presets, keyboard shortcut, maximize/reset and restoration after restart remain. VUWE remains **0/93 accepted** and v0.8 remains unqualified.

# 2026-12-14 WM-02 recursive live Chat-grid slice

- Integrated `web/src/workspace-grid.ts` into the live Chat pane renderer. The active primary Chat and secondary Chat panes now map to validated recursive layout nodes with balanced, primary-stack, columns and rows arrangements. Split ratios are exposed as bounded accessible range controls, and stable component identity is retained while arrangements change.
- Short-height stacked layouts now keep a 360px minimum per pane and scroll the workspace so message viewports and composers are reachable. Multi-pane primary views suppress the secondary detail-section strip to preserve history space; those sections remain available in the normal single-pane Chat view.
- Browser acceptance with three synthetic saved conversations showed three distinct histories and composers in balanced and columns arrangements. The rows arrangement was verified at a 1036x731 browser viewport; the workspace scrolls vertically, and the first pane's message count/history plus composer are visible. No inference or owner data was used. Native Windows acceptance and live inference per pane remain unverified.
- `scripts/test-all.ps1` passed **407 backend tests**, **141 frontend tests**, pip consistency, TypeScript and Vite. Bundle **523.53 KB JS / 154.81 KB gzip**; the existing >500 KB warning remains. `git diff --check` passed.
- WM-02 remains partial: pointer/keyboard divider manipulation, arbitrary panel move/nesting controls, identity-aware panel selection, native acceptance and broader layouts are outstanding. WM-03 remains partial: browser evidence currently covers three panes only; 4–9 presets, resource profiling and native acceptance remain. VUWE remains **0/93 accepted**; v0.8 remains unqualified.

# 2026-12-14 WM-01 duplicate conversation views

- Added an explicit Duplicate view tab action for saved conversations. The new tab gets its own tab/recovery ID, blank composer and independent local view state while retaining the same canonical conversation ID and saved messages. It resets append/create idempotency keys, never creates another conversation record, and refuses duplication during a queued/running request or unsaved message edits. Temporary or unsaved conversations cannot be duplicated.
- Browser acceptance used one synthetic saved conversation: Duplicate view created a second tab, switching tabs preserved separate composers/drafts, and the isolated backend library contained exactly one conversation row. The synthetic record was permanently purged through the trash/confirmation API flow and QA services/browser were stopped.
- `web/npm test` passed **138/138**; TypeScript and Vite passed (**515.27 KB JS / 151.97 KB gzip**, existing >500 KB warning). No backend code changed in this slice. Native acceptance remains open.
- Windows CI **run 418** is still in progress for the preceding per-tab action-menu commit; it does not cover this duplicate-view change.
- WM-01 remains partial; request/revision edge cases, broader session restoration, native acceptance and other WM packages remain. VUWE remains **0/93 accepted**; v0.8 remains unqualified.

# 2026-12-14 WM-01 per-tab action menus

- Added an accessible per-tab disclosure menu with Pin/Unpin, per-tab group assignment and Close tab actions. Pin and close operations call the shared tab lifecycle helpers; group selection retains canonical tab/conversation identity.
- Headed browser acceptance verified the action menu opens and shows tab-specific actions, and Pin changes to Unpin in the same menu. No synthetic saved conversation was created in this check. Native acceptance is not verified.
- `scripts/test-all.ps1` passed **407 backend tests**, **137 frontend tests**, pip consistency, TypeScript and Vite; latest bundle **513.85 KB JS / 151.51 KB gzip**, existing chunk-size warning. Native acceptance is not verified.
- WM-01 remains partial; broader native acceptance, duplicate-view behavior and full lifecycle acceptance remain. VUWE stays **0/93 accepted** and v0.8 remains unqualified.

# 2026-12-14 WM-01 guarded tab closure

- Added a Close unpinned action that preserves pinned tabs, asks before dropping unsaved content or cancelling active/queued requests, retains eligible recently closed tabs, and selects a surviving tab. Closing an individual pinned tab now explicitly confirms; unsaved content and live/queued request warnings are included in the same confirmation.
- Headed browser acceptance with a synthetic locally saved conversation verified that closing a pinned tab presents a warning and dismissing it leaves the tab open. A second unsaved draft tab prompted on Close unpinned; dismissing preserved the draft and pinned conversation, while accepting closed the unpinned tab and selected the pinned chat. The synthetic conversation was permanently purged through the normal API workflow, and QA services/browser were closed.
- `scripts/test-all.ps1` passed **407 backend tests**, **137 frontend tests**, pip consistency, TypeScript and Vite. Bundle: **513.16 KB JS / 151.37 KB gzip**; the existing >500 KB warning remains. Native acceptance is not verified.
- Windows CI **run 417** passed for guarded tab closure, including its configured tests, native checks and installer generation. It predates duplicate views; CI **run 418** covers per-tab menus and is still running.
- WM-01 remains partial; other open requirements include per-tab context menus, duplicate-view behavior, broader tab lifecycle coverage and native acceptance. **VUWE remains 0/93 accepted; v0.8 remains unqualified.**

# 2026-12-14 WM-01 conversation tab groups

- Added bounded group metadata (name, color and collapsed state), saved-tab assignment/unassignment, group ordering, collapse/expand and close-group controls. Group association is persisted with the existing opt-in tab restoration record. Protected-folder member tabs are excluded from the persisted group metadata to avoid leaking private group names or routing.
- Real browser acceptance used three disposable synthetic conversations: created/renamed groups, assigned tabs, changed group color, reordered groups, collapsed/expanded groups, reloaded after opt-in persistence and confirmed group association/collapse restoration, then closed a group. Collapse hides inactive member tabs while keeping the active tab available. Synthetic records were purged and QA services stopped.
- `scripts/test-all.ps1` passed **407 backend tests**, **136 frontend tests**, pip consistency, TypeScript and Vite. The bundle is **512.24 KB JS / 151.05 KB gzip**; Vite reports the existing >500 KB chunk warning. Native tab-group acceptance is not verified.
- Windows CI **run 416** passed for commit `5e9e94d4c8c5cf8713cd257501913f394c9d6114`, including its configured test/build steps and installer artifact generation. It predates the guarded-close and per-tab-menu commits; those commits are covered by runs 417 and 418 respectively, which are still in progress as of this tracker update.
- This closes only the tab-group behavior slice. Context-menu actions, pinned-tab close protection, duplicate-view behavior and native acceptance remain open. **WM-01 remains partial; VUWE remains 0/93 accepted; v0.8 remains unqualified.**

# 2026-12-14 WM-01 pinned conversation tabs

- Added saved-conversation tab pinning with an explicit Pin/Unpin control. Pinned tabs are grouped before unpinned tabs, drag reorder is constrained within the same group, Temporary Chat cannot be pinned, and “Close others” keeps pinned tabs. The pin bit is included in the existing opt-in tab restoration record and rehydrates on restart.
- Browser acceptance used an isolated QA profile and three synthetic conversations: pin moved the selected tab to the pinned group; Close others retained it and removed the unpinned tab; after enabling eligible-tab restoration and reloading, Vaikunth restored the saved conversation with its tab still pinned. The three synthetic chats were removed through the normal trash-and-confirmed-purge flow and both QA services were stopped.
- Frontend regression: `web/npm test` passed **133/133**. TypeScript and Vite passed; bundle **507.42 KB JS / 149.40 KB gzip**, with the existing >500 KB warning. Native Windows tab interaction and restoration remain unverified.
- The preceding multi-pane commit `344b9175fcbe3298b340a635440abb4a062c18e7` was independently verified by Windows CI run **414**, which completed successfully. CI for this pinning change will be reported only after its own run completes.
- This closes only the pinning behavior slice. Tab groups, context menus, pinned-tab close protection, duplicate-view behavior and native acceptance remain open. **WM-01 remains partial; VUWE remains 0/93 accepted; v0.8 remains unqualified.**

# 2026-12-14 WM-02/WM-03 live Chat multi-pane integration

- Added a visible Chat pane-count control backed by saved conversations already open in tabs, bounded to 1 through 9 total panes. Multi-pane views use responsive grid placement; each secondary pane reuses the existing split Chat component with its own conversation ID, model/context controls, paginated history, composer and request state. Multi-pane restoration is opt-in and compatible with the previous single-split record. Reducing pane count warns when removed panes have unsaved content. Narrow screens can focus one selected pane and keep its composer reachable.
- Disposable browser acceptance used synthetic conversations: a three-pane workspace displayed three distinct histories and composers; two split composers retained separate synthetic drafts; at 600 by 800, one selected split pane remained usable with its composer visible. Screenshots are `output/playwright/vuwe-three-pane.png` and `output/playwright/vuwe-mobile-focused-pane.png`. No inference or owner data was used.
- `scripts/test-all.ps1` passed 407 backend tests, 129 frontend tests, pip consistency, TypeScript and Vite. The latest build emitted 506.77 KB JavaScript (149.24 KB gzip) and the existing chunk-size warning. `scripts/test-desktop.ps1` passed Rust 10/10, Cargo check and desktop runtime/security 3/3.
- This does not accept all 1 through 9 layouts or integrate the recursive layout model. Exact nine-pane rendering, full presets, multiple divider resizing, tab/request transitions, native Windows, resource profiling and restart restoration remain open. WM-02 and WM-03 remain partial; VUWE remains 0/93 accepted and v0.8 remains unqualified.

Updated: 2026-12-14
Repository baseline before this slice: `48811ca3e06f4385b3b4f1bf23e6e60b77927466` (`main`, matched `origin/main`)
Release baseline remains `v0.7.0`; `v0.8.0` is not qualified.

This tracker follows the 20 work packages and 93 acceptance items in the approved VUWE master specification. Existing Vaikunth capabilities are recorded as foundations, not counted as accepted VUWE requirements until the new integrated acceptance gates pass. The original item-by-item register was absent from the repository; VUWE-ACCEPTANCE-REGISTER-RECONSTRUCTED.md records 93 local tracking IDs reconstructed from the approved prompt and explicitly marks all rows Not accepted. It does not claim historical verbatim wording or allocation.

## Current assessment

VUWE acceptance: **0/93 accepted**. This is not a claim that no related functionality exists. Vaikunth already has conversation tabs, a bounded two-chat split pane, independent split drafts/preferences, a request queue, virtualized history, durable recovery, indexed search, local context controls, existing modules, and native Tauri support. Those implementations remain the starting point and must be preserved. They do not yet satisfy the broader VUWE requirements for a reusable multi-panel engine, tab groups, up to nine-pane layouts, floating/detached windows, docking, virtual workspaces, and integrated orchestration.

The recursive layout model is now wired into the live Chat renderer through `web/src/workspace-grid.ts`: primary and secondary panes receive geometry from validated split nodes, with balanced, primary-stack, column and row arrangements plus bounded ratio controls. The implementation still extends the existing Chat workspace and reuses canonical conversation IDs; it does not yet provide a general panel registry, arbitrary drag-to-split, window docking or non-Chat panel integration. Temporary Chat remains excluded from persistent layout state. UI acceptance is limited to the exact browser scenarios recorded above.

## Work package checklist

| Package | Scope | Status | Remaining acceptance |
| --- | --- | --- | --- |
| WM-01 | Advanced tabs and tab groups | Partial foundation | Duplicate-view semantics, broader tab/session edge cases, native tab/group acceptance and remaining interaction-state indicators |
| WM-02 | Flexible split engine | Partial implementation | Recursive live Chat geometry and bounded accessible ratio controls implemented; drag-to-split, keyboard resizing, arbitrary live panel movement, native acceptance and comprehensive layout interactions remain |
| WM-03 | Multi-chat grids | Partial implementation | Model tests cover 1–9 panels in four arrangements and live tracks enforce 360px minimum dimensions; browser accepted 3 panes only; named presets, live 4–9 pane, resource and native acceptance remain |
| WM-04 | Custom layouts and Focus Mode | Partial | Desktop/compact Focus Mode and restore; saved arrangement/ratio preset create/apply/rename/delete implemented. Keyboard Focus Mode shortcut, explicit maximize/reset and workspace-wide restart integration remain |
| WM-05 | Internal floating windows | Partial implementation | Browser floating pane supports move/keyboard move, resize, minimize/maximize, stacking, dock and opt-in geometry restore; native floating windows, simultaneous-pane behavior and expanded interaction acceptance remain |
| WM-06 | Native detached windows | Partial implementation | Saved unscoped chat eligibility, authenticated backend check, same-ID window reuse, eight-window limit, restricted capability and shared runtime routing implemented; actual Tauri window interaction, lifecycle synchronization, close/reopen, geometry, docking, monitor and packaged acceptance remain |
| WM-07 | Universal docking | Partial; Chat browser slice accepted | Validated identity-preserving panel model and live floating-Chat �Dock beside� menu for left/right/top/bottom. Synthetic browser acceptance verified each direction with the same conversation, one loaded message, and an unsaved composer draft retained; drag/drop targets, preview/snap indicators, cross-panel-type destinations, running-request transfer, native docking and packaged acceptance remain |
| WM-08 | Mini Vaikunth | Partial | Native compact assistant lifecycle and privacy-safe interaction |
| WM-09 | Multiple monitors | Partial | Monitor-aware geometry, unplug/reconnect and display acceptance |
| WM-10 | Hybrid workspace | Partial | Seven live module panel kinds are connected; scoped/native acceptance remains |
| WM-11 | Virtual and project workspaces | Partial | Live selector, isolated tab/group sessions and opt-in restore references; available Chat split topology reapplies on workspace switch while unscoped module panels are dropped; project link/scope, duplicate layout application and native acceptance remain |
| WM-12 | Snapshots and recovery | Pending | Versioned snapshot lifecycle, restore validation and crash recovery |
| WM-13 | Control Centre | Partial | Live workspace summary, request identity/origin/model, cancellation and queue removal, plus CPU/RAM/local-runtime metrics; completed-request history, provider/duration and native acceptance remain |
| WM-14 | Cross-chat collaboration | Pending | Explicit source selection, citations, scope boundaries and acceptance |
| WM-15 | Master Chat | Pending | Supervised orchestration, bounded delegation and review controls |
| WM-16 | Resource management | Pending | Hardware-aware scheduling, limits, observability and recovery |
| WM-17 | Commands and shortcuts | Pending | Searchable palette, shortcut routing and accessible discoverability |
| WM-18 | Security and privacy | Pending | Workspace/panel authorization, temporary/private isolation and threat-focused acceptance |
| WM-19 | Performance and accessibility | Pending | Multi-pane profiling, keyboard/screen-reader/reduced-motion acceptance |
| WM-20 | Integration and acceptance | Pending | Web/native scenarios, installer lifecycle, full regression, CI and release gates |

## Verification for the current live integration slice

- `web/npm test`: 129/129 passed.
- `web/npm run build`: TypeScript and Vite passed; JavaScript 506.77 KB (149.24 KB gzip) with the existing chunk-size warning.
- Real disposable browser session showed three distinct synthetic Chat panes; two split composers retained separate synthetic drafts; at 600 by 800 the selected split pane and composer remained usable. Screenshots are in `output/playwright/`.
- `scripts/test-all.ps1` passed 407 backend tests, 129 frontend tests, pip consistency, TypeScript and Vite.
- `scripts/test-desktop.ps1` passed Rust 10/10, Cargo check and desktop runtime/security 3/3. Native multi-pane, nine-pane, presets, resizing, restart restoration and installer acceptance remain unverified.

## Next implementation order

1. Integrate this layout model with the existing live Chat panes and persistence preferences without duplicating canonical conversations or disturbing current recovery.
2. Deliver accessible tab groups and reusable 1–9 pane presets; retain overflow conversations as tabs.
3. Add internal floating panels and docking, then secure native detached windows and monitor recovery.
4. Add project/virtual workspaces, snapshots, overview and focus mode.
5. Integrate request control, collaboration, Master Chat and hardware-aware scheduling.
6. Complete privacy, performance/accessibility, browser/native/installer acceptance and only then assess v0.8 qualification.

Each package must be updated with exact code and acceptance evidence as it closes. VUWE and `CHAT-DEVELOPMENT-TRACKER.md` must stay consistent; neither tracker should claim release qualification before all mandatory gates pass.
# 2026-12-14 WM-05 in-page floating Chat pane slice

- Added a Float/Dock mode for secondary Chat panes in the web workspace. Floating panes are fixed-position, draggable through an accessible move handle, resizable, brought forward on focus, and clamped to the browser viewport; their resized geometry is tracked and re-clamped when the viewport changes. Selecting another saved conversation transfers the floating geometry to that canonical pane. Dock returns the same pane to its recursive grid position.
- Browser acceptance used two disposable synthetic saved conversations: Float, drag/move within the viewport, and Dock back into the workspace were verified. The fixtures were deleted and the isolated QA server/browser were stopped. Resize-handle interaction and native Windows acceptance have not been verified. This is an in-page overlay, not a detached native window.
- `web/npm test` passed **144/144**; `npm run build` passed TypeScript and Vite (**529.38 KB JS / 156.59 KB gzip**; existing >500 KB chunk warning). `git diff --check` passed. Prior CI is green through `9d5170f`; this source has not yet been pushed/covered by CI.
- WM-05 remains partial: live resize, focus/keyboard accessibility, multiple floating-window stacking and browser restart behavior remain to verify; native detached-window and cross-monitor workflows are outstanding in later VUWE packages. VUWE remains **0/93 accepted** and v0.8 remains unqualified.
# 2026-12-14 WM-05 synchronization status

- Floating-pane implementation commit **b8f167ae5dc3984e6a66a700b9289cfa674e5507** is on `main`. Windows CI run **49195534496** is in progress. Earlier passing runs 49193866588, 49193094328, 49192841365 and 49192278718 cover their exact earlier commits only. Do not attribute those runs to b8f167a.
# 2026-12-14 WM-05 floating pane controls and CI follow-up

- Expanded the in-app floating pane with Minimize/Restore, Maximize/Restore size, keyboard arrow movement (Shift+arrow moves 40 px), viewport clamping, and explicit z-order updates. A live browser test using two disposable synthetic chats verified float, minimize/restore, maximize/restore, and that maximized bounds fill the 1280�720 viewport. The test exposed and fixed a CSS width override. Fixtures were deleted and isolated processes stopped.
- Added geometry state regressions. `web/npm test` passed **147/147**; TypeScript/Vite passed (**530.86 KB JS / 157.17 KB gzip**, existing chunk-size warning); browser console had zero errors/warnings at the final acceptance checkpoint. Resize-handle interaction remains unverified.
- Windows CI run **49195534496** passed for `b8f167a` (the initial Float/Dock slice). The current controls/keyboard fix is a later source change and requires its own CI. WM-05 remains partial: direct resize acceptance, window-position persistence, multiple floating-window stacking and native acceptance remain; detached native windows are still outstanding. VUWE remains **0/93 accepted** and v0.8 unqualified.
# 2026-12-14 WM-05 opt-in geometry recovery slice

- Extended the existing user-opted-in split-workspace restoration record to persist eligible floating pane x/y/width/height by saved conversation ID. It stores no message content, omits geometry for conversations outside the current eligible split set, bounds coordinates and dimensions, restores only chats already admitted by split recovery policy, and clamps geometry to the current viewport. Minimized/maximized state is restored as a normal floating window.
- Added regression coverage for round-trip geometry, omission of foreign conversation IDs, and input bounds. `web/npm test` passed **148/148**; TypeScript/Vite passed (**531.92 KB JS / 157.51 KB gzip**, existing chunk-size warning). This storage integration has not been restarted in a live browser yet.
- Current source builds on `984505c`; Windows CI run **49196978934** was still in progress when checked. No CI result is attributed to these uncommitted persistence changes. WM-05 remains partial: resize-handle live acceptance, keyboard movement live acceptance, actual restart restore, multi-floating behavior and native Windows remain open. VUWE remains **0/93 accepted**; v0.8 unqualified.
# 2026-12-14 WM-05 browser recovery acceptance follow-up

- Browser acceptance verified floating geometry recovery across both page reload and an isolated Vaikunth web/backend process stop/start using the same disposable QA profile. A keyboard arrow move changed the pane position; after reload and process restart, the floating pane returned at that saved location. Two synthetic conversations were deleted and the browser and owned QA processes were closed.
- This is web development server restart evidence only. It does not prove packaged Tauri/native-window restoration. Direct corner resize remains unverified. CI is still running for preceding commit `bc90ddb44cfc27107b4d0df34e09b8cf406044f2` (run 49197270166) and controls commit `984505c85d2a166f3b7e5159af04a4b70be7acad` (run 49196978934); no pass is claimed for either yet.
# 2026-12-14 WM-05 direct resize acceptance and CSS correction

- Corner resizing was tested in the actual browser at 1280�720 with synthetic conversations. The first attempt exposed recursive-grid `width:auto!important` overriding the floating pane's resize handle. Floating panes are now excluded from grid-only width constraints; repeat corner dragging changed width and height while retaining the same conversation, and the pane remained within the viewport. Browser console reported **0 errors / 0 warnings**; both fixtures and QA processes were removed.
- Latest-source frontend suite passed **148/148** and TypeScript/Vite passed (**531.92 KB JS / 157.51 KB gzip**, existing chunk-size warning). Resize behavior now has direct browser acceptance as well as geometry model tests. Native resize remains unverified.
- The source fix and acceptance evidence are newer than `bc90ddb`; Windows CI is pending for the latest source. VUWE is still **0/93 accepted**, WM-05 partial, and v0.8 unqualified; native detached windows and remaining WM packages remain.
# 2026-12-14 WM-07 live browser acceptance follow-up

- Actual browser acceptance used three disposable synthetic saved Chats. With Chat B floating beside Chat A, the Dock beside control was exercised for left, right, top and bottom. Each placement showed the expected row/column arrangement; Chat B kept the same conversation and loaded message, and its unsaved composer draft remained intact. No inference or file upload was performed. Final browser console: 0 errors and 0 warnings. Screenshot: `.playwright-cli/page-2026-12-14T03-09-44-566Z.png` (local, not committed).
- `scripts/test-all.ps1` passed **407 backend tests** and **155 frontend tests**, with TypeScript and Vite production build passing (**534.98 KB JS / 158.52 KB gzip**; existing >500 KB chunk warning). `git diff --check` passed. The test run does not qualify native Windows or installed-package docking.
- WM-07 remains partial: menu-based floating Chat-to-Chat docking is accepted in browser for four directions; drag/drop targets and previews, tab-group destinations, generic panel types, running-request transfer, native and installed-app docking remain open. VUWE remains **0/93 accepted** and v0.8 remains unqualified.
# 2026-12-14 WM-08 Mini Vaikunth source and browser acceptance

- Added a distinct compact React route and Tauri Mini Vaikunth window (460x640, 360x420 minimum) with singleton show/focus and Ctrl+Alt+Shift+M toggle. Geometry and always-on-top preference persist separately from the main window, restored bounds are clamped to a monitor, and detached Chat window movement no longer overwrites main-window geometry. The Mini route requires selection of an installed local model and sends bounded local-only inference without folder/project context. Dictation is user initiated; saving defaults to manual with explicit opt-in autosave. Close confirmation protects unsaved content. Rust covers Mini geometry/state and close authorization.
- Real browser acceptance in an isolated synthetic profile used `qwen2.5:0.5b-instruct` for two prompts; both local replies appeared, manual save and opt-in autosave succeeded, and the saved record was local-only. Browser console: 0 errors / 0 warnings. `scripts/test-all.ps1`: **408 backend / 158 frontend**, TypeScript/Vite passed (543.47 KB JS / 160.79 KB gzip; existing chunk-size warning). `scripts/test-desktop.ps1`: Rust **13/13**, Cargo check, desktop runtime/security **3/3**.
- Computer-use runtime cannot load the required `@oai/sky` module, so native window visual interaction and actual shortcut/pin/close behavior are not claimed. Packaged installer lifecycle, native UI acceptance, physical dictation, and the rest of WM-08 remain open. WM-08 is partial; VUWE remains 0/93 accepted and v0.8 unqualified.

# 2026-12-14 WM-10 expanded live module panel slice

- Extended the hybrid Chat workspace panel registry to expose Notes, the active saved conversation Activity view, and a live Control Centre alongside the existing Files, Tasks, Memory and Knowledge panels. Control Centre reports only current provider/model readiness, queue count, platform and save policy; it does not display prompt or conversation text. Activity is disabled for temporary/unsaved conversations through the existing eligibility checks.
- Browser smoke acceptance verified Notes, Activity and Control Centre in a disposable QA profile. Files, Tasks, Memory and Knowledge had each been opened in the earlier WM-10 browser slice. No record was created; no inference was sent.
- `web/npm test`: **164/164**. `web/npm run build`: TypeScript and Vite passed (**561.14 KB JS / 165.00 KB gzip**); the existing chunk-size warning remains. `git diff --check` passed.
- WM-10 remains partial: full representative arrangement/reorder/close and project/folder authorization testing, native acceptance, and persisted hybrid layout restoration remain open. VUWE-R043-R046 remain Not accepted; VUWE remains **0/93 accepted** and v0.8 remains unqualified.


# 2026-12-14 WM-13 live request visibility slice

- Expanded the existing Control Centre panel to show actual open Chat-tab count, visible panel count, tab-group count, floating-pane count, and current layout. It lists real running and queued request IDs with their origin conversation and model label, and wires cancellation/removal to the existing request handlers. Prompts and response bodies are not included. User-controlled titles are not shown in the request list: saved conversations are identified by a shortened canonical ID and unsaved chats use the generic `Unsaved Chat` label. When the runtime has not resolved a default model yet, the row reports that selection as pending rather than guessing.
- Added focused tests for origin/model mapping, missing-tab handling, and prompt-derived-title exclusion. `web/npm test`: **170/170**; TypeScript/Vite passed (**564.57 KB JS / 166.09 KB gzip**, existing >500 KB chunk warning).
- Browser acceptance on isolated `.local/qa-wm13-20261214` used the actual web app and installed local `qwen2.5:0.5b-instruct`. A local synthetic request appeared as Running with one Cancel request control; no user-controlled title or prompt appeared in the Control Centre row. The request completed in the first run and the list cleared; a second request was cancelled through the Control Centre and the list cleared. Browser console: **0 errors**. The screenshot `control-centre-running.png` is synthetic and remains in ignored QA data.
- A second isolated browser check verified that the resource panel matches `/api/ai/status` and `/api/setup/status` for CPU threads, physical/available RAM, installed-model count, Ollama state, NVIDIA utility presence, and home-volume free space. The UI explicitly states that VRAM is not measured. Screenshot `control-centre-resources.png` remains in ignored QA data; no private chat content or inference was used.
- This accepts only live running/queued visibility and the existing per-request cancel/remove actions in the browser. Completed/failed/cancelled request history, provider attribution, duration, GPU/VRAM telemetry, focus-origin controls, native interaction, and broader workspace controls remain open. WM-13 remains partial; VUWE remains **0/93 accepted** and v0.8 remains unqualified.
