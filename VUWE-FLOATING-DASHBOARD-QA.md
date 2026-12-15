# WM-05 dashboard floating visibility — implementation checkpoint (2026-12-15)

Existing conversation-keyed split components stay mounted while dashboard navigation hides docked panes and makes the wrapper layout-transparent. Eligible desktop-sized floating views remain visible. Dock, focus, swap and citation actions return to Chat through existing navigation guards. Compact mode remains unchanged.

A standalone Chromium DOM/CSS fixture passed dashboard visibility, underlying dashboard interaction, hidden docked/module controls, draft and DOM-node retention, compact/no-float hiding and restored Chat layout. Source-wiring checks passed; the added Node regression tests and full application CI have not yet been executed here. This is not actual Vaikunth browser/native acceptance. Multi-window state, project scope, in-flight inference and packaged acceptance remain pending. No acceptance row or release gate is closed.
