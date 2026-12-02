<script lang="ts">
  import { getTheme, setTheme, nextTheme } from '$lib/settings';
  async function syncSystemBars(theme: import('$lib/settings').Theme) {
    if (/Android/i.test(navigator.userAgent)) await (await import('$lib/system-bars')).syncSystemBars(theme);
  }
  import { readJson, readString, writeJson, writeString } from '$lib/safe-storage';
  import { isNavItemActive } from '$lib/nav-active';
  import { base } from '$app/paths';
  import { routePath } from '$lib/routes';
  import { recordDetailOrigin } from '$lib/deck-navigation';
  import '../app.css';
  import { page } from '$app/state';
  import { goto } from '$app/navigation';
  import { Home, Rss, Columns3, PenSquare, Bell, MessageSquare, Bookmark, BookOpen, Users, Search, List, Shield, TrendingUp, Archive, BarChart3, Settings, PanelLeft, Info, ChevronsLeft, ChevronsRight, Menu, X, Sun, Moon, Smartphone } from '@lucide/svelte';
  import ErrorBoundary from '$lib/components/ErrorBoundary.svelte';
  import ToastContainer from '$lib/components/ToastContainer.svelte';
  import { isTauri } from '@tauri-apps/api/core';
  import ScrollToTop from '$lib/components/ScrollToTop.svelte';
  import AccountSwitcher from '$lib/components/AccountSwitcher.svelte';
  import AppNavigation from '$lib/components/AppNavigation.svelte';
  import { i18n } from '$lib/i18n.svelte';
  import { installLogInterceptors, swallow } from '$lib/debug-log';
  import { preloadSanitizer } from '$lib/sanitize';
  import { initDensity } from '$lib/density';
  installLogInterceptors();
  preloadSanitizer(); // Start loading DOMPurify before any posts render
  initDensity(); // Apply saved display density CSS custom properties


  let { children } = $props();

  import { onMount, onDestroy } from 'svelte';
  // The scheduler and its database layer load after mount: neither is needed
  // for the first paint, and the entry bundle has a size budget.
  onMount(() => {
    let stop: (() => void) | undefined;
    let disposed = false;
    void import('$lib/publishing/scheduler').then(({ startScheduler }) => {
      if (!disposed) stop = startScheduler();
    });
    return () => {
      disposed = true;
      stop?.();
    };
  });
  // Touch screens show no `title` tooltips: icon buttons explain themselves on a long press.
  // Loaded after mount: touch hints are not needed for the first paint, and
  // the entry bundle has a size budget (bench/bundle-budget.json).
  onMount(() => {
    let uninstall: (() => void) | undefined;
    let disposed = false;
    void import('$lib/long-press-hint').then(({ installLongPressHints }) => {
      if (!disposed) uninstall = installLongPressHints();
    });
    return () => {
      disposed = true;
      uninstall?.();
    };
  });
  let wallabagReady = $state(false);
  onMount(() => {
    let active = true;
    let stop: (() => void) | undefined;
    void import('$lib/wallabag-index-auto').then(module => { if (active) stop = module.startWallabagIndexUpdates(); }).catch(error => swallow('layout.wallabagIndex', error));
    return () => { active = false; stop?.(); };
  });
  onMount(() => {
    let active = true;
    let stop: (() => void) | undefined;
    let unsubscribe: (() => void) | undefined;
    // Keep the optional reader's connection watcher off the startup path.
    // Navigation stays hidden until the loaded watcher verifies saved access.
    void import('$lib/wallabag-availability').then(module => {
      if (!active) return;
      unsubscribe = module.wallabagAvailability.subscribe(connection => {
        wallabagReady = connection.status === 'ready';
      });
      stop = module.startWallabagAvailability();
    }).catch(error => swallow('layout.wallabag', error));
    return () => { active = false; unsubscribe?.(); stop?.(); };
  });
  let NativeLinkMenu = $state<typeof import('$lib/components/LinkContextMenu.svelte').default>();
  onMount(() => {
    let active = true;
    // The browser uses its own context menu. Native-only UI need not delay
    // rendering the shared application shell on either platform.
    if (isTauri()) {
      void import('$lib/components/LinkContextMenu.svelte').then(module => {
        if (active) NativeLinkMenu = module.default;
      }).catch(error => swallow('layout.nativeLinkMenu', error));
    }
    return () => { active = false; };
  });
  onMount(() => {
    if (!isTauri()) return;
    let active = true;
    let unlisten: (() => void) | undefined;
    // The native app menu's About item opens the same page as the in-app
    // Tools & settings → About entry.
    void import('@tauri-apps/api/event').then(({ listen }) =>
      listen<string>('crispdeck:menu', event => {
        if (event.payload === 'about') void goto(`${base}/about`);
      })
    ).then(stop => {
      if (active) unlisten = stop;
      else stop();
    }).catch(error => swallow('layout.nativeMenu', error));
    return () => { active = false; unlisten?.(); };
  });
  import { onNavigate } from '$app/navigation';
  import { getBookmarkCount } from '$lib/bookmarks';

  import type { Account } from '$lib/types';

  let collapsed = $state(false);
  let mobileMenuOpen = $state(false);
  let mobileTabIconsOnly = $state(readString('crispdeck-mobile-tab-icons-only') === 'true');
  onMount(() => {
    const syncMobileTabs = () => {
      mobileTabIconsOnly = readString('crispdeck-mobile-tab-icons-only') === 'true';
      document.documentElement.dataset.mobileTabIconsOnly = String(mobileTabIconsOnly);
    };
    syncMobileTabs();
    window.addEventListener('crispdeck:prefs-changed', syncMobileTabs);
    window.addEventListener('storage', syncMobileTabs);
    return () => { window.removeEventListener('crispdeck:prefs-changed', syncMobileTabs); window.removeEventListener('storage', syncMobileTabs); delete document.documentElement.dataset.mobileTabIconsOnly; };
  });
  let sidebarAccounts: Account[] = $state([]);
  let mobileMenuClosing = $state(false);
  function closeMobileMenu() {
    mobileMenuClosing = true;
    setTimeout(() => { mobileMenuOpen = false; mobileMenuClosing = false; }, 200);
  }
  let theme = $state<'dark' | 'oled' | 'light'>('dark');

  function toggleTheme() {
    theme = nextTheme(theme);
    document.documentElement.setAttribute('data-theme', theme);
    setTheme(theme);
    void syncSystemBars(theme);
  }
  let showShortcuts = $state(false);
  let KeyboardShortcuts = $state<typeof import('$lib/components/KeyboardShortcuts.svelte').default>();
  $effect(() => {
    if (showShortcuts && !KeyboardShortcuts) {
      void import('$lib/components/KeyboardShortcuts.svelte').then(module => { KeyboardShortcuts = module.default; }).catch(error => swallow('layout.shortcuts', error));
    }
  });
  let offline = $state(false);
  let pendingG = $state(false);
  let _postElsCache: NodeListOf<Element> | null = null;
  let _postElsCacheTs = 0;
  let bookmarkCount = $state(0);
  let unreadMessages = $state(0);

  // Configurable sidebar — simple mode hides advanced items
  const SIMPLE_MODE_HIDDEN = ['/deck', '/identities', '/archive', '/analytics', '/moderation', '/labelers', '/about'];
  const savedSimpleMode = readString('crispdeck-simple-mode', 'true') === 'true';
  let simpleMode = $state(savedSimpleMode);
  // This runs while the shell initialises, outside any try/catch: a corrupt
  // value used to throw here and take every page down with it.
  let navHidden = $state<Set<string>>(new Set(
    readJson<string[]>('crispdeck-nav-hidden', [], Array.isArray)
  ));
  let showNavCustomize = $state(false);

  function toggleSimpleMode() {
    simpleMode = !simpleMode;
    writeString('crispdeck-simple-mode', String(simpleMode));
  }

  function toggleNavItem(href: string) {
    if (navHidden.has(href)) navHidden.delete(href); else navHidden.add(href);
    navHidden = new Set(navHidden);
    writeJson('crispdeck-nav-hidden', [...navHidden]);
  }

  async function getCachedClients() {
    const { initAllClients } = await import('$lib/api/client-factory');
    return await initAllClients();
  }

  // Page transitions via View Transitions API (progressive enhancement)
  onNavigate((navigation) => {
    if (navigation.from && navigation.to) recordDetailOrigin(routePath(navigation.from.url.pathname), routePath(navigation.to.url.pathname));
    if (!document.startViewTransition) return;
    // Determine navigation direction for slide animation
    const fromDepth = routePath(window.location.pathname).split('/').filter(Boolean).length;
    const toDepth = navigation.to ? routePath(navigation.to.url.pathname).split('/').filter(Boolean).length : fromDepth;
    document.documentElement.dataset.navDirection = toDepth > fromDepth ? 'forward' : 'back';
    return new Promise((resolve) => {
      document.startViewTransition(async () => {
        resolve();
        await navigation.complete;
        delete document.documentElement.dataset.navDirection;
      });
    });
  });

  let countsInterval: ReturnType<typeof setInterval> | undefined;

  onMount(async () => {
    window.addEventListener('crispdeck:accounts-changed', refreshSidebarAccounts);
    document.documentElement.dataset.sideMedia = String(localStorage.getItem('crispdeck-side-media') !== 'false');
    // Register service worker for PWA
    if ('serviceWorker' in navigator) {
      // Scope follows the mount point: a worker registered at the origin root
      // would be rejected on a project-page deployment served under /<repo>/.
      navigator.serviceWorker.register(`${base}/sw.js`, { scope: `${base}/` }).catch(() => {});
    }

    // Restore theme
    theme = getTheme();
    document.documentElement.setAttribute('data-theme', theme);
    void syncSystemBars(theme);

    // Restore display preferences
    const root = document.documentElement;
    const fontMap: Record<string, string> = { system: "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Oxygen, Ubuntu, sans-serif", inter: "'Inter', -apple-system, sans-serif", georgia: "Georgia, 'Times New Roman', serif", mono: "'SF Mono', 'Fira Code', monospace" };
    const ff = localStorage.getItem('crispdeck-font-family');
    if (ff && fontMap[ff]) root.style.setProperty('--user-font-family', fontMap[ff]);
    const fs = localStorage.getItem('crispdeck-font-size');
    if (fs) root.style.setProperty('--user-font-size', `${fs}px`);
    const ls = localStorage.getItem('crispdeck-line-spacing');
    if (ls) root.style.setProperty('--user-line-height', ls);
    const cw = localStorage.getItem('crispdeck-content-width');
    if (cw && parseInt(cw) > 0) root.style.setProperty('--user-content-width', `${cw}px`);

    // Offline detection
    offline = !navigator.onLine;
    window.addEventListener('online', handleOnline);
    window.addEventListener('offline', handleOffline);

    bookmarkCount = await getBookmarkCount();
    // Check unread messages on load
    checkUnreadMessages();
    // Refresh counts periodically — skip when tab is hidden to save API calls.
    // NB: Svelte ignores the return value of an *async* onMount callback, so
    // the teardown lives in onDestroy — returning a cleanup here would never
    // run it.
    countsInterval = setInterval(async () => {
      if (document.hidden) return;
      bookmarkCount = await getBookmarkCount();
      checkUnreadMessages();
    }, 60000);
    document.addEventListener('visibilitychange', handleVisibility);
  });

  const handleOnline = () => offline = false;
  const handleOffline = () => offline = true;

  /** Resume immediately when the tab becomes visible after being hidden. */
  function handleVisibility() {
    if (!document.hidden) {
      getBookmarkCount().then(c => bookmarkCount = c);
      checkUnreadMessages();
    }
  }

  onDestroy(() => {
    if (countsInterval) clearInterval(countsInterval);
    countsInterval = undefined;
    if (typeof document === 'undefined') return;
    document.removeEventListener('visibilitychange', handleVisibility);
    window.removeEventListener('online', handleOnline);
    window.removeEventListener('offline', handleOffline);
    window.removeEventListener('crispdeck:accounts-changed', refreshSidebarAccounts);
  });

  async function refreshSidebarAccounts() {
    try {
      const { listAccounts } = await import('$lib/db');
      sidebarAccounts = await listAccounts();
    } catch (e) { swallow('layout.refreshSidebarAccounts', e); }
  }

  async function checkUnreadMessages() {
    try {
      const { accounts: accts, clients } = await getCachedClients();
      sidebarAccounts = accts;
      const results = await Promise.allSettled(Array.from(clients).map(async ([id, entry]) => {
        const acct = accts.find(a => a.id === id);
        if (!acct) return 0;
        if (acct.platform === 'bluesky' && entry.oauthAgent) {
          const proxyHeaders = { 'atproto-proxy': 'did:web:api.bsky.chat#bsky_chat' };
          const r = await (entry.oauthAgent as any).api.chat.bsky.convo.listConvos({ limit: 50 }, { headers: proxyHeaders });
          return (r.data.convos ?? []).reduce((s: number, c: any) => s + (c.unreadCount ?? 0), 0);
        } else if (acct.platform === 'mastodon') {
          const masto = entry.client as any;
          const token = masto.getAccessToken();
          if (token) {
            const resp = await fetch(`${masto.getInstanceUrl()}/api/v1/conversations?limit=40`, { headers: { Authorization: `Bearer ${token}` } });
            if (resp.ok) { const convos = await resp.json(); return convos.filter((c: any) => c.unread).length; }
          }
        }
        return 0;
      }));
      unreadMessages = results.reduce((sum, r) => sum + (r.status === 'fulfilled' ? r.value : 0), 0);
      // Update PWA badge
      if (unreadMessages > 0) (navigator as any).setAppBadge?.(unreadMessages);
      else (navigator as any).clearAppBadge?.();
    } catch (e) { swallow('layout.checkUnreadMessages', e); }
  }

  function handleGlobalKeydown(e: KeyboardEvent) {
    // Don't capture when typing in inputs
    const tag = (e.target as HTMLElement)?.tagName;
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;

    if (e.key === '?') { showShortcuts = !showShortcuts; return; }
    if (e.key === 'Escape') { showShortcuts = false; mobileMenuOpen = false; return; }

    // g+key navigation
    if (e.key === 'g') { pendingG = true; setTimeout(() => pendingG = false, 1000); return; }
    if (pendingG) {
      pendingG = false;
      const routes: Record<string, string> = { h: '/', f: '/feed', c: '/compose', n: '/notifications', s: '/search', d: '/deck', m: '/messages', a: '/archive', t: '/trending', b: '/bookmarks', p: '/settings', i: '/identities', u: '/catchup' };
      if (routes[e.key]) { goto(`${base}${routes[e.key]}`.replace(/\/$/, '') || '/'); return; }
    }

    // Vim-style post navigation (j/k/o/l) — cache DOM query, invalidate after 2s
    if (!_postElsCache || Date.now() - _postElsCacheTs > 2000) {
      _postElsCache = document.querySelectorAll('[data-post-uri]');
      _postElsCacheTs = Date.now();
    }
    const postEls = _postElsCache;
    if (postEls.length === 0) return;
    const focused = document.querySelector('[data-post-uri].ring-2') as HTMLElement;
    const currentIdx = focused ? [...postEls].indexOf(focused) : -1;

    if (e.key === 'j' || e.key === 'k') {
      e.preventDefault();
      const nextIdx = e.key === 'j'
        ? Math.min(currentIdx + 1, postEls.length - 1)
        : Math.max(currentIdx - 1, 0);
      focused?.classList.remove('ring-2', 'ring-[var(--color-primary)]');
      const next = postEls[nextIdx] as HTMLElement;
      next.classList.add('ring-2', 'ring-[var(--color-primary)]');
      next.scrollIntoView({ behavior: 'smooth', block: 'center' });
      return;
    }
    if (focused) {
      if (e.key === 'o') {
        const link = focused.querySelector('a[href*="/thread"], a[href*="/post"]') as HTMLAnchorElement;
        if (link) link.click();
      } else if (e.key === 'l') {
        const likeBtn = focused.querySelector('[title={i18n.t.post.like}]') as HTMLButtonElement;
        likeBtn?.click();
      } else if (e.key === 'r') {
        const replyBtn = focused.querySelector('[title={i18n.t.post.reply}]') as HTMLButtonElement;
        replyBtn?.click();
      } else if (e.key === 'b' && !pendingG) {
        const boostBtn = focused.querySelector('[title={i18n.t.post.boost}]') as HTMLButtonElement;
        boostBtn?.click();
      }
    }
  }

  const navItems = $derived([
    { href: '/', icon: Home, label: i18n.t.nav.dashboard },
    { href: '/feed', icon: Rss, label: i18n.t.nav.feed },
    { href: '/deck', icon: Columns3, label: i18n.t.nav.deck },
    { href: '/compose', icon: PenSquare, label: i18n.t.nav.compose },
    { href: '/drafts', icon: PenSquare, label: i18n.t.nav.drafts },
    { href: '/calendar', icon: BarChart3, label: i18n.t.nav.calendar },
    { href: '/reading-lists', icon: Bookmark, label: i18n.t.nav.readingLists },
    { href: '/notifications', icon: Bell, label: i18n.t.nav.notifications },
    { href: '/messages', icon: MessageSquare, label: i18n.t.nav.messages, badge: () => unreadMessages > 0 ? unreadMessages : 0 },
    { href: '/search', icon: Search, label: i18n.t.nav.search },
    { href: '/bookmarks', icon: Bookmark, label: i18n.t.nav.bookmarks, badge: () => bookmarkCount > 0 ? bookmarkCount : 0 },
    ...(wallabagReady ? [{ href: '/wallabag', icon: BookOpen, label: i18n.t.nav.wallabag }] : []),
    { href: '/lists', icon: List, label: 'Lists & Feeds' },
    { href: '/trending', icon: TrendingUp, label: 'Discover' },
    { href: '/identities', icon: Users, label: i18n.t.nav.identities },
    { href: '/archive', icon: Archive, label: i18n.t.nav.archive },
    { href: '/analytics', icon: BarChart3, label: i18n.t.nav.analytics },
    { href: '/moderation', icon: Shield, label: i18n.t.nav.moderation },
    { href: '/settings', icon: Settings, label: i18n.t.nav.settings },
    { href: '/about', icon: Info, label: i18n.t.nav.about },
  ]);

  // Filtered nav items (respects simple mode / custom hidden items)
  const visibleNavItems = $derived(navItems.filter(i => !navHidden.has(i.href)));

  // Key items for mobile bottom tab bar
  const mobileTabItems = $derived([
    { href: '/feed', icon: Rss, label: i18n.t.nav.feed },
    { href: '/compose', icon: PenSquare, label: i18n.t.nav.post },
    { href: '/notifications', icon: Bell, label: i18n.t.nav.alerts },
    { href: '/search', icon: Search, label: i18n.t.nav.search },
    { href: '/messages', icon: MessageSquare, label: i18n.t.nav.dms },
  ]);


  // navItems keep unprefixed route ids: they are compared against here, and
  // they are the keys persisted in `crispdeck-nav-hidden`, so they must not
  // change shape with where the app is mounted. The mount point is added at
  // render time instead.
  function isActive(href: string): boolean {
    return isNavItemActive(href, routePath(page.url?.pathname ?? '/'));
  }
</script>

<svelte:window onkeydown={handleGlobalKeydown} />
{#if KeyboardShortcuts}<KeyboardShortcuts bind:show={showShortcuts} />{/if}

<a href="#main-content" class="skip-to-content">{i18n.t.app.skipToContent}</a>

<div class="flex h-full" dir={i18n.dir}>
  <!-- Desktop sidebar -->
  <nav aria-label={i18n.t.app.mainNavigation} class="hidden md:flex {collapsed ? 'w-14' : 'w-52'} bg-[var(--color-surface)] border-r border-[var(--color-border)] flex-col transition-all duration-200 flex-shrink-0">
    <div class="flex items-center justify-between px-3 py-3 border-b border-[var(--color-border)]">
      {#if !collapsed}
        <div>
          <h1 class="text-base font-bold text-[var(--color-text)]">CrispDeck</h1>
        </div>
      {/if}
      <div class="flex items-center gap-1">
        {#if !collapsed}<button onclick={toggleTheme} class="p-1 text-[var(--color-text-muted)] hover:text-[var(--color-text)] transition-colors" title={theme === 'dark' ? 'OLED mode' : theme === 'oled' ? 'Light mode' : 'Dark mode'}>
          {#if theme === 'dark'}<Smartphone size={14} />{:else if theme === 'oled'}<Sun size={14} />{:else}<Moon size={14} />{/if}
        </button>{/if}
        <button onclick={() => collapsed = !collapsed} class="p-1 text-[var(--color-text-muted)] hover:text-[var(--color-text)] transition-colors" title={collapsed ? 'Expand' : 'Collapse'} aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'} aria-expanded={!collapsed}>
          {#if collapsed}<ChevronsRight size={16} />{:else}<ChevronsLeft size={16} />{/if}
        </button>
      </div>
    </div>
    <a href="{base}/compose" class="mx-2 mt-3 mb-2 flex items-center justify-center gap-2 rounded-lg bg-[var(--color-primary)] text-white py-2.5" title={i18n.t.nav.compose}>
      <PenSquare size={18} />{#if !collapsed}<span class="text-sm font-semibold">{i18n.t.nav.compose}</span>{/if}
    </a>
    <div class="flex-1 overflow-y-auto">
      <AppNavigation items={visibleNavItems} simple={simpleMode} {collapsed} path={routePath(page.url?.pathname ?? '/')} />
    </div>
    <!-- Account switcher -->
    <div class="px-2 py-1.5 border-t border-[var(--color-border)]">
      <AccountSwitcher accounts={sidebarAccounts} {collapsed} />
    </div>
    {#if !collapsed}
      <div class="px-3 py-2 border-t border-[var(--color-border)] flex items-center justify-between">
        <span class="text-[10px] text-[var(--color-text-muted)]">v{__VERSION__}</span>
        <button onclick={() => showNavCustomize = !showNavCustomize} aria-label={i18n.t.app.customizeSidebar} aria-expanded={showNavCustomize} class="text-[10px] text-[var(--color-text-muted)] hover:text-[var(--color-text)]" title={i18n.t.app.customizeSidebar}>
          <PanelLeft size={14} />
        </button>
      </div>
      {#if showNavCustomize}
        <div class="px-3 py-2 border-t border-[var(--color-border)] space-y-1 max-h-60 overflow-y-auto">
          <label class="flex items-center gap-2 text-xs text-[var(--color-text-muted)] cursor-pointer">
            <input type="checkbox" checked={simpleMode} onchange={toggleSimpleMode} class="rounded" />
            Simple mode
          </label>
          <hr class="border-[var(--color-border)]" />
          {#each navItems as item}
            {#if item.href !== '/' && item.href !== '/settings'}
              <label class="flex items-center gap-2 text-[10px] text-[var(--color-text-muted)] cursor-pointer">
                <input type="checkbox" checked={!navHidden.has(item.href)} onchange={() => toggleNavItem(item.href)} class="rounded" />
                {item.label}
              </label>
            {/if}
          {/each}
        </div>
      {/if}
    {/if}
  </nav>

  <!-- Mobile top bar (condensed single row) -->
  <header class="mobile-top-bar md:hidden fixed top-0 left-0 right-0 z-50 bg-[var(--color-surface)] border-b border-[var(--color-border)] flex items-center justify-between">
    <div class="flex items-center gap-2">
      <button onclick={() => mobileMenuOpen = !mobileMenuOpen} aria-label={i18n.t.app.mainNavigation} aria-expanded={mobileMenuOpen} aria-controls="mobile-navigation" class="p-1 text-[var(--color-text-muted)]">
        {#if mobileMenuOpen}<X size={20} />{:else}<Menu size={20} />{/if}
      </button>
      {#if routePath(page.url?.pathname ?? '/') !== '/feed'}<a href={base || "/"} class="text-base font-bold text-[var(--color-text)]">CrispDeck</a>{/if}
    </div>
    <div class="flex items-center gap-1">
      <button onclick={toggleTheme} class="p-1.5 text-[var(--color-text-muted)]" aria-label={i18n.t.app.toggleTheme} title={i18n.t.app.toggleTheme}>
        {#if theme === 'dark'}<Smartphone size={20} />{:else if theme === 'oled'}<Sun size={20} />{:else}<Moon size={20} />{/if}
      </button>
      {#if routePath(page.url?.pathname ?? '/') !== '/feed'}<a href="{base}/notifications" aria-label={i18n.t.nav.notifications} class="p-1.5 text-[var(--color-text-muted)]">
        <Bell size={20} />
      </a>{/if}
    </div>
  </header>

  <!-- Mobile slide-out menu -->
  {#if mobileMenuOpen}
    <div class="md:hidden fixed inset-0 z-40 flex {mobileMenuClosing ? 'mobile-menu-backdrop-out' : 'mobile-menu-backdrop'}">
      <div id="mobile-navigation" class="mobile-menu-panel w-64 bg-[var(--color-surface)] border-r border-[var(--color-border)] pt-14 overflow-y-auto {mobileMenuClosing ? 'mobile-menu-slide-out' : 'mobile-menu-slide'}">
        <a href="{base}/compose" onclick={closeMobileMenu} class="block mx-3 mt-3 px-4 py-2.5 text-center rounded-lg bg-[var(--color-primary)] text-white">{i18n.t.nav.compose}</a>
        <AppNavigation items={visibleNavItems} simple={simpleMode} path={routePath(page.url?.pathname ?? '/')} onnavigate={closeMobileMenu} />
      </div>
      <button type="button" class="flex-1 mobile-menu-overlay" aria-label={i18n.t.app.closeMenu} onclick={closeMobileMenu}></button>
    </div>
  {/if}

  <!-- Main content -->
  <main id="main-content" class="min-w-0 flex-1 overflow-y-auto">
    {#if offline}
      <div class="bg-yellow-900/50 border-b border-yellow-700 px-4 py-2 text-center text-xs text-yellow-200 flex items-center justify-center gap-2">
        <span>{i18n.t.app.offlineBanner}</span>
        <button onclick={() => offline = false} class="p-0.5 hover:bg-yellow-800/50 rounded" aria-label={i18n.t.app.dismissLabel}>
          <X size={12} />
        </button>
      </div>
    {/if}
    <ErrorBoundary>
      {@render children()}
    </ErrorBoundary>
  </main>

  <ToastContainer />
  {#if NativeLinkMenu}<NativeLinkMenu />{/if}
  <ScrollToTop />

  <!-- Mobile bottom tab bar (compact) -->
  <nav class="mobile-tab-bar md:hidden fixed bottom-0 left-0 right-0 z-50 bg-[var(--color-surface)] border-t border-[var(--color-border)] flex items-center justify-around px-1 safe-area-bottom">
    {#each mobileTabItems as item}
      <a
        href={`${base}${item.href}`.replace(/\/$/, "") || "/"}
        aria-label={item.label}
        aria-current={isActive(item.href) ? 'page' : undefined}
        class="flex flex-col items-center gap-1 px-1 py-1 rounded-lg transition-colors min-w-0 flex-1
          {isActive(item.href)
            ? 'text-[var(--color-primary-text)]'
            : 'text-[var(--color-text-muted)]'}"
      >
        <item.icon size={20} />
        <span class="text-[10px] max-w-full truncate leading-tight" class:sr-only={mobileTabIconsOnly}>{item.label}</span>
      </a>
    {/each}
  </nav>
</div>
