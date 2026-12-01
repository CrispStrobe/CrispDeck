<script lang="ts">
  import { useLocalSearchTranslations } from '$lib/local-search-i18n.svelte';
  const localSearch = useLocalSearchTranslations();
  import ThreadsFeedSources from '$lib/components/ThreadsFeedSources.svelte';
  import LocalSearchSettings from '$lib/components/LocalSearchSettings.svelte';
  import AccountAvatar from '$lib/components/AccountAvatar.svelte';
  import { clearSearchCache } from '$lib/search-cache';
  import { getTtsEngine, setTtsEngine, getSttEngine, setSttEngine, getHomeMode, setHomeMode, type SpeechEngine, type HomeMode } from '$lib/settings';
  import { toast } from '$lib/toast.svelte';
  import { readString, removeKey, writeJson, writeString } from '$lib/safe-storage';
  import { settingsText } from '$lib/settings-copy';
  const settingsCopy = $derived(settingsText(i18n.lang));
  import { connectWallabag, disconnectWallabag, normalizeWallabagServer } from '$lib/wallabag';
  import { wallabagAvailability, hideWallabagReader, refreshWallabagAvailability } from '$lib/wallabag-availability';
  import { fetchOk, fetchJson } from '$lib/http';
  import { getCredentialBackend, setCredentialBackend, setMacosKeychain, type CredentialBackendInfo } from '$lib/db';
  import { apiUrl } from '$lib/api-origin';
  import { base } from '$app/paths';
  import { onMount } from 'svelte';
  import {
    listAccounts, addAccount as dbAddAccount, deleteAccount as dbDeleteAccount,
    updateAccount as dbUpdateAccount, startMastodonOAuth as dbStartOAuth, runMastodonAuthorization,
    completeMastodonOAuth as dbCompleteOAuth, getDecryptedCredentials
  } from '$lib/db';
  import { Settings, Plus, Trash2, Star, ExternalLink, Loader2, Shield, Download, Upload, EyeOff, RefreshCw } from '@lucide/svelte';
  import { startBlueskyOAuth, OAUTH_UNAVAILABLE_IN_APP } from '$lib/api/bluesky-oauth';
  import { goto } from '$app/navigation';
  import { revokeMastodonToken } from '$lib/mastodon-app';
  import { getOAuthWindowMode, setOAuthWindowMode, isMobile, threadsSignInAvailable, type OAuthWindowMode } from '$lib/oauth-window';
  import { invalidateClientCache } from '$lib/api/client-factory';
  import { i18n, type Language } from '$lib/i18n.svelte';
  import { getDensity, saveDensity, applyDensity, getDensityOptions, type DensityMode } from '$lib/density';

  type SettingsTab = 'account' | 'appearance' | 'content' | 'compose' | 'advanced' | 'about';
  const tabs: { id: SettingsTab; labelKey: 'tabAccount' | 'tabAppearance' | 'tabContent' | 'tabCompose' | 'tabAdvanced' | 'tabAbout' }[] = [
    { id: 'account', labelKey: 'tabAccount' },
    { id: 'appearance', labelKey: 'tabAppearance' },
    { id: 'content', labelKey: 'tabContent' },
    { id: 'compose', labelKey: 'tabCompose' },
    { id: 'advanced', labelKey: 'tabAdvanced' },
    { id: 'about', labelKey: 'tabAbout' },
  ];
  const validTabs = new Set<string>(tabs.map(t => t.id));
  let activeTab = $state<SettingsTab>(
    (typeof window !== 'undefined' && validTabs.has(new URL(window.location.href).searchParams.get('tab') ?? ''))
      ? (new URL(window.location.href).searchParams.get('tab') as SettingsTab)
      : 'account'
  );

  function switchTab(tab: SettingsTab) {
    activeTab = tab;
    goto(`${base}/settings?tab=${tab}`, { replaceState: true, noScroll: true });
  }
  import { requestPermission, getPermission, isSupported as notifSupported, subscribeWebPush, unsubscribeWebPush, getPushSubscription } from '$lib/push-notifications';
  import { getTranslateConfig, setTranslateConfig, type TranslateProvider } from '$lib/translate';
  import { jetstream } from '$lib/jetstream';
  import { getAIComposeConfig, setAIComposeConfig, type AIProvider } from '$lib/compose/ai';
  import { PROVIDER_PRESETS, getPreset, fetchModelsWithCache, type DiscoveredModel } from '$lib/byok-providers';
  import { listHashtagSets, saveHashtagSet, deleteHashtagSet, type HashtagSet } from '$lib/hashtag-bank';
  import { listTagGroups, saveTagGroup, deleteTagGroup, type TagGroup } from '$lib/tag-groups';
  import { listFeeds, addFeed, removeFeed, importOPML, type RssFeed } from '$lib/rss';
  import { getThreadsConfig, setThreadsConfig, getThreadsAuthUrl, exchangeCodeForToken, exchangeForLongLivedToken, ThreadsClient, getProxyAuthUrl, isThreadsAvailable, threadsRedirectUri, proxyExchangeToken } from '$lib/api/threads';
  import { listMutedWords, addMutedWord, removeMutedWord, toggleMutedWord, type MutedWord } from '$lib/muted-words';
  import { MastodonClient } from '$lib/api/mastodon';
  import { isTauri as isNative } from '$lib/platform';
  import { authorizeInWindow } from '$lib/oauth-window';
  import { threadsAuthorizationCode } from '$lib/api/threads-authorization';
  import { invalidateFilterCache, isFilterExpired, type MastodonFilter, type FilterContext, type CreateFilterParams } from '$lib/mastodon-filters';
  import { listKeywordSets, saveKeywordSet, removeKeywordSet, createKeywordSet, parseKeywords, type KeywordSet } from '$lib/keyword-monitor';
  import { getAlertSettings, setAlertSettings } from '$lib/notification-alerts';
  import { exportSettings, importSettings, type SettingsExport } from '$lib/settings-export';
  import { getLogs, clearLogs, getLogCount, type LogEntry, swallow } from '$lib/debug-log';
  import type { Account } from '$lib/types';

  let uiLanguage = $state<Language>(i18n.lang);

  // Translation config
  const txConfig = getTranslateConfig();
  let translateProvider = $state<TranslateProvider>(txConfig.provider);
  let translateLang = $state(txConfig.targetLang);
  let openaiBaseUrl = $state(txConfig.openaiBaseUrl ?? 'https://api.openai.com/v1');
  let openaiApiKey = $state(txConfig.openaiApiKey ?? '');
  let openaiModel = $state(txConfig.openaiModel ?? 'gpt-4o-mini');
  let crispasrModel = $state(txConfig.crispasrModel ?? 'm2m100');
  let lingvaInstance = $state(txConfig.lingvaInstance ?? '');
  let libreTranslateInstance = $state(txConfig.libreTranslateInstance ?? '');
  let libreTranslateApiKey = $state(txConfig.libreTranslateApiKey ?? '');

  // AI compose config
  const aiConfig = getAIComposeConfig();
  let aiProvider = $state<AIProvider>(aiConfig.provider);
  let aiPresetId = $state(aiConfig.presetId ?? 'openai');
  let aiBaseUrl = $state(aiConfig.baseUrl);
  let aiApiKey = $state(aiConfig.apiKey);
  let aiModel = $state(aiConfig.model);
  let aiVisionModel = $state(aiConfig.visionModel ?? '');
  let aiModels: DiscoveredModel[] = $state([]);
  let aiModelsLoading = $state(false);
  let aiModelsError = $state('');

  function handlePresetChange() {
    const preset = getPreset(aiPresetId);
    if (preset && aiPresetId !== 'custom') {
      aiBaseUrl = preset.baseUrl;
      aiModel = preset.defaultModel;
      aiVisionModel = preset.defaultVisionModel;
      aiModels = [];
    }
    saveAIConfig();
  }

  async function fetchAIModels() {
    const preset = getPreset(aiPresetId);
    aiModelsLoading = true;
    aiModelsError = '';
    try {
      aiModels = await fetchModelsWithCache(aiBaseUrl, aiApiKey, preset);
    } catch (e) {
      aiModelsError = String(e);
    } finally {
      aiModelsLoading = false;
    }
  }

  function saveAIConfig() {
    setAIComposeConfig({
      provider: aiProvider,
      presetId: aiPresetId,
      baseUrl: aiBaseUrl || 'https://api.openai.com/v1',
      apiKey: aiApiKey,
      model: aiModel || 'gpt-4o-mini',
      visionModel: aiVisionModel || undefined,
    });
  }

  // Hashtag bank
  let hashtagSets: HashtagSet[] = $state(listHashtagSets());
  let newHashtagSetName = $state('');
  let newHashtagSetTags = $state('');

  // TTS + STT model + engine settings (stored in localStorage)
  let ttsModel = $state(localStorage.getItem('crispdeck-tts-model') ?? 'kokoro');
  let sttModel = $state(localStorage.getItem('crispdeck-stt-model') ?? 'whisper');
  let ttsEngine = $state<SpeechEngine>(getTtsEngine());
  let sttEngine = $state<SpeechEngine>(getSttEngine());
  function saveTtsModel() { writeString('crispdeck-tts-model', ttsModel); }
  function saveSttModel() { writeString('crispdeck-stt-model', sttModel); }
  function saveTtsEngine() { setTtsEngine(ttsEngine); }
  function saveSttEngine() { setSttEngine(sttEngine); }

  // Notifications
  let notifPermission = $state<'granted' | 'denied' | 'default'>('default');
  let notifLoading = $state(false);

  // Web Push
  let webPushSubscribed = $state(false);
  let credentialBackend: CredentialBackendInfo = $state({ backend: 'local', osStoreAvailable: false, macosKeychainChoices: [] });
  let credentialBackendBusy = $state(false);
  /** The path field, only meaningful when the path option is selected. */
  let macosKeychainPath = $state('');

  const macosChoices = $derived(credentialBackend.macosKeychainChoices ?? []);
  /** 'login' | 'data-protection' | 'path' — which radio is on. */
  const macosSelected = $derived.by(() => {
    const current = credentialBackend.macosKeychain ?? 'login';
    return current === 'login' || current === 'data-protection' ? current : 'path';
  });

  async function chooseMacosKeychain(choice: string) {
    if (credentialBackendBusy) return;
    // The path option needs a path before it means anything.
    const value = choice === 'path' ? macosKeychainPath.trim() : choice;
    if (!value) return;
    credentialBackendBusy = true;
    try {
      await setMacosKeychain(value);
      credentialBackend = { ...credentialBackend, macosKeychain: value };
      window.dispatchEvent(new Event('crispdeck:credential-storage-changed'));
      invalidateClientCache();
      toast.success(i18n.t.settings.macosKeychain);
    } catch (e) {
      swallow('settings.macosKeychain', e);
      // The backend now says *why* — "there is no keychain at /foo, create it
      // with security create-keychain". Showing only the label would throw
      // away the one part the user can act on.
      const reason = String((e as Error)?.message ?? e).replace(/^Error:\s*/, '');
      toast.error(reason ? `${i18n.t.settings.macosKeychain}: ${reason}` : i18n.t.settings.macosKeychain);
    } finally {
      credentialBackendBusy = false;
    }
  }

  async function loadCredentialBackend() {
    credentialBackend = await getCredentialBackend();
    const current = credentialBackend.macosKeychain ?? '';
    // Seed the field so an existing path is visible rather than blank.
    if (current && current !== 'login' && current !== 'data-protection') {
      macosKeychainPath = current;
    }
  }

  async function chooseCredentialBackend(backend: 'keychain' | 'local') {
    if (credentialBackendBusy || credentialBackend.backend === backend) return;
    credentialBackendBusy = true;
    try {
      await setCredentialBackend(backend);
      credentialBackend = { ...credentialBackend, backend };
      window.dispatchEvent(new Event('crispdeck:credential-storage-changed'));
      invalidateClientCache();
    } catch (e) {
      swallow('settings.credentialBackend', e);
      toast.error(i18n.t.settings.credentialStorage);
    } finally {
      credentialBackendBusy = false;
    }
  }

  let webPushLoading = $state(false);
  let webPushError = $state('');
  let vapidKeyAvailable = $state(false);

  // Model manager
  let isTauri = $state(false);
  let crispasrAvailable = $state(false);
  let registryModels: Array<{ name: string; filename: string; approx_size: string; url: string }> = $state([]);

  onMount(async () => {
    // ... existing onMount runs loadAccounts
    // Check notification permission
    if (notifSupported()) {
      notifPermission = await getPermission();
    }

    // Check Web Push subscription status
    try {
      const sub = await getPushSubscription();
      webPushSubscribed = sub !== null;
      const resp = await fetch(apiUrl('/api/push/vapid-key'));
      vapidKeyAvailable = resp.ok;
    } catch (e) { swallow('settings.saveSttEngine', e); }

    // Check Tauri + CrispASR availability
    if (typeof (globalThis as any).__TAURI_INTERNALS__ !== 'undefined') {
      isTauri = true;
      try {
        const { invoke } = await import('@tauri-apps/api/core');
        crispasrAvailable = await invoke('asr_available') as boolean;
      } catch (e) { swallow('settings.saveSttEngine', e); }
      // Which secret store credentials go to. Failing to read it leaves the
      // safe default showing rather than an empty control.
      try {
        await loadCredentialBackend();
      } catch (e) { swallow('settings.loadCredentialBackend', e); }
    }
  });

  async function loadRegistry() {
    try {
      const { invoke } = await import('@tauri-apps/api/core');
      registryModels = await invoke('asr_list_models') as typeof registryModels;
    } catch (e) {
      error = `Failed to load registry: ${e}`;
    }
  }

  let altTextMode = $state<'off' | 'warn' | 'require'>(
    (localStorage.getItem('crispdeck-alt-text-mode') as any) ?? 'off'
  );

  function handleLanguageChange() {
    i18n.setLanguage(uiLanguage);
  }

  function saveTranslateConfig() {
    setTranslateConfig({
      provider: translateProvider,
      targetLang: translateLang,
      openaiBaseUrl: openaiBaseUrl || undefined,
      openaiApiKey: openaiApiKey || undefined,
      openaiModel: openaiModel || undefined,
      crispasrModel: crispasrModel || undefined,
      lingvaInstance: lingvaInstance || undefined,
      libreTranslateInstance: libreTranslateInstance || undefined,
      libreTranslateApiKey: libreTranslateApiKey || undefined,
    });
  }

  function handleAltTextModeChange() {
    writeString('crispdeck-alt-text-mode', altTextMode);
  }

  let hideEngagement = $state(localStorage.getItem('crispdeck-hide-engagement') === 'true');
  let compactPosts = $state(localStorage.getItem('crispdeck-compact-posts') === 'true');
  let wallabagUrl = $state(readString('crispdeck-wallabag-url', ''));
  let wallabagClientId = $state('');
  let wallabagClientSecret = $state('');
  let wallabagUsername = $state('');
  let wallabagPassword = $state('');
  let wallabagBusy = $state(false);
  let wallabagThumbnails = $state(readString('crispdeck-wallabag-thumbnails', 'true') !== 'false');
  function handleWallabagUrlChange() {
    try {
      const server = wallabagUrl.trim() ? normalizeWallabagServer(wallabagUrl) : '';
      if (!writeString('crispdeck-wallabag-url', server)) throw new Error('Could not save the Wallabag server address. Check browser storage and try again.');
      wallabagUrl = server;
      void refreshWallabagAvailability();
    } catch (e) { toast.error(e instanceof Error ? e.message : String(e)); }
  }
  async function connectWallabagAccount() {
    if (wallabagBusy) return;
    const credentials = { server: wallabagUrl, clientId: wallabagClientId, clientSecret: wallabagClientSecret, username: wallabagUsername, password: wallabagPassword };
    wallabagBusy = true;
    hideWallabagReader();
    try {
      const server = normalizeWallabagServer(credentials.server);
      // Ensure the routing preference is writable before obtaining a session.
      if (!writeString('crispdeck-wallabag-url', server)) throw new Error('Could not save the Wallabag server address. Check browser storage and try again.');
      wallabagUrl = await connectWallabag({ ...credentials, server });
      wallabagPassword = ''; wallabagClientSecret = '';
      if (await refreshWallabagAvailability()) toast.success(i18n.t.linkMenu.wallabagConnected);
      else toast.warning(i18n.t.wallabagReader.unavailable);
    } catch (e) { toast.error(e instanceof Error ? e.message : String(e)); }
    finally { wallabagBusy = false; }
  }
  async function disconnectWallabagAccount() {
    if (wallabagBusy) return;
    wallabagBusy = true;
    hideWallabagReader();
    try {
      await disconnectWallabag();
      wallabagPassword = ''; wallabagClientSecret = '';
      toast.success(i18n.t.linkMenu.wallabagDisconnected);
    }
    catch (e) {
      toast.error(e instanceof Error ? e.message : String(e));
      void refreshWallabagAvailability();
    }
    finally { wallabagBusy = false; }
  }
  let sideMedia = $state(localStorage.getItem('crispdeck-side-media') !== 'false');
  let mediaPreview = $state<'lightbox' | 'browser'>((localStorage.getItem('crispdeck-media-preview') as 'lightbox' | 'browser') || 'lightbox');
  let liveCounters = $state(localStorage.getItem('crispdeck-live-counters') === 'true');
  let feedCacheSize = $state(parseInt(localStorage.getItem('crispdeck-feed-cache-size') ?? '200'));

  // Display settings
  type FontFamily = 'system' | 'inter' | 'georgia' | 'mono';
  let fontFamily = $state<FontFamily>((localStorage.getItem('crispdeck-font-family') as FontFamily) || 'system');
  let fontSize = $state(parseInt(localStorage.getItem('crispdeck-font-size') ?? '14'));
  let lineSpacing = $state(parseFloat(localStorage.getItem('crispdeck-line-spacing') ?? '1.5'));
  let contentWidth = $state(parseInt(localStorage.getItem('crispdeck-content-width') ?? '0')); // 0 = auto
  let homeMode = $state<HomeMode>(getHomeMode());
  let density = $state<DensityMode>(getDensity());
  let mobileTabIconsOnly = $state(readString('crispdeck-mobile-tab-icons-only') === 'true');
  let compactFeedControls = $state(readString('crispdeck-compact-feed-controls') === 'true');

  const fontMap: Record<FontFamily, string> = {
    system: "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Oxygen, Ubuntu, sans-serif",
    inter: "'Inter', -apple-system, BlinkMacSystemFont, sans-serif",
    georgia: "Georgia, 'Times New Roman', serif",
    mono: "'SF Mono', 'Fira Code', 'Cascadia Code', monospace",
  };

  function applyDisplaySettings() {
    const root = document.documentElement;
    root.style.setProperty('--user-font-family', fontMap[fontFamily]);
    root.style.setProperty('--user-font-size', `${fontSize}px`);
    root.style.setProperty('--user-line-height', String(lineSpacing));
    if (contentWidth > 0) root.style.setProperty('--user-content-width', `${contentWidth}px`);
    else root.style.removeProperty('--user-content-width');
    writeString('crispdeck-font-family', fontFamily);
    writeString('crispdeck-font-size', String(fontSize));
    writeString('crispdeck-line-spacing', String(lineSpacing));
    writeString('crispdeck-content-width', String(contentWidth));
  }

  // Cache management
  let cacheStats = $state({ localStorage: 0, indexedDB: '' });
  async function calcCacheStats() {
    // localStorage size
    let lsSize = 0;
    for (let i = 0; i < localStorage.length; i++) {
      const key = localStorage.key(i);
      if (key) lsSize += (localStorage.getItem(key) ?? '').length;
    }
    cacheStats.localStorage = lsSize;
    // IndexedDB estimate
    if (navigator.storage?.estimate) {
      const est = await navigator.storage.estimate();
      cacheStats.indexedDB = formatBytes(est.usage ?? 0);
    }
  }
  function formatBytes(b: number): string {
    if (b < 1024) return `${b} B`;
    if (b < 1024 * 1024) return `${(b / 1024).toFixed(1)} KB`;
    return `${(b / (1024 * 1024)).toFixed(1)} MB`;
  }
  function purgeViewCache() {
    const keys = [];
    for (let i = 0; i < localStorage.length; i++) {
      const k = localStorage.key(i);
      if (k?.startsWith('crispdeck-vc-')) keys.push(k);
    }
    keys.forEach(k => removeKey(k));
    calcCacheStats();
  }
  async function purgeAllData() {
    if (!confirm(i18n.t.settings.purgeConfirm)) return;
    try { await clearSearchCache(); }
    catch (e) { swallow('settings.purgeSearchCache', e); toast.error(localSearch.t.operationFailed); }
    // Delete IndexedDB databases
    for (const name of ['crispdeck-archive', 'crispdeck-bookmarks', 'crispdeck-engagement', 'crispdeck-translations']) {
      try { indexedDB.deleteDatabase(name); } catch (e) { swallow('settings.purgeAllData', e); }
    }
    purgeViewCache();
    calcCacheStats();
  }
  function handleLiveCountersChange() {
    writeString('crispdeck-live-counters', String(liveCounters));
    jetstream.setEnabled(liveCounters);
  }

  // Tag groups
  let tagGroups: TagGroup[] = $state(listTagGroups());
  let newGroupName = $state('');
  let newGroupTags = $state('');

  // RSS feeds
  let rssFeeds: RssFeed[] = $state(listFeeds());
  let newFeedUrl = $state('');

  // Notification alerts
  const alertConfig = getAlertSettings();
  let alertSound = $state(alertConfig.soundEnabled);
  let alertDesktop = $state(alertConfig.desktopEnabled);
  function saveAlerts() { setAlertSettings({ soundEnabled: alertSound, desktopEnabled: alertDesktop }); }

  // Muted words
  let mutedWords: MutedWord[] = $state(listMutedWords());
  let showDebugLog = $state(false);
  let debugLogs: LogEntry[] = $state([]);
  let keywordSets: KeywordSet[] = $state(listKeywordSets());
  let newKeywordSetName = $state('');
  let newKeywordSetWords = $state('');
  let newMutedWord = $state('');
  let newMutedIsRegex = $state(false);

  // Server filters (Mastodon)
  let serverFilters: MastodonFilter[] = $state([]);
  let serverFilterLoading = $state(false);
  let mastodonClientForFilters: MastodonClient | null = $state(null);
  let newFilterTitle = $state('');
  let newFilterContexts: FilterContext[] = $state(['home']);
  let newFilterAction: 'warn' | 'hide' = $state('warn');
  let newFilterExpiry: number | null = $state(null);
  let newFilterKeywords = $state('');
  let newFilterWholeWord = $state(true);
  let filterSaving = $state(false);

  async function loadServerFilters() {
    if (!mastodonClientForFilters) return;
    serverFilterLoading = true;
    try {
      serverFilters = await mastodonClientForFilters.getFilters();
    } catch { serverFilters = []; }
    serverFilterLoading = false;
  }

  async function deleteServerFilter(id: string) {
    if (!mastodonClientForFilters) return;
    try {
      await mastodonClientForFilters.deleteFilter(id);
      serverFilters = serverFilters.filter(f => f.id !== id);
      invalidateFilterCache();
    } catch (e) { error = String(e); }
  }

  async function addServerFilter() {
    if (!mastodonClientForFilters || !newFilterTitle.trim() || !newFilterKeywords.trim()) return;
    filterSaving = true;
    try {
      const keywords = newFilterKeywords.split('\n').map(k => k.trim()).filter(Boolean);
      const params: CreateFilterParams = {
        title: newFilterTitle.trim(),
        context: newFilterContexts,
        filter_action: newFilterAction,
        expires_in: newFilterExpiry,
        keywords_attributes: keywords.map(k => ({ keyword: k, whole_word: newFilterWholeWord })),
      };
      const created = await mastodonClientForFilters.createFilter(params);
      serverFilters = [...serverFilters, created];
      invalidateFilterCache();
      newFilterTitle = '';
      newFilterKeywords = '';
      newFilterContexts = ['home'];
      newFilterAction = 'warn';
      newFilterExpiry = null;
      newFilterWholeWord = true;
    } catch (e) { error = String(e); }
    filterSaving = false;
  }

  function handleHideEngagementChange() {
    writeString('crispdeck-hide-engagement', String(hideEngagement));
    window.dispatchEvent(new Event('crispdeck:prefs-changed'));
  }

  let accounts: Account[] = $state([]);
  let loading = $state(true);
  let error = $state('');

  // Add Bluesky form
  let showBskyForm = $state(false);
  // OAuth cannot complete inside the Tauri webview (see bluesky-oauth.ts), so
  // the app opens on the method that actually works there rather than making
  // people discover the dead end themselves.
  // The app signs in through its own window or the system browser.
  const oauthAvailable = true;
  let oauthMode = $state<OAuthWindowMode>(getOAuthWindowMode());
  const oauthMobile = isMobile();
  const threadsSignIn = threadsSignInAvailable();
  let bskyAuthMode: 'app-password' | 'oauth' = $state(oauthAvailable ? 'oauth' : 'app-password');
  let bskyHandle = $state('');
  let bskyAppPassword = $state('');
  let bsky2faToken = $state('');
  let bskyNeeds2fa = $state(false);
  let bskyLoading = $state(false);

  // Add Mastodon form
  let showMastoForm = $state(false);
  let mastoInstance = $state('');
  let mastoLoading = $state(false);
  let mastoOAuthState: {
    auth_url: string;
    client_id: string;
    client_secret: string;
    redirect_uri: string;
    state: string;
  } | null = $state(null);

  onMount(loadAccounts);

  async function loadAccounts() {
    try {
      accounts = await listAccounts();
      // Initialize Mastodon client for server filters (use first Mastodon account)
      const mastoAcct = accounts.find(a => a.platform === 'mastodon');
      if (mastoAcct) {
        try {
          const credsJson = await getDecryptedCredentials(mastoAcct.id);
          const creds = JSON.parse(credsJson);
          const token = creds.access_token ?? creds.accessToken;
          if (token && mastoAcct.instance_url) {
            mastodonClientForFilters = new MastodonClient(mastoAcct.instance_url, token);
            loadServerFilters();
          }
        } catch { /* non-critical */ }
      }
    } catch (e) {
      error = String(e);
    } finally {
      loading = false;
    }
  }

  async function connectBlueskyOAuth() {
    if (!bskyHandle.trim()) return;
    bskyLoading = true;
    error = '';
    try {
      const handle = bskyHandle.trim().replace(/^@/, '');
      await startBlueskyOAuth(handle);
      // This redirects — execution stops here
    } catch (e) {
      error = String(e);
      bskyLoading = false;
    }
  }

  // The row's own spinner and a toast: the page-level error sits at the top of
  // Settings, out of sight of the account list, so a failure looked like the
  // button doing nothing.
  // A sign-in abandoned in the browser keeps waiting for its redirect for up
  // to five minutes; the button used to stay disabled all that time. A new
  // tap simply starts a new attempt, and only the newest one reports back.
  let reconnectingId = $state<number | null>(null);
  let reconnectAttempt = 0;
  async function reconnectBluesky(account: Account) {
    const attempt = ++reconnectAttempt;
    reconnectingId = account.id;
    try {
      await startBlueskyOAuth(account.handle.replace(/^@+/, ''));
    } catch (e) {
      if (attempt === reconnectAttempt) toast.error(e instanceof Error ? e.message : String(e));
    } finally {
      if (attempt === reconnectAttempt) reconnectingId = null;
    }
  }

  async function addBlueskyAccount() {
    if (!bskyHandle.trim() || !bskyAppPassword.trim()) return;
    bskyLoading = true;
    error = '';
    try {
      const credentials = JSON.stringify({ app_password: bskyAppPassword });
      const handle = bskyHandle.trim().replace(/^@/, '');

      // Verify credentials + fetch profile (with optional 2FA)
      const { BlueskyClient } = await import('$lib/api/bluesky');
      const testClient = new BlueskyClient(handle, bskyAppPassword);
      try {
        await testClient.login(bsky2faToken || undefined);
      } catch (loginErr: any) {
        // Check if 2FA is required
        const msg = String(loginErr);
        if (msg.includes('AuthFactorTokenRequired') || msg.includes('auth_factor')) {
          bskyNeeds2fa = true;
          bskyLoading = false;
          error = 'Two-factor authentication required. Check your email for the code and enter it below.';
          return;
        }
        throw loginErr;
      }
      const profile = await testClient.getProfile(handle);

      await dbAddAccount({
        platform: 'bluesky',
        handle: profile.handle ?? handle,
        display_name: profile.displayName,
        avatar_url: profile.avatar,
        did: profile.did,
        credentials,
        is_primary: accounts.filter(a => a.platform === 'bluesky').length === 0,
      });

      bskyHandle = '';
      bskyAppPassword = '';
      showBskyForm = false;
      invalidateClientCache();
      const wasFirst = accounts.length === 0;
      await loadAccounts();
      if (wasFirst && accounts.length > 0) { goto(`${base}/feed`); return; }
    } catch (e) {
      error = String(e);
    } finally {
      bskyLoading = false;
    }
  }

  async function handleStartMastodonOAuth() {
    if (!mastoInstance.trim()) return;
    mastoLoading = true;
    error = '';
    try {
      const instance = mastoInstance.trim().replace(/^https?:\/\//, '').replace(/\/$/, '');
      const instanceUrl = `https://${instance}`;

      mastoOAuthState = await dbStartOAuth(instanceUrl);

      // Store OAuth state so the callback page can complete the flow
      // Without this the callback page has nothing to finish the flow with.
      if (!writeJson('crispdeck-oauth-state', {
        instance_url: instanceUrl,
        client_id: mastoOAuthState!.client_id,
        client_secret: mastoOAuthState!.client_secret,
        redirect_uri: mastoOAuthState!.redirect_uri,
        state: mastoOAuthState!.state,
      })) {
        throw new Error('Could not store the sign-in state — browser storage is unavailable');
      }

      // Redirect to the Mastodon authorization page
      // The callback at /oauth/callback will complete the flow
      const callback = await runMastodonAuthorization(mastoOAuthState!, `${base}/oauth/callback`);
    if (callback) await goto(callback);
      return; // Page will unload
    } catch (e) {
      error = String(e);
    } finally {
      mastoLoading = false;
    }
  }

  async function removeAccount(id: number) {
    try {
      const acct = accounts.find((a) => a.id === id);
      if (acct?.platform === 'mastodon' && acct.instance_url) {
        // Best effort: an unreachable instance must not block removing it here.
        try {
          await revokeMastodonToken(acct.instance_url, JSON.parse(await getDecryptedCredentials(id)));
        } catch (e) { swallow('settings.revokeMastodonToken', e); }
      }
      await dbDeleteAccount(id);
      invalidateClientCache();
      await loadAccounts();
    } catch (e) {
      error = String(e);
    }
  }

  async function setPrimary(id: number) {
    try {
      await dbUpdateAccount({ id, is_primary: true });
      await loadAccounts();
    } catch (e) {
      error = String(e);
    }
  }

  // Add Threads form
  let showThreadsForm = $state(false);
  let threadsAdvanced = $state(false);
  let threadsTokenMode = $state(false);
  let threadsManualToken = $state('');
  let threadsClientId = $state('');
  let threadsClientSecret = $state('');
  let threadsLoading = $state(false);
  let threadsProxyAvailable = $state(false);

  // Check if server proxy is available on mount
  onMount(async () => {
    threadsProxyAvailable = await isThreadsAvailable();
    applyDisplaySettings();
    calcCacheStats();
  });

  async function handleStartThreadsOAuth() {
    threadsLoading = true;
    error = '';

    // Includes the mount point: on a project-page deployment the app lives
    // under /<repo>/, and an origin-only callback points at a path that
    // does not exist there.
    const redirectUri = threadsRedirectUri();
    const state = crypto.randomUUID();
    writeString('crispdeck-threads-oauth-state', state);

    try {
      if (threadsAdvanced && threadsClientId.trim() && threadsClientSecret.trim()) {
        // Advanced: use custom app credentials (direct flow)
        const authUrl = getThreadsAuthUrl(threadsClientId.trim(), redirectUri, state);
        if (isNative() && !isMobile()) {
          const query = await authorizeInWindow(authUrl, redirectUri);
          const code = threadsAuthorizationCode(query, state);
          const short = await exchangeCodeForToken(threadsClientId.trim(), threadsClientSecret.trim(), redirectUri, code);
          const token = await exchangeForLongLivedToken(threadsClientSecret.trim(), short.access_token);
          await finishThreadsConnection(token.access_token, String(short.user_id ?? token.user_id ?? ''));
          return;
        }
        setThreadsConfig({ client_id: threadsClientId.trim(), client_secret: threadsClientSecret.trim(), redirect_uri: redirectUri, useProxy: false });
        window.location.href = authUrl;
        return;
      }

      // Default: use server proxy
      const authUrl = await getProxyAuthUrl(redirectUri, state);
      if (!authUrl) {
        error = 'Threads proxy not configured on server. Set THREADS_CLIENT_ID and THREADS_CLIENT_SECRET in Vercel env vars, or use Advanced mode with your own Meta App credentials.';
        threadsLoading = false;
        return;
      }

      if (isNative() && !isMobile()) {
        const query = await authorizeInWindow(authUrl, redirectUri);
        const code = threadsAuthorizationCode(query, state);
        const result = await proxyExchangeToken(code, redirectUri);
        await finishThreadsConnection(result.access_token, result.user_id);
        return;
      }
      if (isNative()) throw new Error('Threads sign-in is not yet available in the mobile app.');
      setThreadsConfig({ redirect_uri: redirectUri, useProxy: true });
      window.location.href = authUrl;
    } catch (e) {
      error = String(e);
    } finally {
      threadsLoading = false;
    }
  }

  async function finishThreadsConnection(accessToken: string, userId: string) {
    const profile = await new ThreadsClient(accessToken, userId).getProfile();
    await dbAddAccount({ platform: 'threads', handle: `@${profile.username}`, display_name: profile.name || profile.username, avatar_url: profile.threads_profile_picture_url || undefined, credentials: JSON.stringify({ access_token: accessToken, user_id: userId || profile.id, connected_at: new Date().toISOString() }), is_primary: false });
    removeKey('crispdeck-threads-oauth-state');
    accounts = await listAccounts();
    showThreadsForm = false;
    threadsClientSecret = '';
  }

  async function handleThreadsManualToken() {
    if (!threadsManualToken.trim()) return;
    threadsLoading = true;
    error = '';
    try {
      const token = threadsManualToken.trim();
      // Use the same native-safe Graph transport as OAuth connections.
      const profile = await new ThreadsClient(token, 'me').getProfile();
      const userId = profile.id;

      // Store the account
      const credentials = JSON.stringify({
        access_token: token,
        user_id: userId,
        connected_at: new Date().toISOString(),
      });

      await dbAddAccount({
        platform: 'threads',
        handle: `@${profile.username}`,
        display_name: profile.name || profile.username,
        avatar_url: profile.threads_profile_picture_url || undefined,
        credentials,
        is_primary: false,
      });

      invalidateClientCache();
      accounts = await listAccounts();
      showThreadsForm = false;
      threadsManualToken = '';
      threadsTokenMode = false;
    } catch (e) {
      error = String(e);
    } finally {
      threadsLoading = false;
    }
  }

  const bskyAccounts = $derived(accounts.filter(a => a.platform === 'bluesky'));
  const mastoAccounts = $derived(accounts.filter(a => a.platform === 'mastodon'));
  const threadsAccounts = $derived(accounts.filter(a => a.platform === 'threads'));
</script>

<svelte:head><title>CrispDeck — Settings</title><meta name="description" content="Account management and app preferences" /></svelte:head>

<div class="p-6 max-w-3xl mx-auto">
  <div class="flex items-center gap-2 mb-4">
    <Settings size={24} />
    <h1 class="text-2xl font-bold">{i18n.t.settings.title}</h1>
  </div>

  <!-- Page-level tabs (Settings / Instance Info) -->
  <div class="flex items-center gap-1 mb-4">
    <a href="{base}/settings" class="px-4 py-2 text-sm font-medium border-b-2 border-[var(--color-primary)] text-[var(--color-text)]">{i18n.t.settings.title}</a>
    <a href="{base}/instance" class="px-4 py-2 text-sm font-medium border-b-2 border-transparent text-[var(--color-text-muted)] hover:text-[var(--color-text)]">{i18n.t.settings.instanceInfo}</a>
  </div>

  <!-- Settings section tabs -->
  <div class="flex gap-1 border-b border-[var(--color-border)] mb-6 overflow-x-auto">
    {#each tabs as tab}
      <button
        onclick={() => switchTab(tab.id)}
        class="px-4 py-2 text-sm whitespace-nowrap transition-colors
          {activeTab === tab.id ? 'text-[var(--color-primary-text)] border-b-2 border-[var(--color-primary)] font-medium' : 'text-[var(--color-text-muted)] hover:text-[var(--color-text)]'}"
      >
        {i18n.t.settings[tab.labelKey]}
      </button>
    {/each}
  </div>

  {#if error}
    <div class="mb-4 p-3 bg-red-900/50 border border-red-700 rounded-lg text-red-200 text-sm">
      {error}
      <button onclick={() => error = ''} class="ml-2 underline">dismiss</button>
    </div>
  {/if}

  {#if activeTab === 'account'}
  <!-- Bluesky Accounts -->
  <section class="mb-8">
    <div class="flex items-center justify-between mb-3">
      <h2 class="text-lg font-semibold flex items-center gap-2">
        <div class="w-3 h-3 rounded-full bg-[var(--color-bluesky)]"></div>
        {i18n.t.settings.blueskyAccounts}
      </h2>
      <button
        onclick={() => showBskyForm = !showBskyForm}
        class="flex items-center gap-1 px-3 py-1.5 text-sm bg-[var(--color-bluesky-strong)] hover:opacity-90 rounded-md transition-opacity"
      >
        <Plus size={14} />
        {i18n.t.settings.add}
      </button>
    </div>

    {#if showBskyForm}
      <div class="mb-4 p-4 bg-[var(--color-surface)] rounded-lg border border-[var(--color-border)]">
        <div class="space-y-3">
          <!-- Auth mode toggle -->
          <div class="flex items-center bg-[var(--color-bg)] rounded-lg border border-[var(--color-border)] p-0.5">
            <button
              onclick={() => bskyAuthMode = 'oauth'}
              disabled={!oauthAvailable}
              title={oauthAvailable ? undefined : OAUTH_UNAVAILABLE_IN_APP}
              class="flex-1 flex items-center justify-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-md transition-colors disabled:opacity-40 disabled:cursor-not-allowed {bskyAuthMode === 'oauth' ? 'bg-[var(--color-bluesky-strong)] text-white' : 'text-[var(--color-text-muted)]'}"
            >
              <Shield size={12} />
              {i18n.t.settings.oauthRecommended}
            </button>
            <button
              onclick={() => bskyAuthMode = 'app-password'}
              class="flex-1 px-3 py-1.5 text-xs font-medium rounded-md transition-colors {bskyAuthMode === 'app-password' ? 'bg-[var(--color-bluesky-strong)] text-white' : 'text-[var(--color-text-muted)]'}"
            >
              App Password
            </button>
          </div>

          <div>
            <label for="bsky-handle" class="block text-sm text-[var(--color-text-muted)] mb-1">{i18n.t.settings.handle}</label>
            <input
              id="bsky-handle"
              type="text"
              bind:value={bskyHandle}
              placeholder="your-handle.bsky.social"
              class="w-full px-3 py-2 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-sm text-[var(--color-text)] focus:outline-none focus:border-[var(--color-bluesky)]"
            />
          </div>

          {#if !oauthAvailable}
            <p class="text-xs text-[var(--color-text-muted)]">{OAUTH_UNAVAILABLE_IN_APP}</p>
          {/if}

          {#if bskyAuthMode === 'oauth'}
            <p class="text-xs text-[var(--color-text-muted)]">
              OAuth gives full access including DMs. You'll be redirected to Bluesky to authorize.
            </p>
            <div class="flex gap-2">
              <button
                onclick={connectBlueskyOAuth}
                disabled={bskyLoading || !bskyHandle.trim()}
                class="flex items-center gap-1 px-4 py-2 bg-[var(--color-bluesky-strong)] hover:opacity-90 rounded-md text-sm font-medium transition-opacity disabled:opacity-50"
              >
                {#if bskyLoading}<Loader2 size={14} class="animate-spin" />{/if}
                <Shield size={14} />
                {i18n.t.settings.connectOAuth}
              </button>
              <button onclick={() => showBskyForm = false} class="px-4 py-2 text-sm text-[var(--color-text-muted)]">{i18n.t.settings.cancel}</button>
            </div>
          {:else}
            <div>
              <label for="bsky-password" class="block text-sm text-[var(--color-text-muted)] mb-1">{i18n.t.settings.appPassword}</label>
              <input
                id="bsky-password"
                type="password"
                bind:value={bskyAppPassword}
                placeholder="xxxx-xxxx-xxxx-xxxx"
                class="w-full px-3 py-2 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-sm text-[var(--color-text)] focus:outline-none focus:border-[var(--color-bluesky)]"
              />
              <p class="mt-1 text-xs text-[var(--color-text-muted)]">
                {i18n.t.settings.appPasswordHint}
              </p>
            </div>
            {#if bskyNeeds2fa}
              <div>
                <label for="bsky-2fa" class="block text-sm text-[var(--color-text-muted)] mb-1">{i18n.t.settings.twoFactorCode}</label>
                <input
                  id="bsky-2fa"
                  type="text"
                  bind:value={bsky2faToken}
                  placeholder="XXXXX-XXXXX"
                  class="w-full px-3 py-2 bg-[var(--color-bg)] border border-yellow-600 rounded-md text-sm text-[var(--color-text)] focus:outline-none focus:border-yellow-400"
                />
              </div>
            {/if}
            <div class="flex gap-2">
              <button
                onclick={addBlueskyAccount}
                disabled={bskyLoading}
                class="flex items-center gap-1 px-4 py-2 bg-[var(--color-bluesky-strong)] hover:opacity-90 rounded-md text-sm font-medium transition-opacity disabled:opacity-50"
              >
                {#if bskyLoading}<Loader2 size={14} class="animate-spin" />{/if}
                Add Account
              </button>
              <button
                onclick={() => showBskyForm = false}
                class="px-4 py-2 text-sm text-[var(--color-text-muted)] hover:text-[var(--color-text)]"
              >
                {i18n.t.common.cancel}
              </button>
            </div>
          {/if}
        </div>
      </div>
    {/if}

    {#if bskyAccounts.length === 0}
      <p class="text-sm text-[var(--color-text-muted)] p-4 bg-[var(--color-surface)] rounded-lg border border-[var(--color-border)]">
        {i18n.t.settings.noBluesky}.
      </p>
    {:else}
      <div class="space-y-2">
        {#each bskyAccounts as account}
          <div class="flex items-center justify-between p-3 bg-[var(--color-surface)] rounded-lg border border-[var(--color-border)]">
            <div class="flex items-center gap-3">
              <AccountAvatar src={account.avatar_url} label={account.handle} platform="bluesky" />
              <div>
                <span class="text-sm font-medium">{account.handle}</span>
                {#if account.is_primary}
                  <span class="ml-2 text-xs text-yellow-400">★ {i18n.t.settings.primary}</span>
                {/if}
              </div>
            </div>
            <div class="flex items-center gap-1">
              {#if !account.is_primary}
                <button onclick={() => setPrimary(account.id)} title={i18n.t.settings.setAsPrimary} class="p-1.5 text-[var(--color-text-muted)] hover:text-yellow-400 transition-colors">
                  <Star size={14} />
                </button>
              {/if}
              <button onclick={() => reconnectBluesky(account)} title={i18n.t.settings.reconnectOAuth} aria-label={i18n.t.settings.reconnectOAuth} class="p-1.5 text-[var(--color-text-muted)] hover:text-[var(--color-bluesky)] transition-colors disabled:opacity-50">
                <RefreshCw size={14} class={reconnectingId === account.id ? 'animate-spin' : ''} />
              </button>
              <button onclick={() => removeAccount(account.id)} title={i18n.t.settings.removeAccount} class="p-1.5 text-[var(--color-text-muted)] hover:text-[var(--color-danger)] transition-colors">
                <Trash2 size={14} />
              </button>
            </div>
          </div>
        {/each}
      </div>
    {/if}
  </section>

  <!-- Mastodon Accounts -->
  <section class="mb-8">
    <div class="flex items-center justify-between mb-3">
      <h2 class="text-lg font-semibold flex items-center gap-2">
        <div class="w-3 h-3 rounded-full bg-[var(--color-mastodon)]"></div>
        {i18n.t.settings.mastodonAccounts}
      </h2>
      <button
        onclick={() => showMastoForm = !showMastoForm}
        class="flex items-center gap-1 px-3 py-1.5 text-sm bg-[var(--color-mastodon-strong)] hover:opacity-90 rounded-md transition-opacity"
      >
        <Plus size={14} />
        {i18n.t.settings.add}
      </button>
    </div>

    {#if showMastoForm}
      <div class="mb-4 p-4 bg-[var(--color-surface)] rounded-lg border border-[var(--color-border)]">
        <div class="space-y-3">
          <div>
            <label for="masto-instance" class="block text-sm text-[var(--color-text-muted)] mb-1">{i18n.t.settings.instance}</label>
            <input
              id="masto-instance"
              type="text"
              bind:value={mastoInstance}
              placeholder="mastodon.social"
              class="w-full px-3 py-2 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-sm text-[var(--color-text)] focus:outline-none focus:border-[var(--color-mastodon)]"
            />
          </div>
          <div class="flex gap-2">
            <button
              onclick={handleStartMastodonOAuth}
              disabled={mastoLoading}
              class="flex items-center gap-1 px-4 py-2 bg-[var(--color-mastodon-strong)] hover:opacity-90 rounded-md text-sm font-medium transition-opacity disabled:opacity-50"
            >
              {#if mastoLoading}<Loader2 size={14} class="animate-spin" />{/if}
              {#if mastoOAuthState}
                {i18n.t.settings.waitingAuth}
              {:else}
                {i18n.t.settings.authorizeOAuth}
              {/if}
            </button>
            <button
              onclick={() => { showMastoForm = false; mastoOAuthState = null; }}
              class="px-4 py-2 text-sm text-[var(--color-text-muted)] hover:text-[var(--color-text)]"
            >
              {i18n.t.common.cancel}
            </button>
          </div>
          {#if mastoOAuthState}
            <p class="text-xs text-[var(--color-text-muted)]">
              A browser window should open. Authorize the app, then return here.
            </p>
          {/if}
        </div>
      </div>
    {/if}

    {#if mastoAccounts.length === 0}
      <p class="text-sm text-[var(--color-text-muted)] p-4 bg-[var(--color-surface)] rounded-lg border border-[var(--color-border)]">
        {i18n.t.settings.noMastodon}.
      </p>
    {:else}
      <div class="space-y-2">
        {#each mastoAccounts as account}
          <div class="flex items-center justify-between p-3 bg-[var(--color-surface)] rounded-lg border border-[var(--color-border)]">
            <div class="flex items-center gap-3">
              <AccountAvatar src={account.avatar_url} label={account.handle} platform="mastodon" />
              <div>
                <span class="text-sm font-medium">{account.display_name || account.handle}</span>
                {#if account.handle.startsWith('@user@') || account.handle === '@user'}
                  <span class="ml-2 text-xs text-red-400 bg-red-900/30 px-1.5 py-0.5 rounded">{i18n.t.settings.setupIncomplete}</span>
                {:else}
                  <span class="text-xs text-[var(--color-text-muted)] ml-1">{account.handle}</span>
                {/if}
                {#if account.is_primary}
                  <span class="ml-2 text-xs text-yellow-400">★ {i18n.t.settings.primary}</span>
                {/if}
              </div>
            </div>
            <div class="flex items-center gap-1">
              {#if !account.is_primary}
                <button onclick={() => setPrimary(account.id)} title={i18n.t.settings.setAsPrimary} class="p-1.5 text-[var(--color-text-muted)] hover:text-yellow-400 transition-colors">
                  <Star size={14} />
                </button>
              {/if}
              <button onclick={() => removeAccount(account.id)} title={i18n.t.settings.removeAccount} class="p-1.5 text-[var(--color-text-muted)] hover:text-[var(--color-danger)] transition-colors">
                <Trash2 size={14} />
              </button>
            </div>
          </div>
        {/each}
      </div>
    {/if}
  </section>

  <!-- Threads Accounts -->
  <section class="mb-8">
    <div class="flex items-center justify-between mb-3">
      <h2 class="text-lg font-semibold flex items-center gap-2">
        <div class="w-3 h-3 rounded-full bg-[var(--color-threads,#000)]"></div>
        {i18n.t.settings.threadsAccounts}
      </h2>
      {#if threadsSignIn}
      <button
        onclick={() => showThreadsForm = !showThreadsForm}
        class="flex items-center gap-1 px-3 py-1.5 text-sm bg-[var(--color-threads,#000)] hover:opacity-90 rounded-md transition-opacity"
      >
        <Plus size={14} />
        {i18n.t.settings.add}
      </button>
      {/if}
    </div>

    {#if threadsSignIn && showThreadsForm}
      <div class="mb-4 p-4 bg-[var(--color-surface)] rounded-lg border border-[var(--color-border)]">
        <div class="space-y-3">
          {#if !threadsAdvanced && threadsProxyAvailable}
            <p class="text-xs text-[var(--color-text-muted)]">
              Connect your Threads account via OAuth. You'll be redirected to Threads to authorize.
            </p>
            <div class="flex gap-2">
              <button
                onclick={handleStartThreadsOAuth}
                disabled={threadsLoading}
                class="flex items-center gap-1 px-4 py-2 bg-[var(--color-primary)] hover:opacity-90 rounded-md text-sm font-medium transition-opacity disabled:opacity-50"
              >
                {#if threadsLoading}<Loader2 size={14} class="animate-spin" />{/if}
                <Shield size={14} />
                {i18n.t.settings.connectThreads}
              </button>
              <button
                onclick={() => showThreadsForm = false}
                class="px-4 py-2 text-sm text-[var(--color-text-muted)] hover:text-[var(--color-text)]"
              >
                {i18n.t.common.cancel}
              </button>
            </div>
            <button
              onclick={() => threadsAdvanced = true}
              class="text-[10px] text-[var(--color-text-muted)] hover:text-[var(--color-text)] underline"
            >
              {i18n.t.settings.threadsAdvanced}
            </button>
          {:else}
            <p class="text-xs text-[var(--color-text-muted)]">
              {#if !threadsProxyAvailable}Connect your Threads account using your own Meta Developer App credentials. {:else}Use your own Meta Developer App. {/if}Create one at
              <a href="https://developers.facebook.com" target="_blank" rel="noopener" class="underline">developers.facebook.com</a>
              with the Threads API product enabled. Add <code class="text-[10px] bg-[var(--color-bg)] px-1 rounded">{typeof window !== 'undefined' ? threadsRedirectUri() : ''}</code> as a redirect URI.
            </p>
            <div>
              <label for="threads-client-id" class="block text-sm text-[var(--color-text-muted)] mb-1">{i18n.t.settings.appId}</label>
              <input
                id="threads-client-id"
                type="text"
                bind:value={threadsClientId}
                placeholder="123456789..."
                class="w-full px-3 py-2 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-sm text-[var(--color-text)] focus:outline-none focus:border-[var(--color-primary)]"
              />
            </div>
            <div>
              <label for="threads-client-secret" class="block text-sm text-[var(--color-text-muted)] mb-1">{i18n.t.settings.appSecret}</label>
              <input
                id="threads-client-secret"
                type="password"
                bind:value={threadsClientSecret}
                placeholder="abc123..."
                class="w-full px-3 py-2 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-sm text-[var(--color-text)] focus:outline-none focus:border-[var(--color-primary)]"
              />
            </div>
            <div class="flex gap-2">
              <button
                onclick={handleStartThreadsOAuth}
                disabled={threadsLoading || !threadsClientId.trim() || !threadsClientSecret.trim()}
                class="flex items-center gap-1 px-4 py-2 bg-[var(--color-primary)] hover:opacity-90 rounded-md text-sm font-medium transition-opacity disabled:opacity-50"
              >
                {#if threadsLoading}<Loader2 size={14} class="animate-spin" />{/if}
                <Shield size={14} />
                Connect with Threads
              </button>
              <button
                onclick={() => showThreadsForm = false}
                class="px-4 py-2 text-sm text-[var(--color-text-muted)] hover:text-[var(--color-text)]"
              >
                {i18n.t.common.cancel}
              </button>
            </div>
            {#if threadsProxyAvailable}
              <button
                onclick={() => threadsAdvanced = false}
                class="text-[10px] text-[var(--color-text-muted)] hover:text-[var(--color-text)] underline"
              >
                {i18n.t.settings.backToSimple}
              </button>
            {/if}
          {/if}

          <!-- Manual token entry (works without redirect URI) -->
          <div class="border-t border-[var(--color-border)] pt-3 mt-3">
            <button
              onclick={() => threadsTokenMode = !threadsTokenMode}
              class="text-[10px] text-[var(--color-text-muted)] hover:text-[var(--color-text)] underline"
            >
              {threadsTokenMode ? 'Hide' : 'Paste access token manually'}
            </button>
            {#if threadsTokenMode}
              <div class="mt-2 space-y-2">
                <p class="text-[10px] text-[var(--color-text-muted)]">
                  {i18n.t.settings.generateTokenFrom} <a href="https://developers.facebook.com/apps/" target="_blank" rel="noopener" class="underline">{i18n.t.settings.metaDevPortal}</a>{i18n.t.settings.generateTokenPath}
                </p>
                <input
                  type="password"
                  bind:value={threadsManualToken}
                  placeholder={i18n.t.settings.pasteThreadsToken}
                  class="w-full px-3 py-2 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-sm text-[var(--color-text)] font-mono focus:outline-none focus:border-[var(--color-primary)]"
                />
                <button
                  onclick={handleThreadsManualToken}
                  disabled={threadsLoading || !threadsManualToken.trim()}
                  class="flex items-center gap-1 px-4 py-2 bg-[var(--color-primary)] hover:opacity-90 rounded-md text-sm font-medium transition-opacity disabled:opacity-50"
                >
                  {#if threadsLoading}<Loader2 size={14} class="animate-spin" />{/if}
                  Connect
                </button>
              </div>
            {/if}
          </div>
        </div>
      </div>
    {/if}

    {#if threadsAccounts.length === 0}
      <p class="text-sm text-[var(--color-text-muted)] p-4 bg-[var(--color-surface)] rounded-lg border border-[var(--color-border)]">
        {threadsSignIn ? 'No Threads accounts connected.' : i18n.t.settings.threadsMobileUnavailable}
      </p>
    {:else}
      <div class="space-y-2">
        {#each threadsAccounts as account}
          <div class="flex items-center justify-between p-3 bg-[var(--color-surface)] rounded-lg border border-[var(--color-border)]">
            <div class="flex items-center gap-3">
              <AccountAvatar src={account.avatar_url} label={account.handle} platform="threads" />
              <div>
                <span class="text-sm font-medium">{account.display_name || account.handle}</span>
                <span class="text-xs text-[var(--color-text-muted)] ml-1">{account.handle}</span>
                {#if account.is_primary}
                  <span class="ml-2 text-xs text-yellow-400">★ {i18n.t.settings.primary}</span>
                {/if}
              </div>
            </div>
            <div class="flex items-center gap-1">
              {#if !account.is_primary}
                <button onclick={() => setPrimary(account.id)} title={i18n.t.settings.setAsPrimary} class="p-1.5 text-[var(--color-text-muted)] hover:text-yellow-400 transition-colors">
                  <Star size={14} />
                </button>
              {/if}
              <button onclick={() => removeAccount(account.id)} title={i18n.t.settings.removeAccount} class="p-1.5 text-[var(--color-text-muted)] hover:text-[var(--color-danger)] transition-colors">
                <Trash2 size={14} />
              </button>
            </div>
          </div>
          <ThreadsFeedSources account={account.handle} />
        {/each}
      </div>
    {/if}
  </section>

  <!-- Wallabag (read-it-later; the Reader appears under Library once connected) -->
  <section class="mb-8">
    <h2 class="text-lg font-semibold mb-3">{i18n.t.settings.wallabagTitle}</h2>
    <div class="p-4 bg-[var(--color-surface)] rounded-lg border border-[var(--color-border)]">
      <div id="wallabag-settings">
        <label for="wallabag-url" class="text-sm text-[var(--color-text-muted)]">{i18n.t.linkMenu.wallabagInstance}</label>
        <input id="wallabag-url" type="url" bind:value={wallabagUrl} disabled={wallabagBusy} onchange={handleWallabagUrlChange} placeholder="https://wallabag.example.com" class="mt-1 w-full px-3 py-2 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-sm" />
        <p class="text-[10px] text-[var(--color-text-muted)]">{i18n.t.linkMenu.wallabagHint}</p>
        {#if $wallabagAvailability.status === 'ready'}
          <p class="mt-2 text-sm" role="status">{i18n.t.wallabagReader.connectedStatus}</p>
        {:else}
        <div class="grid gap-2 mt-2 sm:grid-cols-2">
          <label class="text-xs">{i18n.t.linkMenu.wallabagClientId}<input type="text" autocomplete="off" bind:value={wallabagClientId} disabled={wallabagBusy} class="mt-1 w-full px-3 py-2 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md" /></label>
          <label class="text-xs">{i18n.t.linkMenu.wallabagClientSecret}<input type="password" autocomplete="off" bind:value={wallabagClientSecret} disabled={wallabagBusy} class="mt-1 w-full px-3 py-2 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md" /></label>
          <label class="text-xs">{i18n.t.linkMenu.wallabagUsername}<input type="text" autocomplete="username" bind:value={wallabagUsername} disabled={wallabagBusy} class="mt-1 w-full px-3 py-2 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md" /></label>
          <label class="text-xs">{i18n.t.linkMenu.wallabagPassword}<input type="password" autocomplete="current-password" bind:value={wallabagPassword} disabled={wallabagBusy} class="mt-1 w-full px-3 py-2 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md" /></label>
        </div>
        {/if}
        <div class="flex gap-2 mt-2">
          {#if $wallabagAvailability.status !== 'ready'}<button disabled={wallabagBusy} onclick={connectWallabagAccount} class="px-3 py-2 rounded-md bg-[var(--color-primary)] text-white text-xs">{i18n.t.linkMenu.wallabagConnect}</button>{/if}
          <button disabled={wallabagBusy} onclick={disconnectWallabagAccount} class="px-3 py-2 rounded-md border border-[var(--color-border)] text-xs">{i18n.t.linkMenu.wallabagDisconnect}</button>
          {#if $wallabagAvailability.status === 'ready'}
            <a href="{base}/wallabag" class="px-3 py-2 rounded-md border border-[var(--color-border)] text-xs">{i18n.t.nav.wallabag}</a>
          {/if}
        </div>
      </div>

      <label class="flex items-center gap-2 text-sm mt-3">
        <input type="checkbox" bind:checked={wallabagThumbnails} onchange={() => writeString('crispdeck-wallabag-thumbnails', String(wallabagThumbnails))} />
        {i18n.t.wallabagReader.thumbnails}
      </label>
    </div>
  </section>

  {/if}

  {#if activeTab === 'appearance'}
  <!-- Appearance Preferences -->
  <section class="mb-8">
    <h2 class="text-lg font-semibold mb-3">{i18n.t.settings.preferences}</h2>
    <div class="space-y-4 p-4 bg-[var(--color-surface)] rounded-lg border border-[var(--color-border)]">
      <!-- UI Language -->
      <div class="flex items-center justify-between">
        <label for="ui-lang" class="text-sm text-[var(--color-text-muted)]">{i18n.t.settings.language}</label>
        <select
          id="ui-lang"
          bind:value={uiLanguage}
          onchange={handleLanguageChange}
          class="px-3 py-1.5 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-sm text-[var(--color-text)] focus:outline-none"
        >
          <option value="en">English</option>
          <option value="de">Deutsch</option>
          <option value="fr">Français</option>
          <option value="es">Español</option>
          <option value="ja">日本語</option>
          <option value="pt">Português</option>
          <option value="zh">中文</option>
          <option value="ar">العربية</option>
        </select>
      </div>

      <!-- Homepage mode -->
      <div class="flex items-center justify-between">
        <label for="home-mode" class="text-sm text-[var(--color-text-muted)]">{i18n.t.settings.homepage}</label>
        <select
          id="home-mode"
          value={homeMode}
          onchange={(e) => { homeMode = (e.target as HTMLSelectElement).value as HomeMode; setHomeMode(homeMode); }}
          class="px-3 py-1.5 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-sm text-[var(--color-text)] focus:outline-none"
        >
          <option value="dashboard">{i18n.t.settings.homeDashboard}</option>
          <option value="feed">{i18n.t.settings.homeFeed}</option>
          <option value="deck">{i18n.t.settings.homeDeck}</option>
        </select>
      </div>

      <!-- Hide engagement counts -->
      <div class="flex items-center justify-between">
        <label for="compact-feed-controls" class="text-sm text-[var(--color-text-muted)]">{i18n.t.settings.compactFeedControls}</label>
        <input id="compact-feed-controls" type="checkbox" bind:checked={compactFeedControls}
          onchange={() => { writeString('crispdeck-compact-feed-controls', String(compactFeedControls)); window.dispatchEvent(new Event('crispdeck:prefs-changed')); }}
          class="w-4 h-4 accent-[var(--color-primary)]" />
      </div>
      <div class="flex items-center justify-between">
        <label for="mobile-tab-icons-only" class="text-sm text-[var(--color-text-muted)]">{i18n.t.settings.mobileTabIconsOnly}</label>
        <input id="mobile-tab-icons-only" type="checkbox" bind:checked={mobileTabIconsOnly}
          onchange={() => { writeString('crispdeck-mobile-tab-icons-only', String(mobileTabIconsOnly)); window.dispatchEvent(new Event('crispdeck:prefs-changed')); }}
          class="w-4 h-4 accent-[var(--color-primary)]" />
      </div>

      <div class="flex items-center justify-between">
        <label for="hide-engagement" class="text-sm text-[var(--color-text-muted)]">{i18n.t.settings.hideEngagement}</label>
        <input
          id="hide-engagement"
          type="checkbox"
          bind:checked={hideEngagement}
          onchange={handleHideEngagementChange}
          class="w-4 h-4 accent-[var(--color-primary)]"
        />
      </div>

      <!-- Compact posts -->
      <div class="flex items-center justify-between">
        <div>
          <label for="compact-posts" class="text-sm text-[var(--color-text-muted)]">{i18n.t.settings.compactPosts}</label>
          <p class="text-[10px] text-[var(--color-text-muted)]">{i18n.t.settings.compactPostsHint}</p>
        </div>
        <input
          id="compact-posts"
          type="checkbox"
          bind:checked={compactPosts}
          onchange={() => { writeString('crispdeck-compact-posts', String(compactPosts)); window.dispatchEvent(new Event('crispdeck:prefs-changed')); }}
          class="w-4 h-4 accent-[var(--color-primary)]"
        />
      </div>

      <!-- Media preview mode -->
      <div class="flex items-center justify-between">
        <div>
          <label for="side-media" class="text-sm text-[var(--color-text-muted)]">{i18n.t.settings.sideMedia}</label>
          <p class="text-[10px] text-[var(--color-text-muted)]">{i18n.t.settings.sideMediaHint}</p>
        </div>
        <input id="side-media" type="checkbox" bind:checked={sideMedia}
          onchange={() => { writeString('crispdeck-side-media', String(sideMedia)); document.documentElement.dataset.sideMedia = String(sideMedia); }}
          class="w-4 h-4 accent-[var(--color-primary)]" />
      </div>

      <div class="flex items-center justify-between">
        <div>
          <label for="media-preview" class="text-sm text-[var(--color-text-muted)]">{i18n.t.settings.mediaPreview}</label>
          <p class="text-[10px] text-[var(--color-text-muted)]">{i18n.t.settings.mediaPreviewHint}</p>
        </div>
        <select
          id="media-preview"
          bind:value={mediaPreview}
          onchange={() => { writeString('crispdeck-media-preview', mediaPreview); window.dispatchEvent(new Event('crispdeck:prefs-changed')); }}
          class="px-2 py-1 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-xs text-[var(--color-text)]"
        >
          <option value="lightbox">{i18n.t.settings.mediaPreviewLightbox}</option>
          <option value="browser">{i18n.t.settings.mediaPreviewBrowser}</option>
        </select>
      </div>

      <!-- Display density -->
      <div class="flex items-center justify-between">
        <div>
          <label for="density-mode" class="text-sm text-[var(--color-text-muted)]">{i18n.t.settings.displayDensity}</label>
          <p class="text-[10px] text-[var(--color-text-muted)]">{i18n.t.settings.densityDesc}</p>
        </div>
        <select
          id="density-mode"
          bind:value={density}
          onchange={() => { saveDensity(density); applyDensity(density); }}
          class="px-3 py-1.5 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-sm text-[var(--color-text)] focus:outline-none"
        >
          {#each getDensityOptions() as opt}
            <option value={opt.mode}>{opt.label}</option>
          {/each}
        </select>
      </div>

      <!-- Display settings -->
      <div class="border-t border-[var(--color-border)] pt-3 mt-3">
        <h3 class="text-sm font-medium mb-2">{i18n.t.settings.displayHeading}</h3>

        <div class="space-y-3">
          <div class="flex items-center justify-between">
            <label for="font-family" class="text-xs text-[var(--color-text-muted)]">{i18n.t.settings.font}</label>
            <select id="font-family" bind:value={fontFamily} onchange={applyDisplaySettings} class="px-2 py-1 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-xs text-[var(--color-text)]">
              <option value="system">{i18n.t.settings.systemDefault}</option>
              <option value="inter">Inter</option>
              <option value="georgia">Georgia (serif)</option>
              <option value="mono">Monospace</option>
            </select>
          </div>

          <div class="flex items-center justify-between">
            <label for="font-size" class="text-xs text-[var(--color-text-muted)]">{settingsCopy.fontSizeValue.replace('{value}', String(fontSize))}</label>
            <input id="font-size" type="range" min="11" max="20" step="1" bind:value={fontSize} oninput={applyDisplaySettings} class="w-28 accent-[var(--color-primary)]" />
          </div>

          <div class="flex items-center justify-between">
            <label for="line-spacing" class="text-xs text-[var(--color-text-muted)]">{settingsCopy.lineSpacingValue.replace('{value}', lineSpacing.toFixed(1))}</label>
            <input id="line-spacing" type="range" min="1.0" max="2.2" step="0.1" bind:value={lineSpacing} oninput={applyDisplaySettings} class="w-28 accent-[var(--color-primary)]" />
          </div>

          <div class="flex items-center justify-between">
            <label for="content-width" class="text-xs text-[var(--color-text-muted)]">{contentWidth > 0 ? settingsCopy.maxWidthValue.replace('{value}', String(contentWidth)) : settingsCopy.maxWidthAuto}</label>
            <input id="content-width" type="range" min="0" max="1200" step="100" bind:value={contentWidth} oninput={applyDisplaySettings} class="w-28 accent-[var(--color-primary)]" />
          </div>
        </div>
      </div>
    </div>
  </section>
  {/if}

  {#if activeTab === 'content'}
  <!-- Muted Words -->
  <section class="mb-8">
    <h2 class="text-lg font-semibold mb-3 flex items-center gap-2">
      <EyeOff size={18} />
      {i18n.t.settings.mutedWordsTitle}
    </h2>
    <div class="space-y-3 p-4 bg-[var(--color-surface)] rounded-lg border border-[var(--color-border)]">
      <p class="text-[11px] text-[var(--color-text-muted)]">{i18n.t.settings.mutedWordsHint}</p>

      {#if mutedWords.length > 0}
        <div class="space-y-1">
          {#each mutedWords as word}
            <div class="flex items-center justify-between p-2 bg-[var(--color-bg)] rounded-md {!word.enabled ? 'opacity-50' : ''}">
              <div class="flex items-center gap-2 min-w-0">
                <button onclick={() => { mutedWords = toggleMutedWord(word.id); }} class="text-[var(--color-text-muted)] hover:text-[var(--color-text)]" aria-label={i18n.t.common.toggleActive}>
                  <EyeOff size={12} />
                </button>
                <span class="text-sm truncate">{word.value}</span>
                {#if word.isRegex}
                  <span class="text-[9px] px-1 py-0.5 bg-yellow-900/30 text-yellow-400 rounded">regex</span>
                {/if}
              </div>
              <button
                onclick={() => { mutedWords = removeMutedWord(word.id); }}
                class="text-[var(--color-text-muted)] hover:text-[var(--color-danger)] p-1 flex-shrink-0"
               aria-label={i18n.t.common.remove}>
                <Trash2 size={12} />
              </button>
            </div>
          {/each}
        </div>
      {/if}

      <div class="flex gap-2">
        <input
          type="text"
          bind:value={newMutedWord}
          placeholder={i18n.t.settings.mutedWordPlaceholder}
          class="flex-1 px-2 py-1.5 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-xs text-[var(--color-text)] focus:outline-none"
          onkeydown={(e) => { if (e.key === 'Enter' && newMutedWord.trim()) { mutedWords = addMutedWord(newMutedWord.trim(), newMutedIsRegex); newMutedWord = ''; } }}
        />
        <label class="flex items-center gap-1 text-[10px] text-[var(--color-text-muted)] cursor-pointer whitespace-nowrap">
          <input type="checkbox" bind:checked={newMutedIsRegex} class="w-3 h-3 accent-[var(--color-primary)]" />
          regex
        </label>
        <button
          onclick={() => {
            if (newMutedWord.trim()) {
              mutedWords = addMutedWord(newMutedWord.trim(), newMutedIsRegex);
              newMutedWord = '';
            }
          }}
          disabled={!newMutedWord.trim()}
          class="px-3 py-1.5 text-xs bg-[var(--color-primary)] text-white rounded-md disabled:opacity-30"
         aria-label={i18n.t.common.add}>
          <Plus size={12} />
        </button>
      </div>
    </div>
  </section>

  <!-- Server Filters (Mastodon) -->
  {#if mastodonClientForFilters}
  <section class="mb-8">
    <h2 class="text-lg font-semibold mb-3 flex items-center gap-2">
      <Shield size={18} />
      {i18n.t.settings.serverFiltersTitle}
    </h2>
    <div class="space-y-3 p-4 bg-[var(--color-surface)] rounded-lg border border-[var(--color-border)]">
      <p class="text-[11px] text-[var(--color-text-muted)]">{i18n.t.settings.serverFiltersHint}</p>

      {#if serverFilterLoading}
        <div class="flex items-center gap-2 text-sm text-[var(--color-text-muted)]">
          <Loader2 size={14} class="animate-spin" />
          Loading...
        </div>
      {:else if serverFilters.length > 0}
        <div class="space-y-1">
          {#each serverFilters as filter}
            <div class="flex items-center justify-between p-2 bg-[var(--color-bg)] rounded-md {isFilterExpired(filter) ? 'opacity-50' : ''}">
              <div class="flex-1 min-w-0">
                <div class="flex items-center gap-2">
                  <span class="text-sm font-medium truncate" title={filter.title}>{filter.title === 'Graze filtered hashtags' ? settingsCopy.grazeFilteredHashtags : filter.title}</span>
                  <span class="text-[9px] px-1 py-0.5 rounded {filter.filter_action === 'hide' ? 'bg-red-900/30 text-red-400' : 'bg-yellow-900/30 text-yellow-400'}">
                    {filter.filter_action === 'hide' ? i18n.t.settings.serverFilterActionHide : i18n.t.settings.serverFilterActionWarn}
                  </span>
                  {#if isFilterExpired(filter)}
                    <span class="text-[9px] px-1 py-0.5 bg-gray-800 text-gray-400 rounded">{i18n.t.settings.serverFilterExpired}</span>
                  {/if}
                </div>
                <div class="flex gap-1 mt-0.5 flex-wrap">
                  {#each filter.context as ctx}
                    <span class="text-[9px] px-1 py-0.5 bg-[var(--color-surface)] text-[var(--color-text-muted)] rounded">{({ home: i18n.t.settings.serverFilterContextHome, notifications: i18n.t.settings.serverFilterContextNotifications, thread: i18n.t.settings.serverFilterContextThread, public: i18n.t.settings.serverFilterContextPublic, account: i18n.t.settings.serverFilterContextAccount } as Record<string, string>)[ctx] ?? ctx}</span>
                  {/each}
                  <span class="text-[9px] text-[var(--color-text-muted)]">
                    {(filter.keywords.length === 1 ? i18n.t.settings.serverFilterKeywordOne : i18n.t.settings.serverFilterKeywordCount).replace('{count}', String(filter.keywords.length))}
                  </span>
                  {#if filter.expires_at}
                    <span class="text-[9px] text-[var(--color-text-muted)]">
                      {i18n.t.settings.serverFilterExpiry}: {new Date(filter.expires_at).toLocaleString()}
                    </span>
                  {/if}
                </div>
              </div>
              <button
                onclick={() => deleteServerFilter(filter.id)}
                class="text-[var(--color-text-muted)] hover:text-[var(--color-danger)] p-1 flex-shrink-0"
               aria-label={i18n.t.common.remove}>
                <Trash2 size={12} />
              </button>
            </div>
          {/each}
        </div>
      {:else}
        <p class="text-xs text-[var(--color-text-muted)]">{i18n.t.settings.serverFilterNoFilters}</p>
      {/if}

      <!-- Add filter form -->
      <div class="space-y-2 pt-2 border-t border-[var(--color-border)]">
        <input
          type="text"
          bind:value={newFilterTitle}
          placeholder={i18n.t.settings.serverFilterTitle}
          class="w-full px-2 py-1.5 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-xs text-[var(--color-text)] focus:outline-none"
        />
        <div class="flex flex-wrap gap-2">
          <span class="text-[10px] text-[var(--color-text-muted)]">{i18n.t.settings.serverFilterContexts}:</span>
          {#each ['home', 'notifications', 'thread', 'public', 'account'] as ctx}
            <label class="flex items-center gap-1 text-[10px] text-[var(--color-text-muted)] cursor-pointer">
              <input
                type="checkbox"
                checked={newFilterContexts.includes(ctx as FilterContext)}
                onchange={() => {
                  const c = ctx as FilterContext;
                  if (newFilterContexts.includes(c)) {
                    newFilterContexts = newFilterContexts.filter(x => x !== c);
                  } else {
                    newFilterContexts = [...newFilterContexts, c];
                  }
                }}
                class="w-3 h-3 accent-[var(--color-primary)]"
              />
              {i18n.t.settings[`serverFilterContext${ctx.charAt(0).toUpperCase() + ctx.slice(1)}` as keyof typeof i18n.t.settings] || ctx}
            </label>
          {/each}
        </div>
        <div class="flex gap-4">
          <div class="flex items-center gap-2">
            <span class="text-[10px] text-[var(--color-text-muted)]">{i18n.t.settings.serverFilterAction}:</span>
            <label class="flex items-center gap-1 text-[10px] text-[var(--color-text-muted)] cursor-pointer">
              <input type="radio" bind:group={newFilterAction} value="warn" class="w-3 h-3 accent-[var(--color-primary)]" />
              {i18n.t.settings.serverFilterActionWarn}
            </label>
            <label class="flex items-center gap-1 text-[10px] text-[var(--color-text-muted)] cursor-pointer">
              <input type="radio" bind:group={newFilterAction} value="hide" class="w-3 h-3 accent-[var(--color-primary)]" />
              {i18n.t.settings.serverFilterActionHide}
            </label>
          </div>
        </div>
        <div class="flex gap-2 items-center">
          <span class="text-[10px] text-[var(--color-text-muted)]">{i18n.t.settings.serverFilterExpiry}:</span>
          <select
            bind:value={newFilterExpiry}
            class="px-2 py-1 bg-[var(--color-bg)] border border-[var(--color-border)] rounded text-xs text-[var(--color-text)]"
          >
            <option value={null}>{i18n.t.settings.serverFilterExpiryNever}</option>
            <option value={1800}>{i18n.t.settings.serverFilterExpiry30m}</option>
            <option value={3600}>{i18n.t.settings.serverFilterExpiry1h}</option>
            <option value={21600}>{i18n.t.settings.serverFilterExpiry6h}</option>
            <option value={43200}>{i18n.t.settings.serverFilterExpiry12h}</option>
            <option value={86400}>{i18n.t.settings.serverFilterExpiry1d}</option>
            <option value={604800}>{i18n.t.settings.serverFilterExpiry1w}</option>
          </select>
        </div>
        <textarea
          bind:value={newFilterKeywords}
          placeholder={i18n.t.settings.serverFilterKeywords}
          rows="3"
          class="w-full px-2 py-1.5 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-xs text-[var(--color-text)] focus:outline-none resize-y"
        ></textarea>
        <div class="flex items-center justify-between">
          <label class="flex items-center gap-1 text-[10px] text-[var(--color-text-muted)] cursor-pointer">
            <input type="checkbox" bind:checked={newFilterWholeWord} class="w-3 h-3 accent-[var(--color-primary)]" />
            {i18n.t.settings.serverFilterWholeWord}
          </label>
          <button
            onclick={addServerFilter}
            disabled={!newFilterTitle.trim() || !newFilterKeywords.trim() || newFilterContexts.length === 0 || filterSaving}
            class="px-3 py-1.5 text-xs bg-[var(--color-primary)] text-white rounded-md disabled:opacity-30 flex items-center gap-1"
          >
            {#if filterSaving}<Loader2 size={10} class="animate-spin" />{/if}
            {i18n.t.settings.serverFilterAdd}
          </button>
        </div>
      </div>
    </div>
  </section>
  {/if}

  <!-- Tag Groups -->
  <section class="mb-8">
    <h2 class="text-lg font-semibold mb-3">{i18n.t.settings.tagGroupsTitle}</h2>
    <div class="space-y-3 p-4 bg-[var(--color-surface)] rounded-lg border border-[var(--color-border)]">
      <p class="text-[11px] text-[var(--color-text-muted)]">{i18n.t.settings.tagGroupsHint}</p>

      {#if tagGroups.length > 0}
        <div class="space-y-2">
          {#each tagGroups as group}
            <div class="flex items-center justify-between p-2 bg-[var(--color-bg)] rounded-md">
              <div>
                <span class="text-sm font-medium">{group.name}</span>
                <span class="text-[10px] text-[var(--color-text-muted)] ml-2">{group.tags.map(t => `#${t}`).join(' ')}</span>
              </div>
              <button
                onclick={() => { deleteTagGroup(group.id); tagGroups = listTagGroups(); }}
                class="text-[var(--color-text-muted)] hover:text-[var(--color-danger)] p-1"
               aria-label={i18n.t.common.remove}>
                <Trash2 size={12} />
              </button>
            </div>
          {/each}
        </div>
      {/if}

      <div class="flex gap-2">
        <input
          type="text"
          bind:value={newGroupName}
          placeholder={i18n.t.settings.groupName}
          class="flex-1 px-2 py-1.5 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-xs text-[var(--color-text)] focus:outline-none"
        />
        <input
          type="text"
          bind:value={newGroupTags}
          placeholder="tag1, tag2, tag3"
          class="flex-2 px-2 py-1.5 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-xs text-[var(--color-text)] focus:outline-none"
        />
        <button
          onclick={() => {
            if (newGroupName.trim() && newGroupTags.trim()) {
              saveTagGroup({ name: newGroupName.trim(), tags: newGroupTags.split(',').map(t => t.trim().replace(/^#/, '')).filter(Boolean) });
              tagGroups = listTagGroups();
              newGroupName = '';
              newGroupTags = '';
            }
          }}
          disabled={!newGroupName.trim() || !newGroupTags.trim()}
          class="px-3 py-1.5 text-xs bg-[var(--color-primary)] text-white rounded-md disabled:opacity-30"
         aria-label={i18n.t.common.add}>
          <Plus size={12} />
        </button>
      </div>
    </div>
  </section>

  <!-- RSS Feeds -->
  <section class="mb-8">
    <h2 class="text-lg font-semibold mb-3">{i18n.t.settings.rssFeedsTitle}</h2>
    <div class="space-y-3 p-4 bg-[var(--color-surface)] rounded-lg border border-[var(--color-border)]">
      <p class="text-[11px] text-[var(--color-text-muted)]">{i18n.t.settings.rssFeedsHint}</p>

      {#if rssFeeds.length > 0}
        <div class="space-y-2">
          {#each rssFeeds as feed}
            <div class="flex items-center justify-between p-2 bg-[var(--color-bg)] rounded-md">
              <div class="min-w-0">
                <span class="text-sm font-medium">{feed.title}</span>
                <span class="text-[10px] text-[var(--color-text-muted)] block truncate">{feed.url}</span>
              </div>
              <button
                onclick={async () => {
                  try { await removeFeed(feed.id); rssFeeds = listFeeds(); }
                  catch (error) { toast.error(error instanceof Error ? error.message : String(error)); }
                }}
                class="text-[var(--color-text-muted)] hover:text-[var(--color-danger)] p-1 flex-shrink-0"
               aria-label={i18n.t.common.remove}>
                <Trash2 size={12} />
              </button>
            </div>
          {/each}
        </div>
      {/if}

      <div class="flex gap-2">
        <input
          type="url"
          bind:value={newFeedUrl}
          placeholder="https://example.com/feed.xml"
          class="flex-1 px-2 py-1.5 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-xs text-[var(--color-text)] focus:outline-none"
        />
        <button
          onclick={() => {
            if (newFeedUrl.trim()) {
              try { addFeed(newFeedUrl.trim()); rssFeeds = listFeeds(); newFeedUrl = ''; } catch (e) { swallow('settings:L1537', e); }
            }
          }}
          disabled={!newFeedUrl.trim()}
          class="px-3 py-1.5 text-xs bg-[var(--color-primary)] text-white rounded-md disabled:opacity-30"
         aria-label={i18n.t.common.add}>
          <Plus size={12} />
        </button>
      </div>

      <label class="flex items-center gap-2 text-xs text-[var(--color-text-muted)] cursor-pointer">
        <input
          type="file"
          accept=".opml,.xml"
          class="hidden"
          onchange={(e) => {
            const file = (e.target as HTMLInputElement).files?.[0];
            if (file) {
              const reader = new FileReader();
              reader.onload = () => {
                const imported = importOPML(reader.result as string);
                rssFeeds = listFeeds();
                alert(`Imported ${imported.length} feeds.`);
              };
              reader.readAsText(file);
            }
          }}
        />
        {i18n.t.settings.importOPML}
      </label>
    </div>
  </section>

  <LocalSearchSettings />

  <!-- Feed cache size (Content tab) -->
  <section class="mb-8">
    <h2 class="text-lg font-semibold mb-3">{i18n.t.settings.feedCache}</h2>
    <div class="space-y-3 p-4 bg-[var(--color-surface)] rounded-lg border border-[var(--color-border)]">
      <div class="flex items-center justify-between">
        <div>
          <label for="feed-cache-size" class="text-xs text-[var(--color-text-muted)]">{settingsCopy.feedCacheSizeValue.replace('{count}', String(feedCacheSize))}</label>
          <p class="text-[10px] text-[var(--color-text-muted)]">{i18n.t.settings.feedCacheDesc}</p>
        </div>
        <input id="feed-cache-size" type="range" min="50" max="500" step="50" bind:value={feedCacheSize}
          oninput={() => writeString('crispdeck-feed-cache-size', String(feedCacheSize))}
          class="w-28 accent-[var(--color-primary)]" />
      </div>
    </div>
  </section>
  {/if}

  {#if activeTab === 'compose'}
  <!-- Alt text enforcement -->
  <section class="mb-8">
    <h2 class="text-lg font-semibold mb-3">{i18n.t.settings.altTextMode}</h2>
    <div class="space-y-3 p-4 bg-[var(--color-surface)] rounded-lg border border-[var(--color-border)]">
      <div class="flex items-center justify-between">
        <label for="alt-text-mode" class="text-sm text-[var(--color-text-muted)]">{i18n.t.settings.altTextMode}</label>
        <select
          id="alt-text-mode"
          bind:value={altTextMode}
          onchange={handleAltTextModeChange}
          class="px-3 py-1.5 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-sm text-[var(--color-text)] focus:outline-none"
        >
          <option value="off">{i18n.t.settings.altTextOff}</option>
          <option value="warn">{i18n.t.settings.altTextWarn}</option>
          <option value="require">{i18n.t.settings.altTextRequire}</option>
        </select>
      </div>
    </div>
  </section>

  <!-- Translation -->
  <section class="mb-8">
    <h2 class="text-lg font-semibold mb-3">{i18n.t.settings.translateTarget}</h2>
    <div class="space-y-4 p-4 bg-[var(--color-surface)] rounded-lg border border-[var(--color-border)]">
      <!-- Provider -->
      <div>
        <span id="translate-provider-label" class="block text-sm text-[var(--color-text-muted)] mb-2">{i18n.t.settings.translationProvider}</span>
        <div role="group" aria-labelledby="translate-provider-label" class="flex flex-wrap items-center gap-0.5 bg-[var(--color-bg)] rounded-lg border border-[var(--color-border)] p-0.5">
          <button
            onclick={() => { translateProvider = 'lingva'; saveTranslateConfig(); }}
            class="flex-1 px-2 py-1.5 text-xs font-medium rounded-md transition-colors {translateProvider === 'lingva' ? 'bg-[var(--color-primary)] text-white' : 'text-[var(--color-text-muted)]'}"
          >
            Lingva
          </button>
          <button
            onclick={() => { translateProvider = 'libretranslate'; saveTranslateConfig(); }}
            class="flex-1 px-2 py-1.5 text-xs font-medium rounded-md transition-colors {translateProvider === 'libretranslate' ? 'bg-[var(--color-primary)] text-white' : 'text-[var(--color-text-muted)]'}"
          >
            LibreTranslate
          </button>
          <button
            onclick={() => { translateProvider = 'mymemory'; saveTranslateConfig(); }}
            class="flex-1 px-2 py-1.5 text-xs font-medium rounded-md transition-colors {translateProvider === 'mymemory' ? 'bg-[var(--color-primary)] text-white' : 'text-[var(--color-text-muted)]'}"
          >
            MyMemory
          </button>
          <button
            onclick={() => { translateProvider = 'openai'; saveTranslateConfig(); }}
            class="flex-1 px-2 py-1.5 text-xs font-medium rounded-md transition-colors {translateProvider === 'openai' ? 'bg-[var(--color-primary)] text-white' : 'text-[var(--color-text-muted)]'}"
          >
            BYOK
          </button>
          <button
            onclick={() => { translateProvider = 'crispasr'; saveTranslateConfig(); }}
            class="flex-1 px-2 py-1.5 text-xs font-medium rounded-md transition-colors {translateProvider === 'crispasr' ? 'bg-[var(--color-primary)] text-white' : 'text-[var(--color-text-muted)]'}"
          >
            CrispASR
          </button>
        </div>
      </div>

      <!-- Target language -->
      <div class="flex items-center justify-between">
        <label for="translate-lang" class="text-sm text-[var(--color-text-muted)]">{i18n.t.settings.targetLanguage}</label>
        <select
          id="translate-lang"
          bind:value={translateLang}
          onchange={saveTranslateConfig}
          class="px-3 py-1.5 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-sm text-[var(--color-text)] focus:outline-none"
        >
          <option value="en">English</option>
          <option value="de">Deutsch</option>
          <option value="fr">Français</option>
          <option value="es">Español</option>
          <option value="ja">日本語</option>
          <option value="pt">Português</option>
          <option value="zh">中文</option>
          <option value="ko">한국어</option>
          <option value="it">Italiano</option>
          <option value="nl">Nederlands</option>
          <option value="ru">Русский</option>
          <option value="ar">العربية</option>
        </select>
      </div>

      <!-- Provider-specific config -->
      {#if translateProvider === 'lingva'}
        <div class="space-y-2">
          <p class="text-xs text-[var(--color-text-muted)]">
            {settingsCopy.lingvaHintBefore} <a href="https://github.com/thedaviddelta/lingva-translate" target="_blank" rel="noopener noreferrer" class="text-[var(--color-primary-text)] hover:underline">{i18n.t.settings.lingvaInstance}</a>.
          </p>
          <div>
            <label for="lingva-instance" class="block text-xs text-[var(--color-text-muted)] mb-1">{i18n.t.settings.instanceUrlOptional}</label>
            <input
              id="lingva-instance"
              type="text"
              bind:value={lingvaInstance}
              onchange={saveTranslateConfig}
              placeholder="https://lingva.ml"
              class="w-full px-3 py-1.5 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-xs text-[var(--color-text)] focus:outline-none"
            />
          </div>
        </div>
      {/if}

      {#if translateProvider === 'libretranslate'}
        <div class="space-y-2">
          <p class="text-xs text-[var(--color-text-muted)]">
            Open-source translation (AGPL). Self-host or use a <a href="https://github.com/LibreTranslate/LibreTranslate" target="_blank" rel="noopener noreferrer" class="text-[var(--color-primary-text)] hover:underline">{i18n.t.settings.publicInstance}</a>.
            Some instances require an API key.
          </p>
          <div>
            <label for="libre-instance" class="block text-xs text-[var(--color-text-muted)] mb-1">{i18n.t.settings.instanceUrl}</label>
            <input
              id="libre-instance"
              type="text"
              bind:value={libreTranslateInstance}
              onchange={saveTranslateConfig}
              placeholder="https://libretranslate.com"
              class="w-full px-3 py-1.5 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-xs text-[var(--color-text)] focus:outline-none"
            />
          </div>
          <div>
            <label for="libre-key" class="block text-xs text-[var(--color-text-muted)] mb-1">{i18n.t.settings.apiKeyOptional}</label>
            <input
              id="libre-key"
              type="password"
              bind:value={libreTranslateApiKey}
              onchange={saveTranslateConfig}
              placeholder={i18n.t.settings.leaveEmptyIfNotRequired}
              class="w-full px-3 py-1.5 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-xs text-[var(--color-text)] focus:outline-none"
            />
          </div>
        </div>
      {/if}

      {#if translateProvider === 'mymemory'}
        <p class="text-xs text-[var(--color-text-muted)]">
          Free API, no key needed. 5,000 chars/day limit. Auto-detects source language.
          For personal, non-commercial use only (<a href="https://mymemory.translated.net/doc/usagelimits.php" target="_blank" rel="noopener noreferrer" class="text-[var(--color-primary-text)] hover:underline">terms</a>).
          For unlimited translation, use Lingva, LibreTranslate, BYOK, or CrispASR.
        </p>
      {/if}

      {#if translateProvider === 'crispasr'}
        <div class="space-y-2">
          <p class="text-xs text-[var(--color-text-muted)]">
            Local translation via CrispASR GGUF models. Runs natively on CPU/GPU — no API key, fully offline. Model auto-downloaded on first use. Requires desktop app built with <code class="bg-[var(--color-bg)] px-1 rounded text-[10px]">--features crispasr-metal</code>.
          </p>
          <div>
            <label for="crispasr-model" class="block text-xs text-[var(--color-text-muted)] mb-1">{i18n.t.settings.translationModel}</label>
            <select
              id="crispasr-model"
              bind:value={crispasrModel}
              onchange={saveTranslateConfig}
              class="w-full px-3 py-1.5 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-xs text-[var(--color-text)] focus:outline-none"
            >
              <optgroup label="M2M-100 (100 languages, any-to-any)">
                <option value="m2m100">M2M-100 418M Q8 · ~502 MB</option>
              </optgroup>
              <optgroup label="WMT21 Dense (EN ↔ 7 langs, higher quality)">
                <option value="m2m100-wmt21">WMT21 Dense 24-wide Q4 · ~2.5 GB</option>
              </optgroup>
              <optgroup label="MADLAD-400 (419 languages)">
                <option value="madlad">MADLAD-400 3B Q4 · ~1.9 GB</option>
              </optgroup>
              <optgroup label="Gemma4 E2B (140+ langs, dual ASR+MT)">
                <option value="gemma4-e2b">Gemma4 E2B Q4 · ~2.5 GB</option>
              </optgroup>
            </select>
          </div>
          <p class="text-[10px] text-[var(--color-text-muted)]">
            M2M-100 is recommended for most use cases. WMT21 is higher quality for EN↔zh,de,fr,ja,ru,is,ha. MADLAD covers 419 languages. All models are commercially licensed (MIT / Apache-2.0).
          </p>
        </div>
      {/if}

      {#if translateProvider === 'openai'}
        <div class="space-y-3">
          <p class="text-xs text-[var(--color-text-muted)]">
            Bring your own key. Works with OpenAI, Mistral, Groq, Ollama, llama.cpp, or any OpenAI-compatible endpoint.
          </p>
          <div>
            <label for="openai-base" class="block text-xs text-[var(--color-text-muted)] mb-1">{i18n.t.settings.apiBaseUrlLabel}</label>
            <input
              id="openai-base"
              type="text"
              bind:value={openaiBaseUrl}
              onchange={saveTranslateConfig}
              placeholder="https://api.openai.com/v1"
              class="w-full px-3 py-1.5 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-xs text-[var(--color-text)] focus:outline-none"
            />
          </div>
          <div>
            <label for="openai-key" class="block text-xs text-[var(--color-text-muted)] mb-1">{i18n.t.settings.apiKeyLabel}</label>
            <input
              id="openai-key"
              type="password"
              bind:value={openaiApiKey}
              onchange={saveTranslateConfig}
              placeholder="sk-..."
              class="w-full px-3 py-1.5 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-xs text-[var(--color-text)] focus:outline-none"
            />
          </div>
          <div>
            <label for="openai-model" class="block text-xs text-[var(--color-text-muted)] mb-1">{i18n.t.settings.model}</label>
            <input
              id="openai-model"
              type="text"
              bind:value={openaiModel}
              onchange={saveTranslateConfig}
              placeholder="gpt-4o-mini"
              class="w-full px-3 py-1.5 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-xs text-[var(--color-text)] focus:outline-none"
            />
            <p class="text-[10px] text-[var(--color-text-muted)] mt-1">
              For Ollama: base URL = http://localhost:11434/v1, model = llama3.2, no key needed.
            </p>
          </div>
        </div>
      {/if}
    </div>
  </section>

  <!-- AI Compose -->
  <section class="mb-8">
    <h2 class="text-lg font-semibold mb-3">{i18n.t.settings.aiComposeTitle}</h2>
    <div class="space-y-4 p-4 bg-[var(--color-surface)] rounded-lg border border-[var(--color-border)]">
      <p class="text-[11px] text-[var(--color-text-muted)]">{i18n.t.settings.aiComposeHint}</p>

      <!-- Provider type -->
      <div>
        <span id="ai-provider-label" class="block text-xs text-[var(--color-text-muted)] mb-2">{i18n.t.compose.aiProvider}</span>
        <div role="group" aria-labelledby="ai-provider-label" class="flex items-center bg-[var(--color-bg)] rounded-lg border border-[var(--color-border)] p-0.5">
          <button
            onclick={() => { aiProvider = 'openai'; saveAIConfig(); }}
            class="flex-1 px-3 py-1.5 text-xs font-medium rounded-md transition-colors {aiProvider === 'openai' ? 'bg-[var(--color-primary)] text-white' : 'text-[var(--color-text-muted)]'}"
          >
            {i18n.t.compose.aiProviderByok}
          </button>
          <button
            onclick={() => { aiProvider = 'crispasr'; saveAIConfig(); }}
            class="flex-1 px-3 py-1.5 text-xs font-medium rounded-md transition-colors {aiProvider === 'crispasr' ? 'bg-[var(--color-primary)] text-white' : 'text-[var(--color-text-muted)]'}"
          >
            {i18n.t.compose.aiProviderCrispasr}
          </button>
          <button
            onclick={() => { aiProvider = 'mistral-rs'; saveAIConfig(); }}
            class="flex-1 px-3 py-1.5 text-xs font-medium rounded-md transition-colors {aiProvider === 'mistral-rs' ? 'bg-[var(--color-primary)] text-white' : 'text-[var(--color-text-muted)]'}"
          >
            {i18n.t.compose.aiProviderMistralrs}
          </button>
        </div>
      </div>

      {#if aiProvider === 'openai'}
        <!-- Provider preset -->
        <div>
          <label for="ai-preset" class="block text-xs text-[var(--color-text-muted)] mb-1">{i18n.t.compose.aiPreset}</label>
          <select
            id="ai-preset"
            bind:value={aiPresetId}
            onchange={handlePresetChange}
            class="w-full px-3 py-1.5 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-xs text-[var(--color-text)] focus:outline-none"
          >
            {#each PROVIDER_PRESETS as preset}
              <option value={preset.id}>{preset.name}</option>
            {/each}
          </select>
        </div>

        <!-- Base URL (editable for custom, shown read-only for presets) -->
        <div>
          <label for="ai-base-url" class="block text-xs text-[var(--color-text-muted)] mb-1">{i18n.t.translation.apiBaseUrl}</label>
          <input id="ai-base-url" type="text" bind:value={aiBaseUrl} onchange={saveAIConfig}
            placeholder="https://api.openai.com/v1"
            readonly={aiPresetId !== 'custom'}
            class="w-full px-3 py-1.5 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-xs text-[var(--color-text)] focus:outline-none focus:border-[var(--color-primary)] {aiPresetId !== 'custom' ? 'opacity-60' : ''}" />
        </div>

        <!-- API Key -->
        {#if getPreset(aiPresetId)?.requiresApiKey !== false}
          <div>
            <div class="flex items-center justify-between mb-1">
              <label for="ai-api-key" class="text-xs text-[var(--color-text-muted)]">{i18n.t.translation.apiKey}</label>
              {#if getPreset(aiPresetId)?.docsUrl}
                <a href={getPreset(aiPresetId)?.docsUrl} target="_blank" rel="noopener" class="text-[10px] text-[var(--color-primary-text)] hover:underline flex items-center gap-0.5">
                  {i18n.t.compose.aiGetApiKey}
                  <ExternalLink size={10} />
                </a>
              {/if}
            </div>
            <input id="ai-api-key" type="password" bind:value={aiApiKey} onchange={saveAIConfig}
              placeholder="sk-..."
              class="w-full px-3 py-1.5 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-xs text-[var(--color-text)] focus:outline-none focus:border-[var(--color-primary)]" />
          </div>
        {/if}

        <!-- Model selection with fetch -->
        <div>
          <div class="flex items-center justify-between mb-1">
            <label for="ai-model" class="text-xs text-[var(--color-text-muted)]">{i18n.t.translation.modelName}</label>
            <button
              onclick={fetchAIModels}
              disabled={aiModelsLoading || (!aiApiKey && getPreset(aiPresetId)?.requiresApiKey !== false)}
              class="flex items-center gap-1 px-2 py-0.5 text-[10px] bg-[var(--color-bg)] border border-[var(--color-border)] rounded text-[var(--color-text-muted)] hover:text-[var(--color-text)] disabled:opacity-30 transition-colors"
            >
              {#if aiModelsLoading}
                <Loader2 size={10} class="animate-spin" />
                {i18n.t.compose.aiFetchingModels}
              {:else}
                {i18n.t.compose.aiFetchModels}
              {/if}
            </button>
          </div>
          {#if aiModels.length > 0}
            <select
              id="ai-model"
              bind:value={aiModel}
              onchange={saveAIConfig}
              class="w-full px-3 py-1.5 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-xs text-[var(--color-text)] focus:outline-none"
            >
              {#each aiModels as model}
                <option value={model.id}>{model.id}</option>
              {/each}
            </select>
          {:else}
            <input id="ai-model" type="text" bind:value={aiModel} onchange={saveAIConfig}
              placeholder={getPreset(aiPresetId)?.defaultModel ?? 'gpt-4o-mini'}
              class="w-full px-3 py-1.5 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-xs text-[var(--color-text)] focus:outline-none focus:border-[var(--color-primary)]" />
          {/if}
          {#if aiModelsError}
            <p class="text-[10px] text-red-400 mt-1">{aiModelsError}</p>
          {/if}
        </div>

        <!-- Vision model for alt-text -->
        <div>
          <label for="ai-vision-model" class="block text-xs text-[var(--color-text-muted)] mb-1">{i18n.t.compose.aiVisionModel}</label>
          {#if aiModels.length > 0}
            <select
              id="ai-vision-model"
              bind:value={aiVisionModel}
              onchange={saveAIConfig}
              class="w-full px-3 py-1.5 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-xs text-[var(--color-text)] focus:outline-none"
            >
              <option value="">{i18n.t.settings.sameAsTextModel}</option>
              {#each aiModels as model}
                <option value={model.id}>{model.id}</option>
              {/each}
            </select>
          {:else}
            <input id="ai-vision-model" type="text" bind:value={aiVisionModel} onchange={saveAIConfig}
              placeholder={getPreset(aiPresetId)?.defaultVisionModel ?? 'gpt-4o'}
              class="w-full px-3 py-1.5 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-xs text-[var(--color-text)] focus:outline-none focus:border-[var(--color-primary)]" />
          {/if}
          <p class="text-[10px] text-[var(--color-text-muted)] mt-1">
            {settingsCopy.imageAltModelHint}
          </p>
        </div>
      {:else}
        <p class="text-xs text-[var(--color-text-muted)]">
          {aiProvider === 'crispasr' ? 'CrispASR uses bundled llama.cpp for local inference. No API key needed. Requires desktop app.' : 'mistral.rs uses Rust-native inference. No API key needed. Requires desktop app.'}
        </p>
      {/if}
    </div>
  </section>

  <!-- Hashtag Bank -->
  <section class="mb-8">
    <h2 class="text-lg font-semibold mb-3">{i18n.t.compose.hashtagBank}</h2>
    <div class="space-y-3 p-4 bg-[var(--color-surface)] rounded-lg border border-[var(--color-border)]">
      <p class="text-[11px] text-[var(--color-text-muted)]">{i18n.t.settings.hashtagSetsDesc}</p>

      {#if hashtagSets.length > 0}
        <div class="space-y-2">
          {#each hashtagSets as set}
            <div class="flex items-center justify-between p-2 bg-[var(--color-bg)] rounded-md">
              <div>
                <span class="text-sm font-medium">{set.name}</span>
                <span class="text-[10px] text-[var(--color-text-muted)] ml-2">{set.hashtags.join(' ')}</span>
              </div>
              <button
                onclick={() => { deleteHashtagSet(set.id); hashtagSets = listHashtagSets(); }}
                class="text-[var(--color-text-muted)] hover:text-[var(--color-danger)] p-1"
               aria-label={i18n.t.common.remove}>
                <Trash2 size={12} />
              </button>
            </div>
          {/each}
        </div>
      {:else}
        <p class="text-xs text-[var(--color-text-muted)]">{i18n.t.compose.noHashtagSets}</p>
      {/if}

      <div class="flex gap-2">
        <input
          type="text"
          bind:value={newHashtagSetName}
          placeholder={i18n.t.compose.hashtagSetName}
          class="flex-1 px-2 py-1.5 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-xs text-[var(--color-text)] focus:outline-none"
        />
        <input
          type="text"
          bind:value={newHashtagSetTags}
          placeholder={i18n.t.compose.hashtagSetTags}
          class="flex-2 px-2 py-1.5 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-xs text-[var(--color-text)] focus:outline-none"
        />
        <button
          onclick={() => {
            if (newHashtagSetName.trim() && newHashtagSetTags.trim()) {
              saveHashtagSet({
                name: newHashtagSetName.trim(),
                hashtags: newHashtagSetTags.split(/[\s,]+/).map(t => t.trim()).filter(Boolean),
              });
              hashtagSets = listHashtagSets();
              newHashtagSetName = '';
              newHashtagSetTags = '';
            }
          }}
          disabled={!newHashtagSetName.trim() || !newHashtagSetTags.trim()}
          class="px-3 py-1.5 text-xs bg-[var(--color-primary)] text-white rounded-md disabled:opacity-30"
         aria-label={i18n.t.common.add}>
          <Plus size={12} />
        </button>
      </div>
    </div>
  </section>

  {/if}

  {#if activeTab === 'content'}
  <!-- Keyword Monitors -->
  <section class="mb-8">
    <h2 class="text-lg font-semibold mb-3">{i18n.t.settings.keywordMonitorsTitle}</h2>
    <div class="space-y-3 p-4 bg-[var(--color-surface)] rounded-lg border border-[var(--color-border)]">
      <p class="text-[11px] text-[var(--color-text-muted)]">{i18n.t.settings.keywordMonitorsHint}</p>

      {#if keywordSets.length > 0}
        <div class="space-y-2">
          {#each keywordSets as set}
            <div class="flex items-center justify-between p-2 bg-[var(--color-bg)] rounded-md">
              <div class="min-w-0 flex-1">
                <span class="text-sm font-medium">{set.name}</span>
                <span class="text-[10px] text-[var(--color-text-muted)] ml-2 truncate">
                  {set.keywords.map(k => k.isRegex ? `/${k.value}/` : k.value).join(', ')}
                </span>
              </div>
              <button
                onclick={() => { removeKeywordSet(set.id); keywordSets = listKeywordSets(); }}
                class="text-[var(--color-text-muted)] hover:text-[var(--color-danger)] p-1 flex-shrink-0"
               aria-label={i18n.t.common.remove}>
                <Trash2 size={12} />
              </button>
            </div>
          {/each}
        </div>
      {:else}
        <p class="text-xs text-[var(--color-text-muted)]">{i18n.t.settings.noKeywordSets}</p>
      {/if}

      <div class="flex gap-2">
        <input
          type="text"
          bind:value={newKeywordSetName}
          placeholder={i18n.t.settings.keywordSetName}
          class="flex-1 px-2 py-1.5 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-xs text-[var(--color-text)] focus:outline-none"
        />
        <input
          type="text"
          bind:value={newKeywordSetWords}
          placeholder={i18n.t.settings.keywordSetWords}
          class="flex-2 px-2 py-1.5 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-xs text-[var(--color-text)] focus:outline-none"
        />
        <button
          onclick={() => {
            if (newKeywordSetName.trim() && newKeywordSetWords.trim()) {
              const entries = parseKeywords(newKeywordSetWords);
              if (entries.length > 0) {
                const set = createKeywordSet(newKeywordSetName.trim(), []);
                set.keywords = entries;
                saveKeywordSet(set);
                keywordSets = listKeywordSets();
                newKeywordSetName = '';
                newKeywordSetWords = '';
              }
            }
          }}
          disabled={!newKeywordSetName.trim() || !newKeywordSetWords.trim()}
          class="px-3 py-1.5 text-xs bg-[var(--color-primary)] text-white rounded-md disabled:opacity-30"
        >
          <Plus size={12} />
        </button>
      </div>
    </div>
  </section>

  {/if}

  {#if activeTab === 'advanced'}
  <!-- Push notifications -->
  <section class="mb-8">
    <h2 class="text-lg font-semibold mb-3">{i18n.t.settings.pushNotifications}</h2>
    <div class="space-y-4 p-4 bg-[var(--color-surface)] rounded-lg border border-[var(--color-border)]">
      <div class="flex items-center justify-between">
        <div>
          <span class="text-sm text-[var(--color-text-muted)]">{i18n.t.settings.pushNotifications}</span>
          <p class="text-[10px] text-[var(--color-text-muted)]">{i18n.t.settings.pushHint}</p>
        </div>
        {#if notifPermission === 'granted'}
          <span class="text-xs text-green-400 px-2 py-1 bg-green-900/20 rounded">{i18n.t.settings.pushEnabled}</span>
        {:else if notifPermission === 'denied'}
          <span class="text-xs text-red-400 px-2 py-1 bg-red-900/20 rounded">{i18n.t.settings.pushBlocked}</span>
        {:else}
          <button
            onclick={async () => { notifLoading = true; notifPermission = await requestPermission(); notifLoading = false; }}
            disabled={notifLoading}
            class="px-3 py-1.5 text-xs bg-[var(--color-primary)] text-white rounded-md disabled:opacity-50"
          >
            {notifLoading ? '...' : i18n.t.settings.pushEnable}
          </button>
        {/if}
      </div>

      <!-- Where OAuth sign-in pages open. Desktop only: mobile always uses
           the system browser, and the web redirects the page itself. -->
      {#if isTauri && !oauthMobile}
        <div>
          <span class="text-sm text-[var(--color-text-muted)]">{i18n.t.settings.oauthWindowMode}</span>
          <div class="flex gap-2 mt-2">
            {#each [['window', i18n.t.settings.oauthWindowApp, i18n.t.settings.oauthWindowAppHint], ['browser', i18n.t.settings.oauthWindowBrowser, i18n.t.settings.oauthWindowBrowserHint]] as [mode, label, hint] (mode)}
              <button
                onclick={() => { setOAuthWindowMode(mode as OAuthWindowMode); oauthMode = mode as OAuthWindowMode; }}
                aria-pressed={oauthMode === mode}
                class="flex-1 px-3 py-2 text-xs rounded-md border transition-colors {oauthMode === mode ? 'border-[var(--color-primary)] bg-[var(--color-primary)] text-white' : 'border-[var(--color-border)] text-[var(--color-text-muted)]'}"
              >
                <span class="block font-medium">{label}</span>
                <span class="block text-[10px] opacity-80">{hint}</span>
              </button>
            {/each}
          </div>
        </div>
      {/if}

      <!-- Where credentials are kept. Desktop only: the browser build has
           IndexedDB and no choice to make, so it shows nothing here. -->
      {#if isTauri}
        <div>
          <div class="flex items-center justify-between">
            <div>
              <span class="text-sm text-[var(--color-text-muted)]">{i18n.t.settings.credentialStorage}</span>
              <p class="text-[10px] text-[var(--color-text-muted)]">{i18n.t.settings.credentialAppliesToNew}</p>
            </div>
          </div>
          {#if credentialBackend.osStoreAvailable}
            <div class="flex gap-2 mt-2">
              <button
                onclick={() => chooseCredentialBackend('keychain')}
                disabled={credentialBackendBusy}
                aria-pressed={credentialBackend.backend === 'keychain'}
                class="flex-1 px-3 py-2 text-xs rounded-md border transition-colors disabled:opacity-50 {credentialBackend.backend === 'keychain' ? 'border-[var(--color-primary)] bg-[var(--color-primary)] text-white' : 'border-[var(--color-border)] text-[var(--color-text-muted)]'}"
              >
                <span class="block font-medium">{i18n.t.settings.credentialKeychain}</span>
                <span class="block text-[10px] opacity-80">{i18n.t.settings.credentialKeychainHint}</span>
              </button>
              <button
                onclick={() => chooseCredentialBackend('local')}
                disabled={credentialBackendBusy}
                aria-pressed={credentialBackend.backend === 'local'}
                class="flex-1 px-3 py-2 text-xs rounded-md border transition-colors disabled:opacity-50 {credentialBackend.backend === 'local' ? 'border-[var(--color-primary)] bg-[var(--color-primary)] text-white' : 'border-[var(--color-border)] text-[var(--color-text-muted)]'}"
              >
                <span class="block font-medium">{macosChoices.length > 0 ? i18n.t.settings.noKeychain : i18n.t.settings.credentialLocal}</span>
                <span class="block text-[10px] opacity-80">{i18n.t.settings.credentialLocalHint}</span>
              </button>
            </div>
          {:else}
            <p class="text-[10px] text-[var(--color-text-muted)] mt-2">{i18n.t.settings.credentialNoKeychain}</p>
          {/if}

          {#if macosChoices.length > 0}
            <p class="text-[10px] text-[var(--color-text-muted)] mt-2">
              {#if credentialBackend.backend === 'local'}
                {i18n.t.settings.oauthLocalStorageHint}
              {:else}
                {i18n.t.settings.oauthKeychainStorageHint}
              {/if}
            </p>
          {/if}

          <!-- Which macOS keychain. Only macOS reports any choices, so every
               other build renders nothing rather than an inert control. -->
          {#if macosChoices.length > 0 && credentialBackend.backend === 'keychain'}
            <fieldset class="mt-3 border-t border-[var(--color-border)] pt-3">
              <legend class="text-xs text-[var(--color-text-muted)]">{i18n.t.settings.macosKeychain}</legend>

              <label class="flex items-start gap-2 mt-2 cursor-pointer">
                <input
                  type="radio"
                  name="macos-keychain"
                  checked={macosSelected === 'login'}
                  onchange={() => chooseMacosKeychain('login')}
                  disabled={credentialBackendBusy}
                  class="mt-0.5"
                />
                <span class="text-xs">{i18n.t.settings.macosKeychainLogin}</span>
              </label>

              {#if macosChoices.includes('data-protection')}
                <label class="flex items-start gap-2 mt-2 cursor-pointer">
                  <input
                    type="radio"
                    name="macos-keychain"
                    checked={macosSelected === 'data-protection'}
                    onchange={() => chooseMacosKeychain('data-protection')}
                    disabled={credentialBackendBusy}
                    class="mt-0.5"
                  />
                  <span class="text-xs">
                    {i18n.t.settings.macosKeychainDataProtection}
                    <span class="block text-[10px] text-[var(--color-text-muted)]">{i18n.t.settings.macosKeychainSignedOnly}</span>
                  </span>
                </label>
              {/if}

              <label class="flex items-start gap-2 mt-2 cursor-pointer">
                <input
                  type="radio"
                  name="macos-keychain"
                  checked={macosSelected === 'path'}
                  onchange={() => macosKeychainPath.trim() && chooseMacosKeychain('path')}
                  disabled={credentialBackendBusy}
                  class="mt-0.5"
                />
                <span class="text-xs">{i18n.t.settings.macosKeychainPath}</span>
              </label>

              <div class="flex gap-2 mt-2 ml-5">
                <input
                  type="text"
                  bind:value={macosKeychainPath}
                  placeholder="~/Library/Keychains/Work.keychain-db"
                  aria-label={i18n.t.settings.macosKeychainPath}
                  class="flex-1 px-2 py-1 text-xs bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md"
                />
                <button
                  onclick={() => chooseMacosKeychain('path')}
                  disabled={credentialBackendBusy || !macosKeychainPath.trim()}
                  class="px-3 py-1 text-xs bg-[var(--color-primary)] text-white rounded-md disabled:opacity-40"
                >
                  {i18n.t.settings.macosKeychainApply}
                </button>
              </div>
              <p class="text-[10px] text-[var(--color-text-muted)] mt-1 ml-5">{i18n.t.settings.macosKeychainPathHint}</p>
            </fieldset>
          {/if}
        </div>
      {/if}

      <!-- Web Push Notifications -->
      <div class="flex items-center justify-between">
        <div>
          <span class="text-sm text-[var(--color-text-muted)]">{i18n.t.settings.webPushTitle}</span>
          <p class="text-[10px] text-[var(--color-text-muted)]">{i18n.t.settings.webPushHint}</p>
        </div>
        {#if webPushSubscribed}
          <div class="flex items-center gap-2">
            <span class="text-xs text-[var(--color-text-muted)] px-2 py-1 bg-[var(--color-surface)] rounded">{vapidKeyAvailable ? i18n.t.settings.webPushActive : i18n.t.settings.webPushNotConfigured}</span>
            <button
              onclick={async () => {
                webPushLoading = true;
                webPushError = '';
                try {
                  const subscription = await getPushSubscription();
                  // Revoke locally even if legacy server storage is offline.
                  // Capture proof first so this request can still clean it up.
                  if (!await unsubscribeWebPush()) throw new Error('The browser could not remove the push subscription');
                  webPushSubscribed = false;
                  if (subscription) {
                    await fetchOk(apiUrl('/api/push/subscribe'), { method: 'DELETE', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ userId: 'default', subscription }) }, 'unsubscribe from push');
                  }
                } catch (e) { webPushError = String(e); }
                webPushLoading = false;
              }}
              disabled={webPushLoading}
              class="px-3 py-1.5 text-xs bg-red-600 hover:bg-red-700 text-white rounded-md disabled:opacity-50"
            >
              {webPushLoading ? '...' : i18n.t.settings.webPushDisable}
            </button>
          </div>
        {:else if !vapidKeyAvailable}
          <span class="text-xs text-[var(--color-text-muted)] px-2 py-1 bg-[var(--color-surface)] rounded">{i18n.t.settings.webPushNotConfigured}</span>
        {:else}
          <button
            onclick={async () => {
              webPushLoading = true;
              webPushError = '';
              try {
                const { key } = await fetchJson<{ key: string }>(apiUrl('/api/push/vapid-key'), undefined, 'fetch VAPID key');
                const sub = await subscribeWebPush(key);
                if (sub) {
                  try {
                    await fetchOk(apiUrl('/api/push/subscribe'), { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ subscription: sub, userId: 'default' }) }, 'subscribe to push');
                  } catch (e) {
                    await unsubscribeWebPush().catch((cleanupError) => swallow('settings.pushCleanup', cleanupError));
                    throw e;
                  }
                  webPushSubscribed = true;
                }
              } catch (e) { webPushError = String(e); }
              webPushLoading = false;
            }}
            disabled={webPushLoading}
            class="px-3 py-1.5 text-xs bg-[var(--color-primary)] text-white rounded-md disabled:opacity-50"
          >
            {webPushLoading ? '...' : i18n.t.settings.webPushEnable}
          </button>
        {/if}
      </div>
      {#if webPushError}
        <p class="text-xs text-red-400 mt-1">{webPushError}</p>
      {/if}

      <!-- Live counters -->
      <div class="flex items-center justify-between">
        <div>
          <label for="live-counters" class="text-sm text-[var(--color-text-muted)]">{i18n.t.settings.liveCounters}</label>
          <p class="text-[10px] text-[var(--color-text-muted)]">{i18n.t.settings.liveCountersHint}</p>
        </div>
        <input
          id="live-counters"
          type="checkbox"
          bind:checked={liveCounters}
          onchange={handleLiveCountersChange}
          class="w-4 h-4 accent-[var(--color-primary)]"
        />
      </div>

      <!-- Notification sound -->
      <div class="flex items-center justify-between">
        <div>
          <label for="alert-sound" class="text-sm text-[var(--color-text-muted)]">{i18n.t.settings.alertSound}</label>
          <p class="text-[10px] text-[var(--color-text-muted)]">{i18n.t.settings.alertSoundHint}</p>
        </div>
        <input id="alert-sound" type="checkbox" bind:checked={alertSound} onchange={saveAlerts} class="w-4 h-4 accent-[var(--color-primary)]" />
      </div>

      <!-- Desktop notifications -->
      <div class="flex items-center justify-between">
        <div>
          <label for="alert-desktop" class="text-sm text-[var(--color-text-muted)]">{i18n.t.settings.alertDesktop}</label>
          <p class="text-[10px] text-[var(--color-text-muted)]">{i18n.t.settings.alertDesktopHint}</p>
        </div>
        <input id="alert-desktop" type="checkbox" bind:checked={alertDesktop} onchange={saveAlerts} class="w-4 h-4 accent-[var(--color-primary)]" />
      </div>
    </div>
  </section>

  <!-- Text-to-Speech -->
  <section class="mb-8">
    <h2 class="text-lg font-semibold mb-3">{i18n.t.settings.ttsTitle}</h2>
    <div class="space-y-3 p-4 bg-[var(--color-surface)] rounded-lg border border-[var(--color-border)]">
      <div class="flex items-center justify-between">
        <label for="tts-engine" class="text-xs text-[var(--color-text-muted)]">{i18n.t.tts.engine}</label>
        <select id="tts-engine" bind:value={ttsEngine} onchange={saveTtsEngine} class="px-3 py-1.5 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-xs text-[var(--color-text)] focus:outline-none">
          <option value="auto">{i18n.t.tts.engineAuto}</option>
          <option value="crispasr">{i18n.t.tts.engineCrispasr}</option>
          <option value="browser">{i18n.t.tts.engineBrowser}</option>
        </select>
      </div>
      {#if ttsEngine !== 'browser'}
      <div>
        <label for="tts-model" class="block text-xs text-[var(--color-text-muted)] mb-1">{i18n.t.tts.model}</label>
        <select id="tts-model" bind:value={ttsModel} onchange={saveTtsModel} class="w-full px-3 py-1.5 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-xs text-[var(--color-text)] focus:outline-none">
          <optgroup label="Lightweight (fast)">
            <option value="kokoro">Kokoro 82M Q8 · ~135 MB · English</option>
            <option value="piper">Piper (Lessac) · ~16 MB · English</option>
            <option value="pocket-tts">Pocket TTS · ~220 MB · English</option>
            <option value="fastpitch">FastPitch · ~120 MB · English</option>
          </optgroup>
          <optgroup label={i18n.t.settings.voiceGroupHighQuality}>
            <option value="qwen3-tts">Qwen3 TTS 0.6B Q8 · ~986 MB</option>
            <option value="qwen3-tts-1.7b-base">Qwen3 TTS 1.7B Q8 · ~1.9 GB</option>
            <option value="chatterbox">Chatterbox Q8 · ~880 MB</option>
            <option value="chatterbox-turbo">Chatterbox Turbo Q8 · ~980 MB</option>
            <option value="vibevoice-tts">VibeVoice 0.5B Q4 · ~636 MB</option>
            <option value="orpheus">Orpheus 3B Q8 · ~3.5 GB</option>
          </optgroup>
          <optgroup label={i18n.t.settings.voiceGroupGerman}>
            <option value="kartoffel-orpheus-de-natural">Kartoffel Orpheus DE (natural) · ~3.5 GB</option>
            <option value="kartoffel-orpheus-de-synthetic">Kartoffel Orpheus DE (synthetic) · ~3.5 GB</option>
            <option value="lex-au-orpheus-de">Lex.au Orpheus DE · ~3.5 GB</option>
          </optgroup>
          <optgroup label={i18n.t.settings.voiceGroupMultilingual}>
            <option value="cosyvoice3-tts">CosyVoice3 Q4 · ~384 MB</option>
            <option value="voxcpm2-tts">VoxCPM2 Q4 · ~1.6 GB</option>
            <option value="f5-tts">F5-TTS F16 · ~953 MB</option>
            <option value="speecht5">SpeechT5 F16 · ~300 MB</option>
            <option value="dia">Dia 1.6B F16 · ~3.0 GB</option>
            <option value="bark">Bark Q8 · ~500 MB</option>
          </optgroup>
        </select>
      </div>
      {/if}
    </div>
  </section>

  <!-- Speech-to-Text -->
  <section class="mb-8">
    <h2 class="text-lg font-semibold mb-3">{i18n.t.settings.sttTitle}</h2>
    <div class="space-y-3 p-4 bg-[var(--color-surface)] rounded-lg border border-[var(--color-border)]">
      <div class="flex items-center justify-between">
        <label for="stt-engine" class="text-xs text-[var(--color-text-muted)]">{i18n.t.stt.engine}</label>
        <select id="stt-engine" bind:value={sttEngine} onchange={saveSttEngine} class="px-3 py-1.5 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-xs text-[var(--color-text)] focus:outline-none">
          <option value="auto">{i18n.t.stt.engineAuto}</option>
          <option value="crispasr">{i18n.t.stt.engineCrispasr}</option>
          <option value="browser">{i18n.t.stt.engineBrowser}</option>
        </select>
      </div>
      {#if sttEngine !== 'browser'}
      <div>
        <label for="stt-model" class="block text-xs text-[var(--color-text-muted)] mb-1">{i18n.t.stt.model}</label>
        <select id="stt-model" bind:value={sttModel} onchange={saveSttModel} class="w-full px-3 py-1.5 bg-[var(--color-bg)] border border-[var(--color-border)] rounded-md text-xs text-[var(--color-text)] focus:outline-none">
          <optgroup label="General (multilingual)">
            <option value="whisper">Whisper Base · ~147 MB · 99 languages</option>
            <option value="qwen3">Qwen3 ASR 0.6B Q4 · ~500 MB</option>
            <option value="qwen3-1.7b">Qwen3 ASR 1.7B Q4 · ~1.3 GB</option>
            <option value="canary">Canary 1B Q4 · ~600 MB · 4 languages</option>
            <option value="gemma4-e2b">Gemma4 E2B Q4 · ~2.5 GB · 140+ langs</option>
          </optgroup>
          <optgroup label="Fast (English)">
            <option value="moonshine">Moonshine Tiny Q4 · ~20 MB</option>
            <option value="moonshine-streaming">Moonshine Streaming Q4 · ~31 MB</option>
            <option value="fastconformer-ctc">FastConformer CTC Q4 · ~83 MB</option>
            <option value="parakeet">Parakeet TDT 0.6B Q4 · ~467 MB · 25 EU langs</option>
            <option value="parakeet-tdt-1.1b">Parakeet TDT 1.1B Q4 · ~808 MB</option>
          </optgroup>
          <optgroup label={i18n.t.settings.voiceGroupGermanShort}>
            <option value="moonshine-de">Moonshine Base DE Q4 · ~39 MB</option>
            <option value="moonshine-tiny-de">Moonshine Tiny DE Q4 · ~17 MB</option>
            <option value="wav2vec2-de">Wav2Vec2 DE Q4 · ~222 MB</option>
          </optgroup>
          <optgroup label={i18n.t.settings.voiceGroupSpecialized}>
            <option value="sensevoice">SenseVoice Q4 · ~129 MB · Chinese/EN/JA/KO</option>
            <option value="omniasr">OmniASR CTC 1B Q4 · ~658 MB · 1600+ langs</option>
            <option value="firered-asr">FireRed ASR Q4 · ~918 MB</option>
            <option value="vibevoice">VibeVoice ASR Q4 · ~4.5 GB</option>
            <option value="mega-asr">Mega ASR 1.7B Q4 · ~1.3 GB</option>
          </optgroup>
        </select>
      </div>
      {/if}
    </div>
  </section>

  <!-- Model Manager (CrispASR desktop only) -->
  <section class="mb-8">
    <h2 class="text-lg font-semibold mb-3">{i18n.t.settings.modelManager}</h2>
    <div class="space-y-3 p-4 bg-[var(--color-surface)] rounded-lg border border-[var(--color-border)]">
      {#if !isTauri}
        <p class="text-xs text-[var(--color-text-muted)]">
          {settingsCopy.webModelManagementHint}
        </p>
      {:else if !crispasrAvailable}
        <p class="text-xs text-[var(--color-text-muted)]">
          CrispASR not compiled in this build. Rebuild with <code class="bg-[var(--color-bg)] px-1 rounded text-[10px]">--features crispasr-metal</code> (macOS) or <code class="bg-[var(--color-bg)] px-1 rounded text-[10px]">crispasr-vulkan</code> (Linux/Windows).
        </p>
      {:else}
        <p class="text-xs text-[var(--color-text-muted)] mb-2">
          Models are downloaded on first use from HuggingFace and cached locally. Select a model above, then use it — it will auto-download.
        </p>
        {#if registryModels.length > 0}
          <div class="text-xs text-[var(--color-text-muted)] mb-1">{registryModels.length} models in registry</div>
          <div class="max-h-64 overflow-y-auto space-y-1 bg-[var(--color-bg)] rounded-md p-2 border border-[var(--color-border)]">
            {#each registryModels as model}
              <div class="flex items-center justify-between py-1 px-2 rounded hover:bg-[var(--color-surface-hover)]">
                <div class="min-w-0">
                  <span class="text-xs font-medium truncate">{model.name}</span>
                  <span class="text-[10px] text-[var(--color-text-muted)] ml-1">{model.approx_size}</span>
                </div>
                <span class="text-[9px] text-[var(--color-text-muted)] truncate ml-2 max-w-32">{model.filename}</span>
              </div>
            {/each}
          </div>
        {:else}
          <button onclick={loadRegistry} class="px-3 py-1.5 text-xs bg-[var(--color-primary)] text-white rounded-md">
            {i18n.t.settings.loadModelRegistry}
          </button>
        {/if}
      {/if}
    </div>
  </section>

  <!-- Debug Log -->
  <section class="mb-8">
    <h2 class="text-lg font-semibold mb-3">{i18n.t.settings.debugLog}</h2>
    <div class="space-y-3 p-4 bg-[var(--color-surface)] rounded-lg border border-[var(--color-border)]">
      <div class="flex items-center justify-between">
        <p class="text-[11px] text-[var(--color-text-muted)]">
          {settingsCopy.debugLogHint.replace('{count}', String(getLogCount()))}
        </p>
        {#if getLogCount() > 0}
          <button onclick={() => { clearLogs(); debugLogs = []; }} class="text-xs text-[var(--color-text-muted)] hover:text-[var(--color-danger)]">{i18n.t.settings.clear}</button>
        {/if}
      </div>
      <button onclick={() => { debugLogs = getLogs(); showDebugLog = !showDebugLog; }} class="text-xs text-[var(--color-primary-text)] hover:underline">
        {showDebugLog ? settingsCopy.hideLog : settingsCopy.showLogCount.replace('{count}', String(getLogCount()))}
      </button>
      {#if showDebugLog}
        <div class="max-h-64 overflow-y-auto bg-[var(--color-bg)] rounded-md border border-[var(--color-border)] p-2 font-mono text-[10px] space-y-1">
          {#if debugLogs.length === 0}
            <p class="text-[var(--color-text-muted)]">{i18n.t.settings.noLogEntries}</p>
          {:else}
            {#each debugLogs as entry}
              <div class="flex gap-2 {entry.level === 'error' ? 'text-red-400' : entry.level === 'warn' ? 'text-yellow-400' : 'text-[var(--color-text-muted)]'}">
                <span class="flex-shrink-0 opacity-60">{new Date(entry.timestamp).toLocaleTimeString()}</span>
                <span class="flex-shrink-0 uppercase font-bold w-10">{entry.level}</span>
                <span class="break-all">{entry.message}</span>
              </div>
            {/each}
          {/if}
        </div>
      {/if}
    </div>
  </section>

  <!-- Cache & Storage -->
  <section class="mb-8">
    <h2 class="text-lg font-semibold mb-3">{settingsCopy.cacheStorage}</h2>
    <div class="space-y-3 p-4 bg-[var(--color-surface)] rounded-lg border border-[var(--color-border)]">
      <div class="text-[10px] text-[var(--color-text-muted)] space-y-1 mb-2">
        <p>{settingsCopy.localStorageSize.replace('{size}', formatBytes(cacheStats.localStorage * 2))}</p>
        {#if cacheStats.indexedDB}<p>{settingsCopy.indexedDbSize.replace('{size}', cacheStats.indexedDB)}</p>{/if}
      </div>
      <div class="flex gap-2">
        <button onclick={purgeViewCache} class="px-2 py-1 text-[10px] bg-[var(--color-surface-hover)] border border-[var(--color-border)] rounded text-[var(--color-text-muted)] hover:text-[var(--color-text)] transition-colors">
          {i18n.t.settings.clearFeedCache}
        </button>
        <button onclick={purgeAllData} class="px-2 py-1 text-[10px] bg-red-900/20 border border-red-800/30 rounded text-red-400 hover:text-red-300 transition-colors">
          {i18n.t.settings.purgeAllCached}
        </button>
        <button onclick={calcCacheStats} class="px-2 py-1 text-[10px] text-[var(--color-text-muted)] hover:text-[var(--color-text)]">
          {i18n.t.notifications.refresh}
        </button>
      </div>
    </div>
  </section>
  {/if}

  {#if activeTab === 'about'}
  <!-- About -->
  <section class="mb-8">
    <h2 class="text-lg font-semibold mb-3">{i18n.t.settings.tabAbout}</h2>
    <div class="space-y-4 p-4 bg-[var(--color-surface)] rounded-lg border border-[var(--color-border)]">
      <div>
        <p class="text-sm font-medium">CrispDeck v{__VERSION__}</p>
        <p class="text-xs text-[var(--color-text-muted)] mt-1">{i18n.t.settings.appTagline}</p>
        {#if __GIT_HASH__}
          <p class="text-[10px] text-[var(--color-text-muted)] mt-0.5 font-mono">Commit: {__GIT_HASH__}</p>
        {/if}
      </div>
      <div class="text-xs text-[var(--color-text-muted)] space-y-1">
        <p>{i18n.t.settings.licensedUnder} <a href="https://www.gnu.org/licenses/agpl-3.0.html" target="_blank" rel="noopener noreferrer" class="text-[var(--color-primary-text)] hover:underline">AGPL-3.0</a></p>
      </div>
    </div>
  </section>

  <!-- Export / Import Settings -->
  <section class="mb-8">
    <h2 class="text-lg font-semibold mb-3 flex items-center gap-2">
      <Download size={18} />
      {i18n.t.settings.exportImportTitle}
    </h2>
    <div class="space-y-3 p-4 bg-[var(--color-surface)] rounded-lg border border-[var(--color-border)]">
      <p class="text-[11px] text-[var(--color-text-muted)]">{i18n.t.settings.exportImportHint}</p>
      <div class="flex gap-2">
        <button
          onclick={() => {
            const data = exportSettings();
            const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = `crispdeck-settings-${new Date().toISOString().split('T')[0]}.json`;
            a.click();
            URL.revokeObjectURL(url);
          }}
          class="flex items-center gap-1.5 px-4 py-2 text-sm bg-[var(--color-primary)] rounded-md hover:opacity-90"
        >
          <Download size={14} />
          {i18n.t.settings.exportBtn}
        </button>
        <label class="flex items-center gap-1.5 px-4 py-2 text-sm bg-[var(--color-surface-hover)] border border-[var(--color-border)] rounded-md cursor-pointer hover:bg-[var(--color-bg)]">
          <Upload size={14} />
          {i18n.t.settings.importBtn}
          <input
            type="file"
            accept=".json"
            class="hidden"
            onchange={(e) => {
              const file = (e.target as HTMLInputElement).files?.[0];
              if (file) {
                const reader = new FileReader();
                reader.onload = () => {
                  try {
                    const data = JSON.parse(reader.result as string);
                    const count = importSettings(data);
                    alert(`Imported ${count} settings. Reload to apply all changes.`);
                  } catch (err) {
                    alert(`Import failed: ${err}`);
                  } finally {
                    wallabagUrl = readString('crispdeck-wallabag-url', '');
                  }
                };
                reader.readAsText(file);
              }
            }}
          />
        </label>
      </div>
    </div>
  </section>
  {/if}
</div>
