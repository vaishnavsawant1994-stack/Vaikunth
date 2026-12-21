/** A permission or provider promise can settle after its user request was cancelled. */
export function isCurrentVoiceRequest(requestEpoch: number, activeEpoch: number): boolean {
  return requestEpoch === activeEpoch;
}

/** Local-only transcription must be ready before opening the microphone. */
export function canStartVoiceCapture(mode:'transcribe'|'test',localOnly:boolean,localModelReady:boolean):boolean{
  return mode!=='transcribe'||!localOnly||localModelReady;
}

/** Prefer the device's automatic gain control so quiet built-in microphones
 * can reach the local speech detector without changing saved user settings. */
export function voiceCaptureConstraints(mic:string,noise:boolean,echo:boolean):MediaStreamConstraints{
 return {audio:{...(mic?{deviceId:{exact:mic}}:{}),autoGainControl:true,noiseSuppression:noise,echoCancellation:echo}};
}

/** Keep auto-stop usable with quiet built-in laptop microphones. This threshold
 * only controls the local silence detector; it does not send or store audio. */
export const VOICE_ACTIVITY_RMS_THRESHOLD=0.006;
export function hasVoiceActivity(samples:ArrayLike<number>):boolean{
 if(samples.length===0)return false;
 let energy=0;
 for(let i=0;i<samples.length;i++)energy+=samples[i]*samples[i];
 return Math.sqrt(energy/samples.length)>=VOICE_ACTIVITY_RMS_THRESHOLD;
}

/** Distinguish quiet microphone input from audio that reached local transcription. */
export function localEmptyTranscriptionNotice(speechEnergyDetected:boolean|null):string{
 if(speechEnergyDetected===true)return "Audio crossed Vaikunth's speech meter, but local Whisper returned no words. Try speaking closer or check the selected listening model.";
 if(speechEnergyDetected===false)return 'Vaikunth did not detect speech-level audio. Check the selected microphone, its permissions, and input level.';
 return 'No speech recognized.';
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
