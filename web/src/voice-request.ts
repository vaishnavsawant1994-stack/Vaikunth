/** A permission or provider promise can settle after its user request was cancelled. */
export function isCurrentVoiceRequest(requestEpoch: number, activeEpoch: number): boolean {
  return requestEpoch === activeEpoch;
}

/** Local-only transcription must be ready before opening the microphone. */
export function canStartVoiceCapture(mode:'transcribe'|'test',localOnly:boolean,localModelReady:boolean):boolean{
  return mode!=='transcribe'||!localOnly||localModelReady;
}

export function applyIfCurrentVoiceRequest(
  requestEpoch: number,
  activeEpoch: number,
  apply: () => void,
): boolean {
  if (!isCurrentVoiceRequest(requestEpoch, activeEpoch)) return false;
  apply();
  return true;
}

/** Discard an errored recorder before its trailing stop event can submit partial audio. */
export function discardFailedVoiceRecording(
  recorder:Pick<MediaRecorder,'onstop'|'ondataavailable'>,
  stream:Pick<MediaStream,'getTracks'>|null,
):void{
  recorder.onstop=null;
  recorder.ondataavailable=null;
  stream?.getTracks().forEach(track=>track.stop());
}

/** Clear recorder callbacks even when stop() has made it inactive but onstop is queued. */
export function discardVoiceRecording(
 recorder:Pick<MediaRecorder,'state'|'stop'|'onstop'|'ondataavailable'>,
 stream:Pick<MediaStream,'getTracks'>|null,
):void{
 recorder.onstop=null;
 recorder.ondataavailable=null;
 if(recorder.state!=='inactive')recorder.stop();
 stream?.getTracks().forEach(track=>track.stop());
}
