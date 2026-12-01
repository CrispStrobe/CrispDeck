<script lang="ts">
  import { cleanInstanceUrl, buildInstanceUrl, cleanBskyHandle, markFirstRunComplete } from '$lib/onboarding';
  import { writeJson } from '$lib/safe-storage';
  import { swallow } from '$lib/debug-log';
  import { getHomeMode, homeRedirectPath } from '$lib/settings';
  import { base } from '$app/paths';
  import { onMount } from 'svelte';
  import { goto } from '$app/navigation';
  import { listAccounts, addAccount as dbAddAccount, startMastodonOAuth as dbStartOAuth, runMastodonAuthorization } from '$lib/db';
  import { startBlueskyOAuth } from '$lib/api/bluesky-oauth';
  import { Rss, PenSquare, Users, ScanSearch, Columns3, Bell, Search, TrendingUp, BarChart3, Bookmark, MessageSquare, Keyboard } from '@lucide/svelte';
  import { i18n } from '$lib/i18n.svelte';
  import Onboarding from '$lib/components/Onboarding.svelte';
  import { threadsSignInAvailable } from '$lib/oauth-window';
  import StarterWorkspaces from '$lib/components/StarterWorkspaces.svelte';
  import type { Account } from '$lib/types';

  let accounts: Account[] = $state([]);
  let loading = $state(true);

  onMount(async () => {
    try {
      accounts = await listAccounts();
      const redirect = accounts.length ? homeRedirectPath(getHomeMode(), base) : null;
      if (redirect) { await goto(redirect, { replaceState: true }); return; }
    } catch (e) {
      swallow('dashboard.loadAccounts', e);
    } finally {
      loading = false;
    }
  });

  const bskyAccounts = $derived(accounts.filter(a => a.platform === 'bluesky'));
  const mastoAccounts = $derived(accounts.filter(a => a.platform === 'mastodon'));
  const threadsAccounts = $derived(accounts.filter(a => a.platform === 'threads'));
  const showThreads = $derived(threadsAccounts.length > 0 || threadsSignInAvailable());
  let showMoreActions = $state(false);

  // Connect failures used to reject into nothing: these handlers are passed
  // straight to onclick, so an exception became an unhandled rejection in the
  // console and the button simply appeared dead.
  let connectError = $state('');

  async function handleConnectBluesky() {
    connectError = '';
    try {
      // No handle: startBlueskyOAuth signs in against the entryway, so the
      // user types their handle on Bluesky's own page.
      await startBlueskyOAuth('');
    } catch (e) {
      connectError = `Could not start Bluesky sign-in: ${e instanceof Error ? e.message : e}`;
    }
  }

  async function handleConnectBlueskyPassword(handle: string, password: string) {
    connectError = '';
    try {
      await connectBlueskyPassword(handle, password);
    } catch (e) {
      // A rejected app password is the most likely failure here, and it used
      // to leave the button looking inert.
      connectError = `Could not sign in as ${handle}: ${e instanceof Error ? e.message : e}`;
    }
  }

  async function connectBlueskyPassword(handle: string, password: string) {
    const cleanHandle = cleanBskyHandle(handle);
    const { BlueskyClient } = await import('$lib/api/bluesky');
    const testClient = new BlueskyClient(cleanHandle, password);
    await testClient.login();
    const profile = await testClient.getProfile(cleanHandle);
    await dbAddAccount({
      platform: 'bluesky',
      handle: profile.handle ?? cleanHandle,
      display_name: profile.displayName,
      avatar_url: profile.avatar,
      did: profile.did,
      credentials: JSON.stringify({ app_password: password }),
      is_primary: true,
    });
    markFirstRunComplete();
    goto(homeRedirectPath(getHomeMode(), base) ?? `${base}/feed`);
  }

  async function handleConnectMastodon(instanceUrl: string) {
    connectError = '';
    try {
      await connectMastodon(instanceUrl);
    } catch (e) {
      connectError = `Could not connect to ${instanceUrl}: ${e instanceof Error ? e.message : e}`;
    }
  }

  async function connectMastodon(instanceUrl: string) {
    const url = buildInstanceUrl(cleanInstanceUrl(instanceUrl));
    const oauthState = await dbStartOAuth(url);
    // Without this the callback page has nothing to finish the flow with.
    if (!writeJson('crispdeck-oauth-state', {
      instance_url: url,
      client_id: oauthState.client_id,
      client_secret: oauthState.client_secret,
      redirect_uri: oauthState.redirect_uri,
      state: oauthState.state,
    })) {
      throw new Error('Could not store the sign-in state — browser storage is unavailable');
    }
    markFirstRunComplete();
    const callback = await runMastodonAuthorization(oauthState, `${base}/oauth/callback`);
    if (callback) await goto(callback);
  }

  function handleConnectThreads() {
    goto(`${base}/settings`);
  }
</script>

<svelte:head><title>CrispDeck</title></svelte:head>

<div class="p-6 max-w-4xl mx-auto">
  <h1 class="text-2xl font-bold mb-6">{i18n.t.nav.dashboard}</h1>

  {#if loading}
    <p class="text-[var(--color-text-muted)]">{i18n.t.common.loading}</p>
  {:else if accounts.length === 0}
    <Onboarding
      onconnectbluesky={handleConnectBluesky}
      onconnectblueskypassword={handleConnectBlueskyPassword}
      onconnectmastodon={handleConnectMastodon}
      onconnectthreads={handleConnectThreads}
      error={connectError}
    />
  {:else}
    <div class="mb-8"><StarterWorkspaces connected={true} /></div>
    <!-- Account summary -->
    <div class="grid {showThreads ? 'grid-cols-3' : 'grid-cols-2'} gap-4 mb-8">
      <div class="bg-[var(--color-surface)] rounded-lg p-4 border border-[var(--color-border)]">
        <div class="flex items-center gap-2 mb-2">
          <div class="w-3 h-3 rounded-full bg-[var(--color-bluesky)]"></div>
          <span class="text-sm font-medium">{i18n.t.common.bluesky}</span>
        </div>
        <p class="text-2xl font-bold">{bskyAccounts.length}</p>
        <p class="text-xs text-[var(--color-text-muted)]">
          {i18n.t.dashboard.accountsConnected.replace('{count}', String(bskyAccounts.length))}
        </p>
      </div>
      <div class="bg-[var(--color-surface)] rounded-lg p-4 border border-[var(--color-border)]">
        <div class="flex items-center gap-2 mb-2">
          <div class="w-3 h-3 rounded-full bg-[var(--color-mastodon)]"></div>
          <span class="text-sm font-medium">{i18n.t.common.mastodon}</span>
        </div>
        <p class="text-2xl font-bold">{mastoAccounts.length}</p>
        <p class="text-xs text-[var(--color-text-muted)]">
          {i18n.t.dashboard.accountsConnected.replace('{count}', String(mastoAccounts.length))}
        </p>
      </div>
      {#if showThreads}
      <div class="bg-[var(--color-surface)] rounded-lg p-4 border border-[var(--color-border)]">
        <div class="flex items-center gap-2 mb-2">
          <div class="w-3 h-3 rounded-full bg-[var(--color-threads,#000)]"></div>
          <span class="text-sm font-medium">{i18n.t.common.threads}</span>
        </div>
        <p class="text-2xl font-bold">{threadsAccounts.length}</p>
        <p class="text-xs text-[var(--color-text-muted)]">
          {i18n.t.dashboard.accountsConnected.replace('{count}', String(threadsAccounts.length))}
        </p>
      </div>
      {/if}
    </div>

    <!-- Quick actions — primary -->
    <h2 class="text-lg font-semibold mb-3">{i18n.t.dashboard.quickActions}</h2>
    <div class="grid grid-cols-2 md:grid-cols-3 gap-3">
      <a href="{base}/feed" class="flex items-center gap-3 bg-[var(--color-surface)] hover:bg-[var(--color-surface-hover)] rounded-lg p-4 border border-[var(--color-border)] transition-colors">
        <Rss size={20} />
        <span>{i18n.t.nav.feed}</span>
      </a>
      <a href="{base}/compose" class="flex items-center gap-3 bg-[var(--color-surface)] hover:bg-[var(--color-surface-hover)] rounded-lg p-4 border border-[var(--color-border)] transition-colors">
        <PenSquare size={20} />
        <span>{i18n.t.nav.compose}</span>
      </a>
      <a href="{base}/notifications" class="flex items-center gap-3 bg-[var(--color-surface)] hover:bg-[var(--color-surface-hover)] rounded-lg p-4 border border-[var(--color-border)] transition-colors">
        <Bell size={20} />
        <span>{i18n.t.nav.notifications}</span>
      </a>
      <a href="{base}/search" class="flex items-center gap-3 bg-[var(--color-surface)] hover:bg-[var(--color-surface-hover)] rounded-lg p-4 border border-[var(--color-border)] transition-colors">
        <Search size={20} />
        <span>{i18n.t.nav.search}</span>
      </a>
      <a href="{base}/messages" class="flex items-center gap-3 bg-[var(--color-surface)] hover:bg-[var(--color-surface-hover)] rounded-lg p-4 border border-[var(--color-border)] transition-colors">
        <MessageSquare size={20} />
        <span>{i18n.t.nav.messages}</span>
      </a>
    </div>

    <!-- Quick actions — secondary (expandable) -->
    {#if showMoreActions}
      <div class="grid grid-cols-2 md:grid-cols-3 gap-3 mt-3">
        <a href="{base}/deck" class="flex items-center gap-3 bg-[var(--color-surface)] hover:bg-[var(--color-surface-hover)] rounded-lg p-4 border border-[var(--color-border)] transition-colors">
          <Columns3 size={20} />
          <span>{i18n.t.nav.deck}</span>
        </a>
        <a href="{base}/trending" class="flex items-center gap-3 bg-[var(--color-surface)] hover:bg-[var(--color-surface-hover)] rounded-lg p-4 border border-[var(--color-border)] transition-colors">
          <TrendingUp size={20} />
          <span>{i18n.t.nav.trending}</span>
        </a>
        <a href="{base}/bookmarks" class="flex items-center gap-3 bg-[var(--color-surface)] hover:bg-[var(--color-surface-hover)] rounded-lg p-4 border border-[var(--color-border)] transition-colors">
          <Bookmark size={20} />
          <span>{i18n.t.nav.bookmarks}</span>
        </a>
        <a href="{base}/identities" class="flex items-center gap-3 bg-[var(--color-surface)] hover:bg-[var(--color-surface-hover)] rounded-lg p-4 border border-[var(--color-border)] transition-colors">
          <Users size={20} />
          <span>{i18n.t.nav.identities}</span>
        </a>
        <a href="{base}/analytics" class="flex items-center gap-3 bg-[var(--color-surface)] hover:bg-[var(--color-surface-hover)] rounded-lg p-4 border border-[var(--color-border)] transition-colors">
          <BarChart3 size={20} />
          <span>{i18n.t.nav.analytics}</span>
        </a>
        <a href="{base}/identities?scan=1" class="flex items-center gap-3 bg-[var(--color-surface)] hover:bg-[var(--color-surface-hover)] rounded-lg p-4 border border-[var(--color-border)] transition-colors">
          <ScanSearch size={20} />
          <span>{i18n.t.dashboard.scanIdentities}</span>
        </a>
      </div>
    {/if}
    <button onclick={() => showMoreActions = !showMoreActions} class="mt-2 text-xs text-[var(--color-primary-text)] hover:underline">
      {showMoreActions ? 'Show less' : 'More actions...'}
    </button>

    <!-- Tips -->
    <div class="mt-8 flex items-center gap-3 px-4 py-3 bg-[var(--color-surface)] rounded-lg border border-[var(--color-border)] text-xs text-[var(--color-text-muted)]">
      <Keyboard size={16} class="flex-shrink-0" />
      <span>
        Press <kbd class="px-1 py-0.5 rounded bg-[var(--color-bg)] border border-[var(--color-border)] text-[10px]">?</kbd> for keyboard shortcuts ·
        <kbd class="px-1 py-0.5 rounded bg-[var(--color-bg)] border border-[var(--color-border)] text-[10px]">g</kbd>+<kbd class="px-1 py-0.5 rounded bg-[var(--color-bg)] border border-[var(--color-border)] text-[10px]">f</kbd> feed ·
        <kbd class="px-1 py-0.5 rounded bg-[var(--color-bg)] border border-[var(--color-border)] text-[10px]">g</kbd>+<kbd class="px-1 py-0.5 rounded bg-[var(--color-bg)] border border-[var(--color-border)] text-[10px]">c</kbd> compose ·
        <kbd class="px-1 py-0.5 rounded bg-[var(--color-bg)] border border-[var(--color-border)] text-[10px]">j</kbd>/<kbd class="px-1 py-0.5 rounded bg-[var(--color-bg)] border border-[var(--color-border)] text-[10px]">k</kbd> navigate posts
      </span>
    </div>

  {/if}
</div>
