/** Cancel the backend request as well as its browser fetch before a split pane is discarded. */
export async function requestSplitInferenceCancellation(
  requestId: string,
  send: typeof fetch = fetch,
  chatId = '',
): Promise<string> {
  const cancelUrl = '/api/chat/requests/' + encodeURIComponent(requestId) + '/cancel' +
    (chatId ? '?chat_id=' + encodeURIComponent(chatId) : '');
  const response = await send(cancelUrl, {
    method: 'POST',
  });
  if (!response.ok) throw new Error('The backend could not confirm the request state.');
  const result = await response.json() as {status?: unknown};
  return typeof result.status === 'string' ? result.status : 'unknown';
}

export function cancelSplitInference(
  requestId: string,
  controller: AbortController | null,
  send: typeof fetch = fetch,
  chatId = '',
): boolean {
  if (!requestId && !controller) return false;
  if (requestId) {
    try {
      const cancelUrl = '/api/chat/requests/' + encodeURIComponent(requestId) + '/cancel' +
        (chatId ? '?chat_id=' + encodeURIComponent(chatId) : '');
      void send(cancelUrl, {
        method: 'POST',
      }).catch(() => {});
    } catch {
      // The client abort below still prevents stale UI updates if the bridge is unavailable.
    }
  }
  controller?.abort();
  return true;
}
