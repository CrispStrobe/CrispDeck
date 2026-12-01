/**
 * Where the app runs an OAuth authorization page, and how it gets the
 * redirect back. App-only; the web build redirects the page itself.
 *
 * Both services return to the app's own URL scheme, `app.vercel.crispdeck:`
 * (the reverse of crispdeck.vercel.app, which AT Protocol requires of a native
 * client; see static/client-metadata-native.json). No port is ever opened.
 *
 * - 'window' (desktop default): a CrispDeck window of its own. Rust cancels
 *   the redirect before it loads and hands over its query.
 * - 'browser': the system browser; the OS hands the redirect to the app as a
 *   deep link. The only option on mobile, and the fallback when the window
 *   cannot be opened — or when the user prefers their own browser (password
 *   manager, existing login).
 */
import { readString, writeString } from '$lib/safe-storage';

export const APP_SCHEME = 'app.vercel.crispdeck';

/** Must match redirect_uris in static/client-metadata-native.json. */
export const BLUESKY_APP_REDIRECT = `${APP_SCHEME}:/oauth/callback`;

/**
 * The app's Mastodon return address. Fixed, so one registration per instance
 * can be reused (see mastodon-app.ts). With `//`, unlike Bluesky's: that is the
 * form Mastodon clients use, and the instance's validator wants a host.
 */
export const MASTODON_APP_REDIRECT = `${APP_SCHEME}://oauth/mastodon`;

export type OAuthWindowMode = 'window' | 'browser';

const MODE_KEY = 'crispdeck-oauth-mode';

/** iPadOS reports itself as a Mac, hence the touch check. */
export function isMobile(): boolean {
  if (typeof navigator === 'undefined') return false;
  return /android|iphone|ipad/i.test(navigator.userAgent) ||
    (/macintosh/i.test(navigator.userAgent) && navigator.maxTouchPoints > 1);
}

/**
 * Meta redirects Threads sign-in only to an https page, which the iOS and
 * Android apps cannot receive yet; desktop and web can. Hide Threads sign-in
 * there rather than offer a button that fails.
 */
export function threadsSignInAvailable(): boolean {
  const native = typeof window !== 'undefined' && !!(window as any).__TAURI_INTERNALS__;
  return !(native && isMobile());
}

export function getOAuthWindowMode(): OAuthWindowMode {
  if (isMobile()) return 'browser';
  return readString(MODE_KEY) === 'browser' ? 'browser' : 'window';
}

export function setOAuthWindowMode(mode: OAuthWindowMode): void {
  writeString(MODE_KEY, mode);
}

/** Seconds an interactive sign-in may take. */
const INTERACTIVE_TIMEOUT = 300;

/**
 * Open `authUrl` in a sign-in window and resolve with the query string of
 * the redirect to `redirectUri`.
 */
export async function authorizeInWindow(
  authUrl: string,
  redirectUri: string,
): Promise<string> {
  const { invoke } = await import('@tauri-apps/api/core');
  return invoke<string>('auth_in_app_window', {
    authUrl,
    redirectPrefix: redirectUri,
    timeoutSecs: INTERACTIVE_TIMEOUT,
  });
}

/**
 * Open `authUrl` in the system browser and resolve with the query string of
 * the deep link back to `redirectUri`. Listens before opening, so the browser
 * cannot come back first.
 */
export async function authorizeInBrowser(authUrl: string, redirectUri: string): Promise<string> {
  const { onOpenUrl } = await import('@tauri-apps/plugin-deep-link');
  let unlisten: (() => void) | undefined;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let finished = false;
  let receive: (query: string) => void;
  const query = new Promise<string>((resolve) => { receive = resolve; });
  const timeout = new Promise<never>((_, reject) => {
    timer = setTimeout(
      () => reject(new Error('timed out waiting for the sign-in to come back from the browser')),
      INTERACTIVE_TIMEOUT * 1000,
    );
  });
  try {
    const flow = (async () => {
      const stop = await onOpenUrl((urls) => {
        const hit = urls.find((u) => u.split(/[?#]/, 1)[0] === redirectUri);
        if (hit) receive(queryOf(hit));
      });
      if (finished) {
        stop();
        throw new Error('sign-in already timed out');
      }
      unlisten = stop;
      const { openUrl } = await import('@tauri-apps/plugin-opener');
      if (finished) throw new Error('sign-in already timed out');
      await openUrl(authUrl);
      return query;
    })();
    return await Promise.race([flow, timeout]);
  } finally {
    finished = true;
    clearTimeout(timer);
    unlisten?.();
  }
}

/** The query of a redirect URL; custom-scheme URLs do not all parse as URL. */
export function queryOf(url: string): string {
  const i = url.indexOf('?');
  if (i < 0) return '';
  const hash = url.indexOf('#', i);
  return url.slice(i + 1, hash < 0 ? undefined : hash);
}
