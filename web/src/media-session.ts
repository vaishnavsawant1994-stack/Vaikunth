export const STOP_MEDIA_SESSIONS_EVENT = 'vaikunth-stop-media-sessions';

export type VoiceSessionControls = {
  cancelCapture: () => void;
  stopPlayback: () => void;
};

/** Release every user-initiated audio/video session when its workspace is exited. */
export function stopMediaSessions(
  voice: VoiceSessionControls,
  dispatch: (eventName: string) => void,
): void {
  voice.cancelCapture();
  voice.stopPlayback();
  dispatch(STOP_MEDIA_SESSIONS_EVENT);
}
