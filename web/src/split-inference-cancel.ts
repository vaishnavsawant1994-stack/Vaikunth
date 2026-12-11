/** Cancel the backend request as well as its browser fetch before a split pane is discarded. */
export function cancelSplitInference(
  requestId: string,
  controller: AbortController | null,
  send: typeof fetch = fetch,
): boolean {
  if (!requestId && !controller) return false;
  if (requestId) {
    try {
      void send('/api/chat/requests/' + encodeURIComponent(requestId) + '/cancel', {
        method: 'POST',
      }).catch(() => {});
    } catch {
      // The client abort below still prevents stale UI updates if the bridge is unavailable.
    }
  }
  controller?.abort();
  return true;
}
