# Voice acceptance register — v0.3.0 foundation

**Historical milestone snapshot:** this file records acceptance at its named milestone and may not reflect later source changes. For current project and Chat qualification, see [PROJECT-STATUS.md](PROJECT-STATUS.md) and [CHAT-DEVELOPMENT-TRACKER.md](CHAT-DEVELOPMENT-TRACKER.md).

| Check | Result |
|---|---|
| Existing chat API regression | 8 passed, simulated Ollama |
| Voice API catalog, preferences, validation, cross-origin rejection, cloud consent, credential redaction | Passed in automated tests |
| Download success/cancel/failure | Passed with simulated HTTP files; real model download not tested |
| Local STT/TTS adapters | Passed with injected test engines; actual neural inference not tested |
| Cloud STT/TTS | Passed with simulated provider responses; credentials and live paid requests not tested |
| TypeScript syntax | Passed for main.tsx, voice.tsx, vite.config.ts |
| Full frontend build and browser | Blocked: npm registry DNS EAI_AGAIN |
| Windows microphone / speaker / device permissions | Not tested |
| macOS / Linux / mobile | Not tested |
| True realtime / wake word / other providers | Not implemented |

## Local acceptance sequence
1. Install base and optional voice dependencies. Start Ollama and Vaikunth backend/frontend following README. Run `python -m pytest -q backend/tests` and `npm run build` in web.
2. Open Settings → Setup Vaikunth → Setup Voice; inspect all six tabs. No unexpected microphone permission or audio request on load. Check navigation and existing chat remains unchanged.
3. In Local Voice download Whisper Tiny and a supported Piper voice. Observe progress, cancel another download, ensure no incomplete model is marked installed, retry. Inspect disk space and model license. Choose installed models, save, reopen settings and confirm preferences retained.
4. Test microphone in Audio Devices (local playback), grant/deny permission, test device selection and default output. Close settings during recording to verify discarding; check microphone stops. Test noise/echo controls on supported devices.
5. Set preferred language and test listening/speaking with English, Hindi, Marathi real sample recordings. Record dictation, edit transcription, send to Ollama, read reply aloud, stop playback, toggle auto-read. Verify model missing and invalid audio errors; no auto-send of transcription.
6. If explicitly authorized, connect a real OpenAI credential, test model endpoint authentication, enable consent, choose voice models, record a short utterance and synthesize short text. Verify cost and provider entitlement; disable consent and ensure no audio sent. Remove credential. Never enter real secrets in tests or source code.
7. Verify mobile layout and keyboard navigation. Test app on actual Windows browser; native Tauri app is not part of this package.

## Remaining product scope
Full Air Voice provider catalog, true realtime bidirectional audio and barge-in, trained wake word and background activation, richer model and voice packs, resumable downloads, GPU compatibility and benchmark diagnostics, native platform packaging, security/redistribution review, and merging independently developed Setup AI v0.2.0.
