# Release readiness

**Target:** v0.8 Advanced Chat / approved Vaikunth project completion. **Status: NOT READY.** Keep application version baseline at v0.7.0 until required release gates pass.

Current source implementation: `0924cb60ef40579edb6015e5584b6f6746ea373c`. Exact-source Windows CI run `50564819414` passed and produced an unsigned development installer (118,905,628 bytes, SHA-256 `30eb99ff5df63d46a6e8a18cbf881e4186ae6cfdcb996992930ffd8d6521b803`). This does not satisfy installed-package acceptance.

## Gate checklist

- [ ] Current exact-source Windows CI succeeds for release candidate and uploads installer/checksum. Baseline run `50559750169` passed for `67e943d`; its artifact ZIP hash was verified.
- [ ] CHAT-J installed protected MP3/MP4 workflow accepted.
- [ ] CHAT-L native Windows selected-frame Vision and local analysis accepted. Gemini Live Voice is accepted from user confirmation.
- [ ] CHAT-M privacy requirements and current package/restart matrix accepted.
- [ ] CHAT-N approved Agent actions/recovery/cancellation and native package acceptance complete.
- [ ] CHAT-O fresh install, upgrade, reinstall, uninstall/data preservation, backend/token lifecycle and Windows feature matrix accepted.
- [ ] CHAT-P integrated Chat release journey passes.
- [ ] VUAE 12 approved packages and all registered plus missing approved item requirements accepted; VUAE-09 requirement coverage defined.
- [ ] VUWE 20 packages and all 93 reconstructed rows accepted, or original register reconciled if recovered.
- [ ] Approved Setup/everyday module requirements traced and accepted; inert future integration references remain clearly distinguished.
- [ ] Full backend/frontend/type/build, Rust, runtime/security, UI, recovery and performance suite passes on exact candidate.
- [ ] Security, backup/restore, migration/rollback, privacy and performance evidence reviewed.
- [ ] Release notes, user/install/recovery instructions, version and signing status are accurate.
- [ ] No mandatory open to-do, unresolved blocker, owner-data risk, or unsupported completion claim remains.

## Current known state

- CI can build an unsigned development installer; this is not release qualification.
- Exact-source CI run `50559750169` passed for `67e943dbd6b498d91d0b04ec52e3872c4f7f033e`. This verifies that source checkpoint only; the current documentation changes and future implementation changes require new exact-source CI.
- Native selected-frame Vision, installed protected MP3/MP4, CHAT-M/N/O and final integrated qualification remain open. Three existing per-user app registrations require a safe side-by-side install workflow before using the available artifact.
- The current master checklist intentionally does not declare a completion percentage because the package-level aggregate cannot yet be reconciled from source registers.
