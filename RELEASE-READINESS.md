# Release readiness

**Target:** v0.8 Advanced Chat / approved Vaikunth project completion. **Status: NOT READY.** Keep application version baseline at v0.7.0 until required release gates pass.

Current pushed checkpoint: `85e09794606f3170f58b8296960f3e881498c0e0`; exact-HEAD Windows CI run `50594472400` is in progress. Local frontend suite 295/295 and TypeScript/Vite production build passed for this frontend-only follow-up. Prior exact-source run `50592388800` passed for `8560b86`. The generated artifact is unsigned; build success is not installed-package feature acceptance. The isolated installed QA package passed protected media and OCR slices; these do not qualify the integrated release.

## Gate checklist

- [ ] Current exact-source Windows CI succeeds for release candidate and uploads installer/checksum. Baseline run `50559750169` passed for `67e943d`; its artifact ZIP hash was verified.
- [x] CHAT-J consolidated attachment phase accepted. Protected installed MP3/MP4 local transcription, protected PNG and scanned-PDF page OCR, attachment archive/backup evidence and focused restore regressions are recorded. Tiny transcript errors are documented without an approved numeric accuracy threshold.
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
- Exact-HEAD Windows CI run `50594472400` is in progress for `85e09794606f3170f58b8296960f3e881498c0e0`; run `50592388800` passed for previous source `8560b863e4580f9c3d58cd4d33f42e62eb0818f6`. This is build evidence, not integrated release qualification.
- Native selected-frame Vision, CHAT-M/N/O and final integrated qualification remain open. A safe isolated local QA build was used without changing the three existing per-user registrations; installer upgrade/reinstall remains untested.
- The current master checklist intentionally does not declare a completion percentage because the package-level aggregate cannot yet be reconciled from source registers.
