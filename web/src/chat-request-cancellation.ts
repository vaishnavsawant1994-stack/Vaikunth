export type ChatCancellationDisposition = 'abort' | 'keep-response' | 'pending';

/** Act on backend state, not merely an HTTP success response. */
export function chatCancellationDisposition(status: string): ChatCancellationDisposition {
  if (status === 'cancelling' || status === 'cancelled') return 'abort';
  if (status === 'completed') return 'keep-response';
  return 'pending';
}
