# Linux server deployment

## Account activation e-mail

New accounts created by administrators start inactive. MeMenTos sends an
invitation so the recipient can activate the account and choose a password.
Links are single-use and expire after **5 days**. Administrators can use
**Resend invitation** in People to issue a new link; the previous link stops
working. After activation, a dedicated **Install app** offer appears, including
iPhone/iPad and browser-menu instructions when a native prompt is unavailable.

Configure an SMTP relay in `/opt/mementos/backend/.env`:

```dotenv
SMTP_HOST=smtp.example.com
SMTP_PORT=587
SMTP_SECURITY=starttls
SMTP_USERNAME=your-smtp-user
SMTP_PASSWORD=your-smtp-password
# Optional: use the sender authorized by your SMTP provider.
MAIL_FROM=MeMenTos <mementos@example.com>
```

Use `SMTP_SECURITY=ssl` with port 465 for implicit TLS, or `none` only for a
trusted local relay. Configure SPF/DKIM with your mail provider as appropriate.
Then run `sudo systemctl restart mementos`. SMTP credentials are preserved on
deployment updates and must never be committed.

Use **Send test e-mail** in People to verify delivery without creating an account.
Enter the destination address when prompted; the message shows the application
URL and SMTP server used, so a misconfiguration is easy to spot.
Uncheck **Include application link** to omit the app URL, and select
**Plain text only (no HTML)** to send a text-only message. These options can
be used independently and do not affect account invitations.
Select **Custom text only** to enter your own message (up to 10,000 characters).
This sends only that text as plain text, without the standard template, app URL
or SMTP details. The usual test-mail subject and sender headers are retained.

The deploy script sets `PUBLIC_BASE_URL` to the actual public URL, including
subfolders (for example `https://example.com/photos`), and sets the reply address
to `mementos@example.com`. The hostname is used without protocol, port or path.
For multiple hostnames, invitations use the primary deployment hostname.
Manual installations must set `PUBLIC_BASE_URL` themselves. Use HTTPS in
production; PWA installation also requires HTTPS (except localhost).

If mail is missing or delivery fails, the admin is explicitly warned. The account
remains inactive and can be retried with **Resend invitation** after fixing SMTP.
Delivery errors identify the failing stage (connection, TLS, authentication or
message delivery), an actionable reason, and a numeric SMTP status when available.
View the same diagnostics with `sudo journalctl -u mementos -n 100 --no-pager`.
Raw SMTP replies, passwords and activation links are deliberately not exposed.
The app does not log or return activation secrets. Changing a pending user's
e-mail invalidates the old link; resend the invitation to the new address.

`deploy/deploy-linux.sh` installs and updates MeMenTos on a Linux server from the
public Git repository. It provisions the system packages, Python environment,
frontend build, MariaDB database, systemd service and nginx reverse proxy.

The script is intended for a dedicated server or VM. Run it as **root** (normally
through `sudo`).

## Requirements

- A Linux distribution with **systemd** and one of: `apt`, `dnf`, `yum`, `pacman`
  or `zypper`.
- Python **3.11+**. On Ubuntu 22.04 the script installs Python 3.12 from the
  deadsnakes PPA automatically.
- Internet access to the Git repository, PyPI, npm and nodejs.org.
- For HTTPS: a DNS name pointing at the server and inbound TCP port 80/443.
- For a sub-path deployment (`--path /photos`): an existing enabled nginx site
  for the selected hostname. The script adds a managed `location` block to that
  site; it does not create a second server block for the same name.

Package names are provided for Debian/Ubuntu, RHEL/Fedora/Rocky/Alma, Arch and
openSUSE. The script uses the distribution package manager for nginx, MariaDB,
FFmpeg and build tools. Node.js 20.19+/22.12+ is used when present; otherwise an
official LTS build is installed under `/usr/local`.

## Quick start

Download the script, inspect it, then run it:

```bash
curl -fsSL \
  https://raw.githubusercontent.com/mobileaviation/Memphis-Photo-Album/main/deploy/deploy-linux.sh \
  -o /tmp/mementos-deploy.sh

less /tmp/mementos-deploy.sh
sudo bash /tmp/mementos-deploy.sh
```

If you already cloned the repository, run:

```bash
sudo bash deploy/deploy-linux.sh
```

The interactive prompts are:

1. **Base URL** — the script lists the `server_name` values already configured in
   nginx on this server. Pick one or more by number, or enter `n` for a new
   hostname. You can also type a new hostname directly. Multiple aliases are
   comma separated, for example `photos.example.com,www.photos.example.com`.
2. **HTTPS** — if the hostname is a DNS name, the script offers a free Let's
   Encrypt certificate and asks for a renewal email.
3. **Administrator password** — only when the database is new. Leave it empty to
   generate a strong password, which is printed once at the end.

By default the app is served at the root of the selected URL(s). Pass
`--path /photos` to add it below an existing nginx site instead. In sub-path
mode, select exactly one **existing** base URL; the script adds a managed
`location` block to that site's server block. There is no `n` (new hostname)
choice and no HTTPS prompt in this mode. The site's other aliases continue to
work. The app itself always lives at the selected path, not at a deeper
sub-path.

Use DNS names or IPv4 addresses without a port; IPv6 literals are not accepted.
Multiple base URLs are aliases for one app instance and are only supported for
root deployments.

If you set a custom `MEDIA_ROOT` in `backend/.env`, keep it outside `/home` and
`/root`; the systemd unit uses `ProtectHome=true`.

## What the script does

- Installs `git`, `curl`, nginx, MariaDB, Python build tools, OpenSSL and FFmpeg
  (FFmpeg is best-effort; still images work without it).
- Creates the system user `mementos` and clones the repository into
  `/opt/mementos` (configurable).
- Creates a Python virtual environment in `/opt/mementos/.venv` and installs
  `backend/requirements.txt`.
- Downloads the optional YuNet/SFace ONNX models into `/opt/mementos/backend/models`
  and verifies their SHA-256. The downloader resolves the Git LFS files and falls
  back to `curl`/`wget`. If it still fails, the deploy continues in detection-only
  mode; set `FACE_MODEL_BASE_URL` to a mirror (or copy the files manually) and
  rerun `backend/scripts/download_face_models.py` to retry.
- Runs `npm ci` and `npm run build` in `frontend/`. The build uses the selected
  base path, so PWA assets, API calls, routing and the service worker all stay
  under that path.
- Creates the MariaDB database `photoalbum` and application user
  `photoalbum_app`, with a generated password.
- Writes `backend/.env` with a generated `SECRET_KEY`, database credentials,
  CORS origins, an absolute `MEDIA_ROOT` and a VAPID contact.
- Creates tables, applies additive schema upgrades and seeds an empty database.
- Installs the `mementos` systemd service and starts it on `127.0.0.1:8000`.
- Root deployment: writes and validates a managed nginx server block, then
  reloads nginx.
- Sub-path deployment: writes a managed location snippet and adds a marked
  `include` line to the existing nginx site, then validates and reloads nginx.
- Optionally obtains and installs a Let's Encrypt certificate (root deployment).
- Opens TCP 80/443 in `ufw` or `firewalld` when that firewall is active.
  Plain nftables/iptables rules and cloud-provider firewalls are not changed;
  open those ports yourself.
- Enables `httpd_can_network_connect` when SELinux is enforcing.

The nginx configuration allows 256 MB request bodies, streams uploads to the
backend, uses long proxy timeouts for video processing, adds long-lived caching
for hashed `/assets/` files and does not cache `/api/` responses.

OpenStreetMap tiles require a browser `Referer`. The generated nginx config uses
`Referrer-Policy: strict-origin-when-cross-origin`; tile images explicitly send
only the app origin, not photo paths or tokens. If an older deployment shows
“403 Access blocked”, redeploy the updated frontend and rerun the deployment
script to refresh nginx. For manually managed nginx configs, replace
`Referrer-Policy "same-origin"` with `"strict-origin-when-cross-origin"`, validate
with `sudo nginx -t`, then reload nginx. Update/reload the installed PWA as well;
existing blocked tiles may remain in the browser cache until they expire.

## Non-interactive example

```bash
sudo bash deploy/deploy-linux.sh \
  --hostname photos.example.com,www.photos.example.com \
  --tls --email admin@example.com \
  --admin-password 'choose-a-strong-password' \
  --yes
```

Without `--tls`, the site is served over HTTP. Phone installation and push
notifications require HTTPS.

To add the app to an existing HTTPS site at `https://example.com/photos`:

```bash
sudo bash deploy/deploy-linux.sh \
  --hostname example.com \
  --path /photos \
  --admin-password 'choose-a-strong-password' \
  --yes
```

The existing site must already serve `example.com`. The script adds
`location = /photos` and `location ^~ /photos/` to that site and proxies them to
the backend. It does not run Certbot or modify the site's certificate settings.
If the existing site is HTTP-only, the app is also served over HTTP; enable
HTTPS for that site first. Pass `--tls` only after the site has an HTTPS server
block.

On a fresh database, `--yes` without `--admin-password` leaves the default
`admin` / `Admin123!` login active; the script prints a warning. Pass a strong
password or use the interactive prompt. A password passed on the command line can
appear in shell history and process listings, so prefer the prompt on shared
systems.

Other useful options:

```text
--repo URL          Git repository to deploy
--branch NAME       Branch to deploy (default: main)
--dir PATH          Installation directory (default: /opt/mementos)
--user NAME         Service user (default: mementos)
--port PORT         Local backend port (default: 8000)
--path PATH         Add the app below an existing site, e.g. --path /photos
--db-name NAME      MariaDB database (default: photoalbum)
--db-user NAME      MariaDB user (default: photoalbum_app)
--force-host        Allow a hostname already used by another nginx site
--no-firewall       Do not modify ufw/firewalld
--no-tls            Plain HTTP only
```

Run `sudo bash deploy/deploy-linux.sh --help` for the complete list.

## Existing base URLs and conflicts

The base-URL menu is built from `nginx -T`, so it includes the distribution's
site directories such as `/etc/nginx/sites-enabled/`, `/etc/nginx/conf.d/` and
`/etc/nginx/vhosts.d/`. For a root deployment,
selecting an existing name does not modify the other site; the script creates or
updates the managed `mementos.conf` server block for that name. For a sub-path
deployment, the selected name must already exist and the script adds a managed
include to its site instead.

If another enabled nginx site already uses the same `server_name`, nginx would
ignore one of the blocks. The script warns and asks before continuing, and
refuses in non-interactive mode. Use `--force-host` only after removing or
renaming the conflicting site. `--force-host` does not apply to sub-path
deployments.

## Sub-path deployment

Use `--path /photos` (or another URL path) to mount the app below an existing
site. The path is added to the selected existing base URL, for example
`https://example.com/photos`. The selected site keeps ownership of its root,
certificate, redirects and other locations.

A root deployment and a sub-path deployment cannot be active at the same time,
because the frontend is built for one base path. Remove an enabled
`mementos.conf` root site first; the script aborts if it finds one.

The script:

- builds the frontend with `MEMENTOS_BASE_PATH=/photos/`, so the Vue router,
  API client, media URLs, manifest, service worker and assets all use the
  sub-path;
- writes `/etc/nginx/snippets/mementos-location.conf` with the managed
  `location` blocks and a long-lived cache rule for `/photos/assets/`;
- inserts a marked `include` line after the matching `server_name` in the
  existing site's HTTPS server block (or HTTP if the site has no HTTPS block);
- validates the full nginx configuration and restores the site file if nginx
  rejects it;
- stores the target site in `/etc/nginx/mementos-subpath.state` so later runs
  can move or remove the include safely.

The existing site must be enabled and must have a `server_name` matching the
selected host. Wildcard entries such as `.example.com` are not treated as exact
matches; use a site that names the host exactly. If HTTP and HTTPS are split
across files, the single HTTPS file is used; the site's HTTP block should already
redirect to HTTPS. If several files match the same host, the script stops and
asks for a host that belongs to one site. If the site already defines a
conflicting `location` for the chosen path, nginx validation fails and the script
restores the previous files. Remove or rename that location first.

Re-running with the same `--path` updates the snippet and is idempotent. Running
without `--path` removes the managed include and snippet before applying a root
deployment; the existing site itself is left in place. Running with a different
`--path` removes the old include and adds the new one.

## Updates

Re-run the script. It stops the service, fetches the selected branch, resets the
checkout to that branch, reinstalls Python/npm dependencies, rebuilds the frontend
for the selected path, re-applies schema upgrades, restarts the service and
rewrites the nginx configuration. For a sub-path deployment it rewrites the
managed snippet and the marked include in the existing site.

Preserved across updates:

- MariaDB data and the generated database password
- `backend/media/` (or the custom `MEDIA_ROOT` in `.env`)
- `backend/.env` secrets and custom settings
- `backend/.vapid-private.pem` (Web Push signing key)
- Existing operator overrides such as `MAX_UPLOAD_MB`, `MAX_VIDEO_UPLOAD_MB`,
  `MAX_VIDEO_DURATION_SECONDS`, `TOKEN_EXPIRE_MINUTES`, `PIWIGO_ALLOWED_HOSTS`
  and `PIWIGO_MEDIA_HOSTS`

Managed by the script and rewritten on each run: `DB_*`, `SECRET_KEY`,
`CORS_ORIGINS`, `APP_NAME`, `VAPID_SUBJECT` (only if missing), the nginx
configuration and, for sub-path deployments, the managed snippet and marked
include line. If `MEDIA_ROOT` is set in `.env`, that path is kept.

Because the script uses `git reset --hard` and `git clean -fd`, do not keep
uncommitted code changes in the deployment directory. Local `.env`, media, the
VAPID key and the virtual environment are ignored by Git and remain in place.

## HTTPS and certificates

The script requests certificates with:

```bash
certbot certonly --nginx --cert-name <primary-host> -d <host> [...]
```

It does not let Certbot permanently rewrite the managed nginx file. After the
certificate exists, the script writes the TLS server block itself. Renewal is
handled by the distribution's Certbot timer, and the script installs a deploy
hook that reloads nginx after a successful renewal:

```bash
systemctl list-timers | grep certbot
```

If certificate issuance fails (DNS not pointing at the server, port 80 blocked),
the app remains available over HTTP and the script explains how to retry:

```bash
sudo bash deploy/deploy-linux.sh --hostname photos.example.com --tls --email you@example.com
```

Existing certificates are reused. Adding a new alias to an existing certificate
uses `--expand`. Certbot's own account/email settings are stored under
`/etc/letsencrypt/`; keep that directory in server backups.

Sub-path deployments never run Certbot. They inherit the existing site's scheme
and certificate; `--tls` is rejected if that site is HTTP-only, and `--no-tls`
does not downgrade an already-HTTPS site.

## Database

The script manages a local MariaDB instance and creates:

- database: `photoalbum`
- user: `photoalbum_app` at `localhost` and `127.0.0.1`
- password: generated and stored only in `backend/.env`

It first tries MariaDB root access through the Unix socket, which is the default
on Debian/Ubuntu and current RHEL-family installations. If that fails, an
interactive run prompts for the MariaDB root password. For `--yes` runs, export
`MYSQL_PWD` with the root password beforehand. If root login is unavailable,
create the database/user manually and run the rest of the script.

The script does not support an external database server. To use one, set up the
database manually, create `backend/.env`, and run the backend/frontend build
yourself (see [README.md](README.md)).

## Backups

Back up at least:

- the MariaDB database (`mariadb-dump photoalbum`)
- `backend/.env`
- `backend/media/` (or the configured `MEDIA_ROOT`)
- `backend/.vapid-private.pem`
- nginx site backups in `/var/backups/mementos/nginx` (the script keeps the latest
  five per edited file)

The VAPID key must remain stable; regenerating it invalidates existing push
subscriptions. Media files and the database must be backed up together for a
consistent restore.

Example database backup:

```bash
sudo mariadb-dump --single-transaction photoalbum | gzip > photoalbum-$(date +%F).sql.gz
```

## Security notes

The first-run seed creates demo albums and these advertised accounts:

| Role | Username | Password |
| --- | --- | --- |
| Administrator | `admin` | `Admin123!` |
| Member | `mia` | `Member123!` |
| Viewer | `vic` | `Viewer123!` |
| Viewer | `sam` | `Viewer123!` |

The script asks for a new administrator password on first install. It does not
remove the other demo accounts, and the login page still advertises them. Before
exposing the site publicly, sign in as the administrator, change/remove the demo
users and delete demo content, or disable the demo section in the frontend.

Also keep `backend/.env` and `backend/.vapid-private.pem` private (mode `600`),
use HTTPS, and do not expose port 8000 directly to the internet.

## Logs and troubleshooting

```bash
systemctl status mementos nginx mariadb
journalctl -u mementos -n 100 --no-pager
journalctl -u mementos -f
nginx -t
curl http://127.0.0.1:8000/api/health
```

Common issues:

- **`nginx -t` fails** — the script restores the previous config and stops.
  Check other nginx files for syntax errors.
- **502 Bad Gateway** — the backend is not running or not healthy; check
  `journalctl -u mementos`. Verify `curl http://127.0.0.1:8000/api/health`.
- **Certbot fails** — DNS must resolve to this server and inbound port 80 must be
  reachable. Check `/var/log/letsencrypt/letsencrypt.log`.
- **Port 80 already in use** — stop/disable the other web server before installing.
- **SELinux blocks the proxy** — the script sets
  `httpd_can_network_connect`; verify with `getsebool httpd_can_network_connect`.
- **Video uploads unavailable** — install `ffmpeg`/`ffprobe` or set
  `FFMPEG_PATH`/`FFPROBE_PATH` in `backend/.env`, then restart the service.
- **Piwigo on a LAN host is rejected** — add the exact hostname/IP to
  `PIWIGO_ALLOWED_HOSTS` in `backend/.env` and restart the service.
- **New base URL does not load** — confirm the DNS record and that
  `/etc/nginx/sites-enabled/mementos.conf` (Debian),
  `/etc/nginx/vhosts.d/mementos.conf` (openSUSE) or
  `/etc/nginx/conf.d/mementos.conf` is included by `nginx.conf`.
- **Sub-path returns the other site's page** — the managed `include` may be
  missing or in the wrong server block. Check
  `/etc/nginx/mementos-subpath.state`, run `nginx -T` and look for
  `/etc/nginx/snippets/mementos-location.conf`.
- **Sub-path deployment says the host has no existing site** — create and enable
  the nginx site for that hostname first, or use `--path /` for a root
  deployment.
- **Sub-path deployment says a root deployment is enabled** — remove
  `/etc/nginx/sites-enabled/mementos.conf`, `/etc/nginx/conf.d/mementos.conf`
  or `/etc/nginx/vhosts.d/mementos.conf` first. A root and a sub-path
  deployment cannot share one frontend build.
- **Sub-path deployment fails with a duplicate location** — the existing site
  already defines a location for the chosen path. Remove or rename it, then
  re-run; the script restores the site file when validation fails.

## Uninstall

Stop and remove the service first:

```bash
sudo systemctl disable --now mementos
sudo rm -f /etc/systemd/system/mementos.service
sudo systemctl daemon-reload
```

For a root deployment, remove the managed server block and reload nginx:

```bash
sudo rm -f /etc/nginx/sites-enabled/mementos.conf \
           /etc/nginx/sites-available/mementos.conf \
           /etc/nginx/vhosts.d/mementos.conf \
           /etc/nginx/conf.d/mementos.conf
sudo nginx -t && sudo systemctl reload nginx
```

For a sub-path deployment, **remove the marked block from the existing site
first**. Do not delete the snippet while the include line remains:

```nginx
# BEGIN MeMenTos subpath
include /etc/nginx/snippets/mementos-location.conf;
# END MeMenTos subpath
```

Then remove the snippet and state file and reload nginx:

```bash
sudo rm -f /etc/nginx/snippets/mementos-location.conf \
           /etc/nginx/mementos-subpath.state
sudo nginx -t && sudo systemctl reload nginx
```

The database, `/opt/mementos`, media and certificates are intentionally left in
place. Remove them only after taking a backup.
