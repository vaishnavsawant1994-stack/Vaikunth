/** Notify other presentations that protected-folder access may have changed.
 * Events contain no folder/chat IDs; receivers revalidate their current view.
 */
const CHANNEL = 'vaikunth-private-folder-state';
const STORAGE_SIGNAL = 'vaikunth.private-folder-state-change';
const EVENT = 'vaikunth-private-folder-state-change';
let sender: BroadcastChannel | undefined;

export function announcePrivateFolderStateChange(): void {
  if (typeof window === 'undefined') return;
  window.dispatchEvent(new Event(EVENT));
  try {
    if (typeof BroadcastChannel !== 'undefined') {
      sender ??= new BroadcastChannel(CHANNEL);
      sender.postMessage({ type: 'revalidate' });
    }
  } catch { /* local event remains available */ }
  try {
    localStorage.setItem(STORAGE_SIGNAL, crypto.randomUUID());
    localStorage.removeItem(STORAGE_SIGNAL);
  } catch { /* storage can be unavailable in detached windows */ }
}

export function subscribePrivateFolderStateChange(onChange: () => void): () => void {
  if (typeof window === 'undefined') return () => {};
  const onLocal = () => onChange();
  const onStorage = (event: StorageEvent) => {
    if (event.key === STORAGE_SIGNAL) onChange();
  };
  window.addEventListener(EVENT, onLocal);
  window.addEventListener('storage', onStorage);
  let channel: BroadcastChannel | undefined;
  try {
    if (typeof BroadcastChannel !== 'undefined') {
      channel = new BroadcastChannel(CHANNEL);
      channel.onmessage = message => {
        if (message.data?.type === 'revalidate') onChange();
      };
    }
  } catch { /* storage event is the cross-window fallback */ }
  return () => {
    window.removeEventListener(EVENT, onLocal);
    window.removeEventListener('storage', onStorage);
    channel?.close();
  };
}
