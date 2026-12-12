export function isActiveVisionPreview(
  failedStream: object,
  activeStream: object | null,
): boolean {
  return activeStream === failedStream;
}
