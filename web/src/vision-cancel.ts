export function cancelVisionRequest(
  controller: AbortController | null,
  announce: (message: string) => void,
): boolean {
  if (!controller || controller.signal.aborted) return false;
  controller.abort();
  announce('Analysis cancelled. You can retry.');
  return true;
}
