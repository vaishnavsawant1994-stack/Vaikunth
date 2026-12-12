# Vaikunth Unified Workspace Engine (VUWE)

Updated: 2026-12-13  
Repository baseline: `9b8ae4697d529fce2d7dd1f1681fc79e05a71c73` (`main`)  
Release baseline remains `v0.7.0`; `v0.8.0` is not qualified.

This tracker follows the 20 work packages and 93 acceptance items in the approved VUWE master specification. Existing Vaikunth capabilities are recorded as foundations, not counted as accepted VUWE requirements until the new integrated acceptance gates pass.

## Current assessment

VUWE acceptance: **0/93 accepted**. This is not a claim that no related functionality exists. Vaikunth already has conversation tabs, a bounded two-chat split pane, independent split drafts/preferences, a request queue, virtualized history, durable recovery, indexed search, local context controls, existing modules, and native Tauri support. Those implementations remain the starting point and must be preserved. They do not yet satisfy the broader VUWE requirements for a reusable multi-panel engine, tab groups, up to nine-pane layouts, floating/detached windows, docking, virtual workspaces, and integrated orchestration.

Current source changes introduce the first reusable layout foundation in `web/src/workspace-layout.ts` and opt-in reference-only local restoration in `web/src/workspace-layout-storage.ts`. The model supports validated panel references, recursive horizontal/vertical split nodes, ratio bounds, group moves/removal, duplicate-conversation rejection, maximum nine visible groups, bounded serialization, and omission of explicitly marked Temporary Chat panels. Persistent layout parsing rejects any temporary panel. This is an unintegrated foundation; no visible UI or runtime acceptance is claimed yet.

## Work package checklist

| Package | Scope | Status | Remaining acceptance |
| --- | --- | --- | --- |
| WM-01 | Advanced tabs and tab groups | Partial foundation | Pinning, group identity/metadata and lifecycle, group restoration, tab actions, UI acceptance |
| WM-02 | Flexible split engine | Partial foundation | Integrate recursive model with live panels; resizing, persistence, keyboard access and browser/native acceptance |
| WM-03 | Multi-chat grids | Pending | Working 3–9 pane presets, resource-aware behavior and acceptance |
| WM-04 | Custom layouts and Focus Mode | Pending | Layout selector, restore/maximize behavior and focus mode |
| WM-05 | Internal floating windows | Pending | Functional draggable/resizable windows, stacking, dock/snap and persistence |
| WM-06 | Native detached windows | Pending | Secure Tauri window lifecycle, backend auth, routing, close/reopen and acceptance |
| WM-07 | Universal docking | Pending | Drag/drop targets, docking, undocking, keyboard alternatives and failure recovery |
| WM-08 | Mini Vaikunth | Pending | Native compact assistant lifecycle and privacy-safe interaction |
| WM-09 | Multiple monitors | Pending | Monitor-aware geometry, unplug/reconnect and display acceptance |
| WM-10 | Hybrid workspace | Pending | Integrated live Chat and supported module panels |
| WM-11 | Virtual and project workspaces | Pending | Workspace CRUD, project scoping, identity and switching |
| WM-12 | Snapshots and recovery | Pending | Versioned snapshot lifecycle, restore validation and crash recovery |
| WM-13 | Control Centre | Pending | Live request/model/runtime visibility and controls |
| WM-14 | Cross-chat collaboration | Pending | Explicit source selection, citations, scope boundaries and acceptance |
| WM-15 | Master Chat | Pending | Supervised orchestration, bounded delegation and review controls |
| WM-16 | Resource management | Pending | Hardware-aware scheduling, limits, observability and recovery |
| WM-17 | Commands and shortcuts | Pending | Searchable palette, shortcut routing and accessible discoverability |
| WM-18 | Security and privacy | Pending | Workspace/panel authorization, temporary/private isolation and threat-focused acceptance |
| WM-19 | Performance and accessibility | Pending | Multi-pane profiling, keyboard/screen-reader/reduced-motion acceptance |
| WM-20 | Integration and acceptance | Pending | Web/native scenarios, installer lifecycle, full regression, CI and release gates |

## Verification for the current foundation slice

- `node --experimental-strip-types --test tests/workspace-layout.test.mjs`: **7/7 passed** after adding the storage tests.
- TypeScript and Vite production build: passed, `493.12 KB` JavaScript (`145.01 KB` gzip); VUWE model/storage are not yet imported into the app bundle.
- No browser/native integration, multi-window acceptance, full regression, commit, push, or CI result is claimed for this slice.

## Next implementation order

1. Integrate this layout model with the existing live Chat panes and persistence preferences without duplicating canonical conversations or disturbing current recovery.
2. Deliver accessible tab groups and reusable 1–9 pane presets; retain overflow conversations as tabs.
3. Add internal floating panels and docking, then secure native detached windows and monitor recovery.
4. Add project/virtual workspaces, snapshots, overview and focus mode.
5. Integrate request control, collaboration, Master Chat and hardware-aware scheduling.
6. Complete privacy, performance/accessibility, browser/native/installer acceptance and only then assess v0.8 qualification.

Each package must be updated with exact code and acceptance evidence as it closes. VUWE and `CHAT-DEVELOPMENT-TRACKER.md` must stay consistent; neither tracker should claim release qualification before all mandatory gates pass.
