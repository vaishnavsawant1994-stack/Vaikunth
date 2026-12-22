/** Attach the per-launch native credential to Vaikunth API requests in memory only. */
export function createAuthenticatedDesktopFetch(
  apiBaseUrl: string,
  token: string,
  original: typeof fetch,
): typeof fetch {
  return ((input: RequestInfo | URL, init?: RequestInit) => {
    const source = input instanceof Request ? input.url : String(input);
    if (!source.startsWith('/api/')) return original(input, init);
    const headers = new Headers(input instanceof Request ? input.headers : undefined);
    new Headers(init?.headers).forEach((value, key) => headers.set(key, value));
    headers.set('X-Vaikunth-Token', token);
    return original(apiBaseUrl + source, { ...init, headers });
  }) as typeof fetch;
}
