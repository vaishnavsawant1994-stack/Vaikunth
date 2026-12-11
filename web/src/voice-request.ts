/** A permission or provider promise can settle after its user request was cancelled. */
export function isCurrentVoiceRequest(requestEpoch: number, activeEpoch: number): boolean {
  return requestEpoch === activeEpoch;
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
