import type { Account } from '$lib/types';

/**
 * Sign a Bluesky OAuth account in again, straight from wherever its expired
 * session was noticed, and come back to that page afterwards. The callback
 * page re-binds the existing account rather than adding a second one.
 */
export async function reconnectBlueskyAccount(account: Pick<Account, 'handle'>): Promise<void> {
  const { startBlueskyOAuth, OAUTH_RETURN_TO_KEY } = await import('$lib/api/bluesky-oauth');
  try {
    sessionStorage.setItem(OAUTH_RETURN_TO_KEY, window.location.pathname + window.location.search);
  } catch { /* no session storage: the callback falls back to its default page */ }
  await startBlueskyOAuth(account.handle.replace(/^@+/, ''));
}
