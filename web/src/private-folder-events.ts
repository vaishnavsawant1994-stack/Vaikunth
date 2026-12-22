/** Notify other presentations that protected-folder access may have changed.
 * Events contain no folder/chat IDs; receivers revalidate their current view.
 */
const CHANNEL = 'vaikunth-private-folder-state';
const STORAGE_SIGNAL = 'vaikunth.private-folder-state-change';
const EVENT = 'vaikunth-private-folder-state-change';
let broadcastChannel: BroadcastChannel | undefined;
const broadcastSubscribers = new Set<() => void>();

function sharedBroadcastChannel(): BroadcastChannel | undefined {
  if (typeof BroadcastChannel === 'undefined') return undefined;
  try {
    broadcastChannel ??= new BroadcastChannel(CHANNEL);
    broadcastChannel.onmessage = message => {
      if (message.data?.type !== 'revalidate') return;
      for (const subscriber of [...broadcastSubscribers]) subscriber();
    };
    return broadcastChannel;
  } catch { return undefined; }
}

export function announcePrivateFolderStateChange(): void {
  if (typeof window === 'undefined') return;
  window.dispatchEvent(new Event(EVENT));
  let broadcast = false;
  let temporaryChannel: BroadcastChannel | undefined;
  try {
    if (typeof BroadcastChannel !== 'undefined') {
      const channel = broadcastSubscribers.size
        ? sharedBroadcastChannel()
        : (temporaryChannel = new BroadcastChannel(CHANNEL));
      if (channel) {
        channel.postMessage({ type: 'revalidate' });
        broadcast = true;
      }
    }
  } catch { /* local event remains available; storage is the fallback */ }
  finally { temporaryChannel?.close(); }
  if (broadcast) return;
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
  const onBroadcast = () => onChange();
  broadcastSubscribers.add(onBroadcast);
  sharedBroadcastChannel();
  return () => {
    window.removeEventListener(EVENT, onLocal);
    window.removeEventListener('storage', onStorage);
    broadcastSubscribers.delete(onBroadcast);
    if (!broadcastSubscribers.size && broadcastChannel) {
      broadcastChannel.onmessage = null;
      broadcastChannel.close();
      broadcastChannel = undefined;
    }
  };
}
