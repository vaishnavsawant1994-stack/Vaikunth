# Vaikunth v0.4.0 — Vision integration and acceptance report

**Historical milestone snapshot:** this file records acceptance at its named milestone and may not reflect later source changes. For current project and Chat qualification, see [PROJECT-STATUS.md](PROJECT-STATUS.md) and [CHAT-DEVELOPMENT-TRACKER.md](CHAT-DEVELOPMENT-TRACKER.md).

## Scope and baseline
Continues the verified public repository `vaishnavsawant1994-stack/Vaikunth`, main commit `358258dc260b0f38fed03ed1f7905a154dd45661` (v0.3.2). Preserves chat, sidebar, Setup AI and Voice. No native desktop installer or deployment. This is a local development milestone, not a fully qualified release.

## Implementation matrix
| Phase | Scope | Evidence / remaining acceptance |
|---|---|---|
| VIS-01 | 12 Setup Vision tabs and settings/chat entry points | Source implemented; production frontend build and browser acceptance pending |
| VIS-02 | 14 curated local VLM tags; shared Ollama pull/cancel/progress/removal and capability guard | Mock service tests; installed model downloads and real neural inference pending |
| VIS-03 | 10 provider adapters, discovery/configuration, separate vision model selection | Controlled payload/response tests for all ten; real credentials/entitlements and live requests pending |
| VIS-04 | Image upload, preview and analysis, add text answer to chat | Real upload/preprocessing and simulated inference; UI acceptance pending |
| VIS-05 | Tesseract OCR, six language packs, normalized word boxes, pinned language downloads | Actual English/Hindi/Marathi OCR passed; download network test mocked, broader accuracy pending |
| VIS-06 | Explicit camera permission and preview; camera device selection | Source only, physical/fake-device browser tests pending |
| VIS-07 | Browser screen/window sharing, snapshot processing, capture cleanup | Source only, browser screen picker tests pending |
| VIS-08 | Image normalization and single selected PDF page | Real PDF rendering passed; entire-document and table extraction not implemented |
| VIS-09 | Single selected video frame, bounded FFmpeg decoding | Real MP4 frame extraction passed; whole-video understanding and temporal reasoning not implemented |
| VIS-10 | Bounded local frame sampling, duplicate encoded frame filtering, dictated question and read-aloud | Source only; simultaneous native audio/video streaming and multimodal realtime providers not implemented |
| VIS-11 | Persistent quality/interval/model settings, crop and manual mask | Backend tests passed; visual controls/browser acceptance pending; adaptive GPU benchmarking/automatic redaction not implemented |
| VIS-12 | Browser camera discovery and source picker | Source only; native monitor inventory, mobile pairing, IP/CCTV feeds not implemented |
| VIS-13 | Read-only OCR bounding boxes in processed preview | Actual word boxes verified; system-wide overlay, arbitrary model-grounded UI annotations, mouse/keyboard control not implemented |
| VIS-14 | Local-only default, consent tied to selected provider/model, no silent fallback, explicit capture, stop/clear, no permanent input retention by app | Backend tests passed; browser capture lifecycle and independent security review pending |
| VIS-15 | Regression and real offline processing | 78/78 pytest; actual HTTP and OCR evidence; frontend build blocked, real neural/provider/device acceptance pending |
| VIS-16 | Source packaging and GitHub synchronization | Verify exact commit/branch externally; do not infer push from this document |

## Real tests performed
- `python -m pytest backend/tests -q`: **78 passed**, including 47 previous tests and 31 new vision tests. No skips in the current environment.
- Seven React TSX files passed TypeScript `transpileModule` syntax checks; Python compileall passed. These are not a full typecheck or Vite build.
- Real Uvicorn loopback HTTP calls to `/api/health`, `/api/ai/status`, `/api/voice/status`, `/api/vision/status` returned 200. OCR via `/api/vision/analyze` returned exact fixture text `VAIKUNTH VISION\nLOCAL OCR TEST` and word boxes; see `qa-evidence/vision-http-check.json` and `qa-evidence/vision-ocr-sample.png`.
- Real Tesseract English, Hindi and Marathi tests; actual PIL mask/crop and decoded pixel checks; actual Poppler selected PDF page and FFmpeg MP4 frame extraction; upload rejection and provider/model consent tests; no actual paid cloud calls.
- Ollama absent. The npm registry DNS failed (`curl: (6) Could not resolve host: registry.npmjs.org`); `npm run build` failed because React/Vite dependencies and typings are unavailable. Chromium is present, but no production/dev React app was built or exercised. No physical camera/microphone acceptance. Existing Voice qualification gates remain open.

## Air Vision adapters and credentials
OpenAI, Google Gemini, Anthropic, OpenRouter and xAI reuse Setup AI's key store. Hugging Face uses `HF_TOKEN` or a secure saved key. Azure OpenAI uses `AZURE_OPENAI_ENDPOINT` (HTTPS resource hostname only) and `AZURE_OPENAI_API_KEY` or secure saved key; user enters deployed model ID. Google Cloud Vision reuses Setup Voice Google OAuth or `GOOGLE_CLOUD_ACCESS_TOKEN` (optionally `GOOGLE_CLOUD_QUOTA_PROJECT`). Amazon Rekognition uses configured `AWS_PROFILE`, `AWS_REGION` and optional boto3, with text/label detection only. Custom API requires an administrator-provided trusted loopback IP/port `/v1` URL via `VAIKUNTH_VISION_CUSTOM_URL` and optional `VAIKUNTH_VISION_CUSTOM_KEY`. No arbitrary URL from UI. All ten require provider/model-specific per-request consent except local Ollama. Custom loopback is treated as an externally managed provider. Azure credential storage does not validate deployment entitlement; model discovery does not validate image capability. No AWS resources provisioned. Google/AWS specialized services return detection results, not open-ended reasoning. Cloud provider storage/retention policies may apply.

## Install and accept on Windows/macOS/Linux
1. Start Ollama and install a supported vision model using Setup Vision. Actual tags, downloads, model licensing and performance depend on current Ollama/model releases. Setup AI and Vision share local model storage. Verify vision capability via current Ollama `/api/show`.
2. Install project requirements (Pillow included), optional voice requirements, and official Tesseract, Poppler (`pdftoppm`) and FFmpeg executables on PATH. Tesseract six optional packs download only on explicit request from pinned upstream tessdata_fast revision `87416418657359cb625c412a48b6e1d6d41c29bd`. Review model/engine licenses before redistribution. The pinned revision and bounded size do not constitute an independent signed checksum verification. PaddleOCR, YOLO, MediaPipe and dedicated ONNX computer vision engines are not included.
3. Run `python -m pytest backend/tests -q`, then `npm install`, `npm run build`, `npm run dev` in `web/`; start local FastAPI on port 8000. Open `http://127.0.0.1:5173`. Never bind this unauthenticated development API to a public interface. Use one backend worker. Install credentials only in the backend environment or supported OS keyring.
4. Check all 12 setup sections at desktop/mobile sizes; browser permission denial, cancellation, late camera permission, screen-share track ended, hide/unmount and stop; check no tracks remain. Use a test camera/monitor first and never capture sensitive pages without review.
5. Upload the included fixture; run local preview, mask and OCR. Test PDF selected page, video timestamp, large/invalid uploads. Test actual installed vision model using a harmless fixture and verify a meaningful answer. Validate each provider separately only with authorized credentials and explicit billing consent; compare image payloads after manual masking. Test local-only restrictions and switching model between preview/submit. Read-aloud and dictated visual question follow the separately configured speech permissions; adding to chat adds text only, and later cloud chat could transmit that text. Cancel waiting stops the frontend request/loop but cannot guarantee that already-started remote inference or provider billing stops.
6. Verify all previous AI and Voice acceptance criteria. Native transparent overlay, native background sensing, live video/audio stream and device pairing are future work requiring a native runtime and further security review.

## Documentation references
Ollama vision: https://docs.ollama.com/capabilities/vision
Tesseract data: https://tesseract-ocr.github.io/tessdoc/Data-Files.html
Azure vision: https://learn.microsoft.com/azure/ai-foundry/openai/how-to/gpt-with-vision
Google Cloud Vision: https://cloud.google.com/vision/docs/request
AWS Rekognition: https://docs.aws.amazon.com/rekognition/latest/dg/labels-detect-labels-image.html
Hugging Face VLM: https://huggingface.co/docs/inference-providers/en/tasks/chat-completion
