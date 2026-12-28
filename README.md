# dohyeon.kr Ghost CMS

This repository deploys Ghost CMS for `https://blog.dohyeon.kr`.
`https://dohyeon.kr` redirects to the Ghost site.

The repository intentionally contains only the active Ghost deployment assets and
theme files. Legacy static-site/runtime code has been removed.

## Stack

- Ghost 6.51.0 Alpine 3.23 Docker image selected by an exact local digest
- SQLite content database for the initial setup
- Nginx reverse proxy on `blog.dohyeon.kr`
- Nginx redirect from `dohyeon.kr` to `blog.dohyeon.kr`
- Loopback-only Python/SQLite visitor counter on `127.0.0.1:2370`
- GitHub Actions deploying through the restricted server wrapper

## Local Run

```sh
cp .env.example .env
docker pull ghost:6.51.0-alpine3.23
export GHOST_IMAGE="$(docker image inspect --format '{{index .RepoDigests 0}}' ghost:6.51.0-alpine3.23)"
docker compose up -d
```

Ghost will be available at:

- Site: `http://localhost:2368`
- Admin: `http://localhost:2368/ghost`

## Server Layout

The GitHub Actions workflow deploys these files to `/var/www/ghost-blog` on the
`dohyeon.kr` server:

```text
/var/www/ghost-blog/
├── docker-compose.yml
├── .env
├── .env.example
├── blog.dohyeon.kr.conf
├── secrets/
│   └── prod/
│       └── ghost.env.enc
└── content/
```

`content/` is the persistent Ghost volume. It contains uploaded images, themes,
logs, and the SQLite database at `content/data/ghost.db`.

The server also has `/etc/ghost-blog/image.env`, a root-owned mode `0600` file
containing exactly one `GHOST_IMAGE=ghost@sha256:<64 hex>` assignment. It is
separate from the service `.env`, so deployment metadata is not injected into
the Ghost process.

The footer visitor totals are served by `ghost-visit-counter.service`. It keeps
the legacy Astro totals in `/var/lib/dohyeon-kr/visits.sqlite`; Nginx exposes
only `GET` and `POST /api/visit`. Browsers increment at most once per 30 minutes
when local storage is available. The service binds only to loopback and runs as
the unprivileged `dohyeon` account with systemd filesystem and capability
restrictions. Per-post totals use the compatible
`GET`/`POST /api/visit/post/:slug` endpoint and the same browser-side interval.
Requests whose User-Agent is a search engine, link preview, AI crawler or
automated browser (`BOT_RULES`, the same list as dohyeon-kr/metrics) get the
usual answer without counting; only a per-day total per reason is kept in
`bot_visits`. In-app browsers such as KakaoTalk, Instagram and NAVER still count.

The same loopback service provides login-free, plain-text comments at
`GET`/`POST /api/comments/:slug` and owner deletion at
`DELETE /api/comments/:slug/:id`. Delete tokens stay in the commenter's browser;
only their hashes are stored in SQLite. Comment creation requires a same-origin
request, a short-lived challenge, an empty honeypot, and passes length, link,
and rate limits. The Ghost-native member comments helper is not rendered.

Post edit links appear automatically after the browser confirms its Ghost staff
session through `GET /ghost/api/admin/users/me/?include=roles`. Owner and
Administrator sessions also see the dashboard link. Controls stay hidden for
signed-out visitors or failed requests, and the session is rechecked when the
page regains focus or is restored. No local-storage opt-in is required. Ghost
Admin still enforces permissions when the editor link is opened.

## Blog dashboard

Open `/ghost/dashboard/` after signing into Ghost with an Owner or Administrator
account, or choose **DLOG 대시보드** directly below Dashboard in the Ghost sidebar.
Nginx adds the small theme-hosted shortcut script/styles to the `/ghost/` HTML
shell only. The script reattaches the link when Ghost rerenders its sidebar; it
does not modify Ghost core files or change API permissions. Recheck the sidebar
selector when upgrading Ghost. The old `/ghost/comments-admin/` and `/assets/comments-admin.html` links
redirect to its comments view. Public theme assets contain only the UI; every
statistics and moderation API request checks the Ghost staff session and role.

The dashboard lives in `admin/`: React, shadcn/ui-style owned components with
Radix primitives, Tailwind, Recharts, and TanStack Table. It is built into the
Ghost theme, so no additional frontend service or production Node process is
required. Commit generated files with source changes; CI verifies the build is
current. The restricted deployment wrapper remains unchanged.

```sh
pnpm --dir admin install --frozen-lockfile
pnpm --dir admin test
pnpm --dir admin build
python3 -m unittest discover -s services/visit-counter -p 'test_*.py' -v
```

### Included

- Overview: date range (up to 366 days), previous-period comparison, visit and
  post-view charts, popular posts, and operational links.
- Content: published Ghost posts, searchable/sortable tables, lifetime totals,
  and per-post daily detail. Ghost remains the editor.
- Comments: paginated retrieval, text/author/post search, status filter,
  selection, hide/restore, and explicit permanent deletion. Hidden comments
  retain content and disappear from the public API. Author deletion continues
  to erase content even while hidden. Already deleted content cannot be restored.
- SEO: published-post metadata and missing image alt attributes; on-demand
  rendered-page title, description, canonical, robots meta/header, H1, and same-origin sitemap inclusion checks (up to 10 child sitemaps).
- Settings: data sources, coverage dates, role requirements, and connection gaps.

### Data semantics and rollout

Existing `stats_daily` values count visits with a browser-side 30-minute throttle,
not distinct people or GA4 sessions. Daily post counts start at the service
upgrade. The SQLite migration is additive and repeatable, preserving legacy
lifetime totals. It does not manufacture historical daily post counts.
Missing history appears as a dash/chart gap, distinct from zero. Collection's
first day is partial; prior periods without full post coverage do not receive a
percentage comparison. Dates use Asia/Seoul; the current day remains partial.
Counts can be affected by storage restrictions, bots, and direct counter calls.
Post counters are keyed by slug, so renaming a slug requires a future explicit
mapping/migration to combine its history.

The new Nginx `/ghost/api/dashboard` proxy and POST method on
`/ghost/api/comments-admin` must be installed alongside the upgraded visitor
service and theme. These files go through the existing restricted deployment
wrapper; do not copy privileged files from the Actions job. Back up the SQLite
file before production rollout. Restarting the old service remains possible
because the new tables do not alter old columns.

GA4 and Search Console reports are available to Ghost Owner/Administrator sessions
through `/ghost/api/dashboard/google?provider=ga4|searchConsole&start=YYYY-MM-DD&end=YYYY-MM-DD`.
GA4 reports period-wide total users, sessions, page/screen views, daily users,
and the top 20 session source/medium rows. Search Console reports final web
search totals, daily clicks, and the top 50 queries. Empty Search Console results
are shown as unavailable, not as fabricated zeros. Query totals can differ from
summary totals because Google omits anonymized queries. GA4 uses the property's
timezone; Search Console uses Pacific time. Recent Google data can lag.

Server setup (not part of theme assets or Git):

- Enable Google Analytics Data API and Google Search Console API in Google Cloud.
- Grant the service account GA4 Viewer and Search Console Restricted access.
- Install its JSON credential at `/etc/dlog/google-service-account.json`, mode 0600,
  readable only by the service user. Never commit or print its contents.
- Create `/etc/dlog/google-reports.json` with `ga4PropertyId` (numeric string),
  `searchConsoleSite` (exact API site ID such as `sc-domain:dohyeon.kr`; it must
  cover the canonical apex host and list the service account as a property user), and
  optionally `credentials` (absolute key path; defaults to the path above).
  `searchConsoleSite` is read on each report, so changing it needs no restart.
- A Search Console 403 is reported by cause: a disabled API, or a service account
  that is not a user of the configured property. The service log records only the
  HTTP status and Google's reason codes.
- The existing Python service uses standard-library HTTPS and `/usr/bin/openssl`
  for RS256 signing; no new Python dependency or privileged deployment step is needed.
- Tokens stay in server memory and are refreshed before expiry. Successful reports
  are cached for five minutes; errors for 30 seconds, with at most 32 ranges per
  provider. Errors are sanitized and never include Google's credential responses.
- Google reports load separately, so Google outages do not interrupt local stats
  or comment management. Configuration/key changes take full effect after a service restart.

Approval queues, spam classification, threaded staff replies, and robots.txt directive analysis are also outside this first release. SEO checks are
basic diagnostics, not a search-ranking score or proof of indexation.

## Site owner, structured data and menu

- The theme turns off Ghost's own JSON-LD (`{{ghost_head exclude="schema"}}`), which
  names an Organization as publisher, and writes its own in
  `partials/structured-data.hbs`. Every page names one Person,
  `https://dohyeon.kr/about/#person` (`partials/schema-person.hbs`).
- `python3 scripts/check-structured-data.py` checks every sitemap URL. It also runs
  after each deployment. Recheck after a Ghost upgrade.
- The menu lives in Ghost Admin (Settings > Navigation). The theme only adds the
  external-link icon to `*.dohyeon.kr` addresses.
- `/posts/` is a Ghost page with the slug `posts`; `page-posts.hbs` lists every post
  by title. The home page stays the card feed at `/`, so both keep their own canonical
  address and `routes.yaml` is unchanged. Ghost 6 returns at most 100 posts for
  `limit="all"`, so the list needs paging before the 101st post.

## Generated thumbnails

Posts without a Ghost feature image use the restored Astro thumbnail design:
a 1200×630 PNG rendered with Satori, Sharp, and the bundled Pretendard fonts.
The same image is used by list cards, article headers, and social metadata.

Edit `scripts/thumbnail-manifest.json` when adding a published post, then run:

```sh
pnpm thumbnails
pnpm thumbnails:check
```

If an image has not been generated yet, the list card removes its media column
after the image request fails instead of leaving an empty thumbnail region.


## Mail

Ghost needs SMTP for reliable transactional mail, including staff invites,
password resets, member sign-in links, and member signup emails. The compose
file reads `.env` as an `env_file`, so you can pass Ghost's native
nested mail config keys directly with double underscores.

For example, configure SMTP values in `.env` or the ignored
`secrets/ghost.env` staging file before encrypting it with SOPS:

```dotenv
GHOST_MAIL_TRANSPORT=SMTP
mail__from='dohyeon.kr <noreply@blog.dohyeon.kr>'
mail__options__host=smtp.resend.com
mail__options__port=465
mail__options__secure=true
mail__options__auth__user=resend
mail__options__auth__pass=re_replace_with_resend_api_key
```

`GHOST_MAIL_TRANSPORT=Direct` is only a bootstrap/default value. Most cloud
servers block or rate-limit direct outbound mail, and direct mail has poor
deliverability without SMTP-provider reputation, SPF, DKIM, and DMARC.

Resend accepts SMTP authentication before the sending domain is verified, but
the message will still fail during `DATA` with `550 The blog.dohyeon.kr domain
is not verified`. Add these public DNS records for `blog.dohyeon.kr` at the DNS
provider before expecting Ghost mail to work:

```text
TXT  resend._domainkey.blog  p=<resend-domainkey-public-key>
MX   send.blog               feedback-smtp.us-east-1.amazonses.com  priority 10
TXT  send.blog               v=spf1 include:amazonses.com ~all
```

Check DNS propagation from the server:

```sh
ssh dohyeon.kr 'dig +short TXT resend._domainkey.blog.dohyeon.kr; dig +short MX send.blog.dohyeon.kr; dig +short TXT send.blog.dohyeon.kr'
```

After changing mail values on the server, recreate the Ghost container so Docker
Compose injects the updated environment:

```sh
ssh dohyeon.kr 'cd /var/www/ghost-blog && docker compose up -d --force-recreate ghost'
```

## Secrets

Secrets are managed with SOPS + age. This service repository stores only public
age recipients and encrypted secret files. The age private key is stored in
Vault and is fetched only at decrypt/edit time.

Committed files:

```text
.sops.yaml
secrets/prod/ghost.env.enc
```

Vault location:

```text
kv/sops/dohyeon-kr/prod
field: age_key
```

Plaintext secret files are ignored by git:

```text
secrets/*.env
.env
.env.local
.age.key
*.agekey
*.decrypted.*
```

To decrypt the Ghost env for local Docker after authenticating to Vault:

```sh
vault login
make secrets
```

This fetches the age private key from Vault into `SOPS_AGE_KEY` for a single
process and writes the decrypted prod dotenv file to ignored `.env`.

To edit the encrypted Ghost environment file in place:

```sh
vault login
make secrets-edit
```

To create or replace the encrypted file from an ignored plaintext dotenv file:

```sh
cp .env.example secrets/ghost.env
$EDITOR secrets/ghost.env
make secrets-encrypt
rm secrets/ghost.env
```

## Deployment

Push to `main` or run the `Release & Deploy Ghost` workflow manually.

The current Compose contract explicitly uses SQLite. Deployment does not depend
on a MySQL migration flag: pushes to `main` run verification and release before
the restricted wrapper deploys the verified revision. Database migration is a
separate change and must not block theme updates.

The workflow:

1. runs semantic-release
2. enters the protected GitHub `production` environment
3. resolves the public `main` HEAD after semantic-release and passes only that
   40-character commit SHA to the restricted deployment wrapper:

```sh
sudo /usr/local/sbin/deploy-ghost-blog "$DEPLOY_SHA"
```

The self-hosted job has no repository or OIDC permissions and does not check out
the repository, contact Vault, run SOPS, or provide its workspace to root. The
root-owned wrapper independently verifies that the SHA is the public
`dohyeon-kr/dohyeon.kr` `main` HEAD over HTTPS, downloads that exact GitHub
archive into a private root temporary directory, and installs only the validated
Compose file, nginx config, and theme. It reuses the existing root-owned
`/var/www/ghost-blog/.env`; a missing, linked, non-root-owned, or overly
permissive file aborts deployment. It also requires the exact digest in the
root-owned `/etc/ghost-blog/image.env` to exist locally. The wrapper never pulls
a mutable tag and waits for the digest-pinned container health check.

Before enabling the new wrapper on an existing host, move the two deployment
asset directories out of the runner account's ownership. Do not recursively
change the Ghost content directory:

```sh
sudo chown root:root /var/www/ghost-blog /var/www/ghost-blog/themes
sudo chmod 755 /var/www/ghost-blog /var/www/ghost-blog/themes
sudo test -f /var/www/ghost-blog/.env
test "$(sudo stat -c %u /var/www/ghost-blog/.env)" = 0
sudo chmod 600 /var/www/ghost-blog/.env
sudo install -d -o root -g root -m 0755 /etc/ghost-blog
# Populate image.env from the currently reviewed local Ghost image digest.
sudo test -f /etc/ghost-blog/image.env
test "$(sudo stat -c %u /etc/ghost-blog/image.env)" = 0
sudo chmod 600 /etc/ghost-blog/image.env
```

The sudoers entry for the self-hosted runner must keep environment resetting
enabled and allow only `/usr/local/sbin/deploy-ghost-blog`; the wrapper itself
rejects extra arguments and non-SHA input.

`https://meetings.dohyeon.kr` is deployed outside this repository by the
internal polling deploy agent. The agent watches
`registry.dohyeon.kr/meeting-recorder:deploy-main` and runs Docker Compose on
the server when the tag digest changes.

The Ghost workflow should not run privileged deployment steps directly. If Ghost
deployment behavior needs to change, update the server wrapper and sudoers
configuration deliberately instead of adding inline privileged commands to
`.github/workflows/deploy.yml`.

Docker registry credentials for future CI jobs should follow the
`dohyeon-base` Vault OIDC example instead of GitHub repository secrets. This
Ghost deployment does not access Vault or need a Docker registry login step.

Useful server commands:

```sh
ssh dohyeon.kr 'cd /var/www/ghost-blog && docker compose ps'
ssh dohyeon.kr 'cd /var/www/ghost-blog && docker compose logs -f ghost'
```

Do not run an ad hoc server-side `docker compose pull`. Image updates require a
reviewed digest in `/etc/ghost-blog/image.env`, an explicit backup, and a normal
wrapper deployment of the current public `main` SHA.

## Nginx

The sample config is in `deploy/nginx/blog.dohyeon.kr.conf`. The deployment
wrapper is responsible for applying it on the server. The current server already
has a Let's Encrypt certificate at `/etc/letsencrypt/live/blog.dohyeon.kr`.

If rebuilding this on a fresh server, issue a certificate after DNS for
`blog.dohyeon.kr` points to the server:

```sh
ssh dohyeon.kr 'sudo certbot --nginx -d blog.dohyeon.kr'
```

## SQLite Note

This setup intentionally uses SQLite for the first Ghost install:

```env
GHOST_NODE_ENV=development
database__client=sqlite3
```

Ghost's supported production database is MySQL 8. Before treating this as a real
production blog, migrate the compose file to MySQL 8 and set
`GHOST_NODE_ENV=production`. Database migration is managed separately from the deployment workflow; the
current SQLite setup can receive verified theme and service updates.

## Service metrics

The theme can report visits to the [service metrics](https://github.com/dohyeon-kr/metrics)
collector. It is off until the custom theme setting `metrics_write_key` is filled in at
Ghost Admin → Settings → Design → Customize. The key is stored in the Ghost database, never in
this public repository. Only `page_view` is sent, with the path and no query, plus a
SHA-256 hash of a random browser id. GA4 and the visitor counter are unchanged.
`assets/js/service-metrics.js` is copied from the metrics repository (`clients/web/metrics.js`).

## Visit-record notice

`https://dohyeon.kr/privacy/` is the static page `themes/monoliquid/assets/privacy/index.html`,
mapped by the Nginx site config. It covers the portfolio, JUDO STUDIO, the blog and the link page.
Its switch sets the `metrics_optout=1` cookie for `dohyeon.kr`, which the service metrics client
reads on every site. Update the page whenever collected fields, retention or log rotation change.
