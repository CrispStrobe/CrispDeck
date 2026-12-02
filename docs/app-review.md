# App Review: demo accounts and resubmission

Apple rejected iOS 1.3.2 (80) on 2026-11-30 under **Guideline 2.1(a), Information
Needed**: the reviewer could not get past sign-in and asked for a demo account.
"Use your own Mastodon account" (what Beta App Review accepted for 1.2.8) is not
enough for full App Review.

## Review accounts

Dedicated accounts, created 2026-11-30, used for nothing else:

| Network  | Account                              | Sign-in in the app                          |
|----------|--------------------------------------|---------------------------------------------|
| Bluesky  | `crispdeck-review.bsky.social`       | handle + app password (DM access), no browser |
| Mastodon | `@crispdeck_review@mastodon.social`  | OAuth, e-mail + password on mastodon.social |

Both follow ~30 active accounts and hold a post, a like, a bookmark and a
"News" list, so no screen is empty after sign-in. Threads has no review account:
Meta needs a real Instagram identity; the notes explain that.

The secrets are **not** in this repository. They live in the maintainer's
private env file and in the GitHub Actions secrets:

- `ASC_DEMO_BSKY_HANDLE`, `ASC_DEMO_BSKY_APP_PASSWORD` → `demoAccountName` / `demoAccountPassword`
- `ASC_DEMO_MASTODON_EMAIL`, `ASC_DEMO_MASTODON_PASSWORD` → spelled out in the review notes

`tools/asc/metadata.json` holds `${…}` placeholders; `tools/asc/review.py`
fills them and refuses to send anything with a placeholder left unfilled.
Both accounts' e-mail addresses are sub-addresses of the maintainer's
mailbox, so verification codes can be read there. The Bluesky account has no
e-mail 2FA; keep it that way, or the reviewer gets stuck on a code.

## Threads: Mac only, and stated with its limits

Meta redirects Threads sign-in only to an https page, which the iPhone/iPad
app cannot receive yet, so `threadsSignInAvailable()` hides Threads sign-in
there (first screen, Settings, dashboard, About). Meta's API is also narrow:
no home timeline, no following list. So the shared listing copy in
`metadata.json` names no Threads, and only `app.platforms.MAC_OS.description`
adds one section that states those limits (Guideline 2.3.1). It promises
nothing that depends on Meta's approval (mentions, public-profile and keyword
sources): those may not work for every user. The iOS review notes live in
`review.platformNotes.IOS`. The subtitle is shared by all platforms (it is
on the app-level `appInfo`), so it names no Threads.

## Pushing the review details

```sh
python3 tools/asc/listing.py --dry-run --env-file ~/code/.env
python3 tools/asc/listing.py --env-file ~/code/.env
```

or the `appstore` workflow with task `listing` (uses the secrets). TestFlight's
beta review details use the same values when the secrets are present.

## Resubmitting

1. Ship a build containing the Mastodon `force_login` fix (adding a second
   account on an instance that already has a session in the sign-in window
   otherwise fails with "already connected").
2. `tools/asc/prepare.py` moves the rejected iOS version to the package version;
   `listing.py` pushes copy and review details; `submit.py --platform ios`
   attaches the newest valid build of that version; add `--really-submit` last.
3. Reply in App Store Connect → App Review (the API cannot post this):

   > Thank you. We have added a demo account in App Review Information.
   > CrispDeck has no accounts of its own; it signs in to Bluesky, Mastodon and
   > Threads. The demo account is a dedicated Bluesky account: on the first
   > screen choose Bluesky, then "Or use an app password", and enter the user
   > name and password from App Review Information. No browser or verification
   > code is needed. A second, Mastodon review account and its sign-in steps are
   > in the Review Notes. Both accounts already follow active accounts, so the
   > timeline, deck and notifications have content.

## Keeping the accounts usable

- mastodon.social may ask for an e-mail code when an account that has been idle
  for weeks signs in from a new IP. Before each submission, sign in once (or
  call `verify_credentials` with a token) to keep it active.
- If either password changes, update the env file and the GitHub secrets, then
  rerun `listing.py`.
