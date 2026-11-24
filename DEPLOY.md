# Linux server deployment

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

The app is always served at the root of the selected URL(s). Sub-path deployments
such as `https://example.com/photos/` are not supported. Use DNS names or IPv4
addresses without a port; IPv6 literals are not accepted. Multiple base URLs are
aliases for one app instance.

If you set a custom `MEDIA_ROOT` in `backend/.env`, keep it outside `/home` and
`/root`; the systemd unit uses `ProtectHome=true`.

## What the script does

- Installs `git`, `curl`, nginx, MariaDB, Python build tools, OpenSSL and FFmpeg
  (FFmpeg is best-effort; still images work without it).
- Creates the system user `mementos` and clones the repository into
  `/opt/mementos` (configurable).
- Creates a Python virtual environment in `/opt/mementos/.venv` and installs
  `backend/requirements.txt`.
- Runs `npm ci` and `npm run build` in `frontend/`.
- Creates the MariaDB database `photoalbum` and application user
  `photoalbum_app`, with a generated password.
- Writes `backend/.env` with a generated `SECRET_KEY`, database credentials,
  CORS origins, an absolute `MEDIA_ROOT` and a VAPID contact.
- Creates tables, applies additive schema upgrades and seeds an empty database.
- Installs the `mementos` systemd service and starts it on `127.0.0.1:8000`.
- Writes and validates an nginx server block, then reloads nginx.
- Optionally obtains and installs a Let's Encrypt certificate.
- Opens TCP 80/443 in `ufw` or `firewalld` when that firewall is active.
  Plain nftables/iptables rules and cloud-provider firewalls are not changed;
  open those ports yourself.
- Enables `httpd_can_network_connect` when SELinux is enforcing.

The nginx configuration allows 256 MB request bodies, streams uploads to the
backend, uses long proxy timeouts for video processing, adds long-lived caching
for hashed `/assets/` files and does not cache `/api/` responses.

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
--db-name NAME      MariaDB database (default: photoalbum)
--db-user NAME      MariaDB user (default: photoalbum_app)
--force-host        Allow a hostname already used by another nginx site
--no-firewall       Do not modify ufw/firewalld
--no-tls            Plain HTTP only
```

Run `sudo bash deploy/deploy-linux.sh --help` for the complete list.

## Existing base URLs and conflicts

The base-URL menu is built from `nginx -T`, so it includes both
`/etc/nginx/sites-enabled/` and `/etc/nginx/conf.d/`. Selecting an existing name
does not modify the other site; it creates/updates the managed
`mementos.conf` server block for that name.

If another enabled nginx site already uses the same `server_name`, nginx would
ignore one of the blocks. The script warns and asks before continuing, and
refuses in non-interactive mode. Use `--force-host` only after removing or
renaming the conflicting site.

## Updates

Re-run the script. It stops the service, fetches the selected branch, resets the
checkout to that branch, reinstalls Python/npm dependencies, rebuilds the frontend,
re-applies schema upgrades, restarts the service and rewrites the nginx config.

Preserved across updates:

- MariaDB data and the generated database password
- `backend/media/` (or the custom `MEDIA_ROOT` in `.env`)
- `backend/.env` secrets and custom settings
- `backend/.vapid-private.pem` (Web Push signing key)
- Existing operator overrides such as `MAX_UPLOAD_MB`, `MAX_VIDEO_UPLOAD_MB`,
  `MAX_VIDEO_DURATION_SECONDS`, `TOKEN_EXPIRE_MINUTES`, `PIWIGO_ALLOWED_HOSTS`
  and `PIWIGO_MEDIA_HOSTS`

Managed by the script and rewritten on each run: `DB_*`, `SECRET_KEY`,
`CORS_ORIGINS`, `APP_NAME`, `VAPID_SUBJECT` (only if missing) and the nginx
configuration. If `MEDIA_ROOT` is set in `.env`, that path is kept.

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
  `/etc/nginx/sites-enabled/mementos.conf` (Debian) or
  `/etc/nginx/conf.d/mementos.conf` is included by `nginx.conf`.

## Uninstall

```bash
sudo systemctl disable --now mementos
sudo rm -f /etc/systemd/system/mementos.service
sudo systemctl daemon-reload

sudo rm -f /etc/nginx/sites-enabled/mementos.conf \
           /etc/nginx/sites-available/mementos.conf \
           /etc/nginx/conf.d/mementos.conf
sudo nginx -t && sudo systemctl reload nginx
```

The database, `/opt/mementos`, media and certificates are intentionally left in
place. Remove them only after taking a backup.
