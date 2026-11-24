#!/usr/bin/env bash
#
# MeMenTos Linux deployment / update script.
#
# Installs the app from the public Git repository, creates a Python virtual
# environment, builds the frontend, creates the MariaDB database and user, and
# configures nginx (optionally with a Let's Encrypt certificate). Re-running the
# script updates the installation and preserves the database, media, .env and
# VAPID key.
#
# Usage:
#   sudo bash deploy/deploy-linux.sh [options]
#
# Run with --help for the full option list.

set -Eeuo pipefail

DEFAULT_REPO="https://github.com/mobileaviation/Memphis-Photo-Album.git"

REPO_URL="${MEMENTOS_REPO:-$DEFAULT_REPO}"
BRANCH="main"
APP_DIR="/opt/mementos"
APP_USER="mementos"
BACKEND_PORT="8000"
DB_HOST="127.0.0.1"
DB_PORT="3306"
DB_NAME="photoalbum"
DB_USER="photoalbum_app"
HOST_INPUT=""
TLS_MODE="auto"
TLS_EMAIL="${MEMENTOS_TLS_EMAIL:-}"
ADMIN_PASSWORD=""
ASSUME_YES=0
FORCE_HOST=0
OPEN_FIREWALL=1
INTERACTIVE=1

HOSTS=()
EXISTING_HOSTS=()
PRIMARY=""
DB_PASSWORD=""
SECRET_KEY=""
TLS_ENABLED=0
TLS_ACTIVE=0
TLS_FAILED=0
SEEDED=0
GENERATED_ADMIN_PASSWORD=0
NGINX_BACKED_UP=0
NGINX_BACKUP=""
NGINX_LAYOUT=""
NGINX_SITE=""
DB_SERVICE=""
PKG_MANAGER=""
PYTHON_BIN="python3"
VENV=""
MEDIA_PATH=""

if [[ -t 1 ]]; then
  C_BLUE=$'\033[1;34m'
  C_YELLOW=$'\033[1;33m'
  C_RED=$'\033[1;31m'
  C_GREEN=$'\033[1;32m'
  C_RESET=$'\033[0m'
else
  C_BLUE=""
  C_YELLOW=""
  C_RED=""
  C_GREEN=""
  C_RESET=""
fi

log()  { printf '%s==>%s %s\n' "$C_BLUE" "$C_RESET" "$*"; }
ok()   { printf '%s  ok%s %s\n' "$C_GREEN" "$C_RESET" "$*"; }
warn() { printf '%swarning:%s %s\n' "$C_YELLOW" "$C_RESET" "$*" >&2; }
die()  { printf '%serror:%s %s\n' "$C_RED" "$C_RESET" "$*" >&2; exit 1; }

trap 'status=$?; if (( status != 0 )); then printf "\n%sDeployment failed (exit %s) at line %s: %s%s\n" "$C_RED" "$status" "$LINENO" "$BASH_COMMAND" "$C_RESET" >&2; fi' ERR

usage() {
  cat <<'EOF'
MeMenTos Linux deployment script

Usage:
  sudo bash deploy/deploy-linux.sh [options]

Options:
  --hostname LIST       Base URL hostname(s), comma separated, e.g.
                        photos.example.com,www.photos.example.com
                        If omitted, the script lists nginx base URLs found on
                        this server and lets you choose one, several, or enter
                        a new one.
  --tls                 Enable HTTPS using Let's Encrypt (asks for an email).
  --no-tls              Use plain HTTP only.
  --email ADDRESS       Let's Encrypt renewal email. Required with --tls in
                        non-interactive mode when no certificate exists yet.
  --repo URL            Git repository (default: the public MeMenTos repo).
  --branch NAME         Git branch to deploy (default: main).
  --dir PATH            Installation directory (default: /opt/mementos).
  --user NAME           System user that runs the app (default: mementos).
  --port PORT           Local backend port behind nginx (default: 8000).
  --db-name NAME        MariaDB database name (default: photoalbum).
  --db-user NAME        MariaDB application user (default: photoalbum_app).
  --admin-password PW   Set the administrator password on first install.
                        If omitted interactively, you are asked once; leaving
                        the answer empty generates a strong password.
  --force-host          Allow a hostname that is already used by another
                        nginx site (may produce a conflicting server name).
  --no-firewall         Do not open HTTP/HTTPS in ufw/firewalld.
  --yes, -y             Non-interactive mode. --hostname is then required.
  -h, --help            Show this help.

The app is always served at the root of the selected base URL(s). Sub-path
deployments (https://example.com/photos/) are not supported.

Re-running the script updates the code and dependencies, keeps the database,
backend/.env, backend/media and backend/.vapid-private.pem, and rewrites the
managed nginx configuration.
EOF
}

parse_args() {
  while (( $# )); do
    case "$1" in
      --hostname|--base-url)
        [[ $# -ge 2 ]] || die "$1 requires a value."
        HOST_INPUT="$2"; shift 2 ;;
      --tls) TLS_MODE="yes"; shift ;;
      --no-tls) TLS_MODE="no"; shift ;;
      --email)
        [[ $# -ge 2 ]] || die "--email requires a value."
        TLS_EMAIL="$2"; shift 2 ;;
      --repo)
        [[ $# -ge 2 ]] || die "--repo requires a value."
        REPO_URL="$2"; shift 2 ;;
      --branch)
        [[ $# -ge 2 ]] || die "--branch requires a value."
        BRANCH="$2"; shift 2 ;;
      --dir)
        [[ $# -ge 2 ]] || die "--dir requires a value."
        APP_DIR="$2"; shift 2 ;;
      --user)
        [[ $# -ge 2 ]] || die "--user requires a value."
        APP_USER="$2"; shift 2 ;;
      --port)
        [[ $# -ge 2 ]] || die "--port requires a value."
        BACKEND_PORT="$2"; shift 2 ;;
      --db-name)
        [[ $# -ge 2 ]] || die "--db-name requires a value."
        DB_NAME="$2"; shift 2 ;;
      --db-user)
        [[ $# -ge 2 ]] || die "--db-user requires a value."
        DB_USER="$2"; shift 2 ;;
      --admin-password)
        [[ $# -ge 2 ]] || die "--admin-password requires a value."
        ADMIN_PASSWORD="$2"; shift 2 ;;
      --force-host) FORCE_HOST=1; shift ;;
      --no-firewall) OPEN_FIREWALL=0; shift ;;
      --yes|-y) ASSUME_YES=1; shift ;;
      -h|--help) usage; exit 0 ;;
      *) die "Unknown option: $1 (use --help)" ;;
    esac
  done

  if (( ASSUME_YES == 1 )) || [[ ! -t 0 ]]; then
    INTERACTIVE=0
  fi
}

validate_args() {
  [[ $EUID -eq 0 ]] || die "Run this script as root: sudo bash $0"
  command -v systemctl >/dev/null 2>&1 || die "systemd is required (systemctl not found)."
  command -v runuser >/dev/null 2>&1 || die "runuser is required (part of util-linux)."

  [[ -n $REPO_URL ]] || die "The Git repository URL is empty."
  [[ -n $BRANCH && $BRANCH != *" "* ]] || die "Invalid branch name."
  [[ -n $APP_USER && $APP_USER =~ ^[a-z_][a-z0-9_-]*$ ]] || die "Invalid system user name: $APP_USER"
  [[ $APP_DIR == /* && $APP_DIR != "/" ]] || die "The installation directory must be an absolute path other than /."
  [[ $APP_DIR != *" "* ]] || die "The installation directory must not contain spaces."
  APP_DIR="${APP_DIR%/}"
  [[ $BACKEND_PORT =~ ^[0-9]+$ ]] && (( BACKEND_PORT >= 1 && BACKEND_PORT <= 65535 )) || die "Invalid backend port: $BACKEND_PORT"
  [[ $DB_NAME =~ ^[A-Za-z0-9_]+$ ]] || die "Invalid database name: $DB_NAME"
  [[ $DB_USER =~ ^[A-Za-z0-9_]+$ ]] || die "Invalid database user: $DB_USER"
  [[ $DB_PORT =~ ^[0-9]+$ ]] || die "Invalid database port: $DB_PORT"

  if (( INTERACTIVE == 0 )) && [[ -z $HOST_INPUT ]]; then
    die "--hostname is required in non-interactive mode."
  fi

  if [[ -n $ADMIN_PASSWORD ]] && (( ${#ADMIN_PASSWORD} < 8 )); then
    warn "The supplied administrator password is shorter than 8 characters."
  fi

  # Fail early on an invalid --hostname before installing packages.
  if [[ -n "$HOST_INPUT" ]]; then
    parse_host_list "$HOST_INPUT"
  fi
}

detect_package_manager() {
  if command -v apt-get >/dev/null 2>&1; then
    PKG_MANAGER="apt"
  elif command -v dnf >/dev/null 2>&1; then
    PKG_MANAGER="dnf"
  elif command -v yum >/dev/null 2>&1; then
    PKG_MANAGER="yum"
  elif command -v pacman >/dev/null 2>&1; then
    PKG_MANAGER="pacman"
  elif command -v zypper >/dev/null 2>&1; then
    PKG_MANAGER="zypper"
  else
    die "Unsupported Linux distribution: no apt, dnf, yum, pacman or zypper found."
  fi
  log "Package manager: $PKG_MANAGER"
}

pkg_install() {
  (( $# )) || return 0
  case "$PKG_MANAGER" in
    apt)
      DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends "$@" ;;
    dnf) dnf install -y "$@" ;;
    yum) yum install -y "$@" ;;
    pacman) pacman -Sy --needed --noconfirm "$@" ;;
    zypper) zypper --non-interactive install "$@" ;;
    *) die "Unsupported package manager: $PKG_MANAGER" ;;
  esac
}

install_packages() {
  log "Installing required system packages ..."
  if [[ $PKG_MANAGER == "apt" ]]; then
    apt-get update -qq
  elif [[ $PKG_MANAGER == "dnf" || $PKG_MANAGER == "yum" ]]; then
    pkg_install epel-release >/dev/null 2>&1 || true
  fi

  case "$PKG_MANAGER" in
    apt)
      pkg_install git curl ca-certificates openssl tar nginx \
        python3 python3-venv python3-dev build-essential \
        mariadb-server mariadb-client ;;
    dnf|yum)
      pkg_install git curl ca-certificates openssl tar nginx \
        python3 python3-devel python3-pip gcc gcc-c++ make \
        mariadb-server mariadb ;;
    pacman)
      pkg_install git curl ca-certificates openssl tar nginx \
        python base-devel mariadb ;;
    zypper)
      pkg_install git curl ca-certificates openssl tar nginx \
        python3 python3-devel gcc gcc-c++ make \
        mariadb mariadb-client ;;
  esac

  if ! command -v ffmpeg >/dev/null 2>&1 || ! command -v ffprobe >/dev/null 2>&1; then
    log "Installing FFmpeg for video and Live Photo support ..."
    if ! pkg_install ffmpeg; then
      warn "FFmpeg could not be installed automatically. Still images will work;"
      warn "video and Live Photo uploads will be unavailable until FFmpeg/FFprobe"
      warn "are installed (for RHEL-family systems, enable EPEL or RPM Fusion)."
    fi
  fi

  command -v git >/dev/null 2>&1 || die "git is not available."
  command -v curl >/dev/null 2>&1 || die "curl is not available."
  command -v nginx >/dev/null 2>&1 || die "nginx is not available."

  if command -v ffmpeg >/dev/null 2>&1; then
    ok "FFmpeg: $(ffmpeg -version 2>/dev/null | head -n 1)"
  fi
}

ensure_python() {
  if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
    PYTHON_BIN="python3"
  fi

  if "$PYTHON_BIN" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
    ok "Python: $("$PYTHON_BIN" --version 2>&1)"
    return 0
  fi

  if [[ $PKG_MANAGER == "apt" ]] && grep -Eq '^(ID|ID_LIKE)=.*ubuntu' /etc/os-release 2>/dev/null; then
    log "Python is older than 3.11; adding the deadsnakes PPA for Python 3.12 ..."
    pkg_install software-properties-common
    add-apt-repository -y ppa:deadsnakes/ppa
    apt-get update -qq
    pkg_install python3.12 python3.12-venv python3.12-dev
    PYTHON_BIN="python3.12"
    "$PYTHON_BIN" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)'
    ok "Python: $("$PYTHON_BIN" --version 2>&1)"
    return 0
  fi

  # RHEL 9 ships Python 3.9 as python3; a versioned interpreter comes from
  # AppStream. Check for an existing one first, then install it if needed.
  local candidate
  for candidate in python3.13 python3.12 python3.11; do
    if command -v "$candidate" >/dev/null 2>&1 &&
      "$candidate" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
      PYTHON_BIN="$candidate"
      ok "Python: $("$PYTHON_BIN" --version 2>&1)"
      return 0
    fi
  done

  if [[ $PKG_MANAGER == "dnf" || $PKG_MANAGER == "yum" ]]; then
    for candidate in python3.12 python3.11; do
      log "Installing $candidate from the distribution ..."
      if pkg_install "$candidate" "${candidate}-devel"; then
        pkg_install "${candidate}-pip" >/dev/null 2>&1 || true
        if command -v "$candidate" >/dev/null 2>&1 &&
          "$candidate" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
          PYTHON_BIN="$candidate"
          ok "Python: $("$PYTHON_BIN" --version 2>&1)"
          return 0
        fi
      fi
    done
  fi

  die "Python 3.11 or newer is required. Install it and re-run the script."
}

node_is_usable() {
  command -v node >/dev/null 2>&1 &&
    command -v npm >/dev/null 2>&1 &&
    node -e 'const [a,b]=process.versions.node.split(".").map(Number); process.exit(a>22||(a===22&&b>=12)||(a===20&&b>=19)?0:1)' 2>/dev/null
}

ensure_node() {
  if node_is_usable; then
    ok "Node.js: $(node --version) / npm $(npm --version)"
    return 0
  fi

  log "Installing Node.js LTS from nodejs.org ..."
  local arch version tmp
  case "$(uname -m)" in
    x86_64|amd64) arch="x64" ;;
    aarch64|arm64) arch="arm64" ;;
    *) die "Unsupported CPU architecture for Node.js: $(uname -m)" ;;
  esac

  version=$(
    "$PYTHON_BIN" - <<'PY'
import json
import urllib.request

with urllib.request.urlopen("https://nodejs.org/dist/index.json", timeout=30) as response:
    releases = json.load(response)

preferred = next((row["version"] for row in releases if row.get("lts") and row["version"].startswith("v22.")), None)
latest_lts = preferred or next(row["version"] for row in releases if row.get("lts"))
print(latest_lts)
PY
  )

  tmp="$(mktemp -d)"
  if ! curl -fsSL --retry 3 --retry-delay 2 \
    "https://nodejs.org/dist/${version}/node-${version}-linux-${arch}.tar.gz" \
    -o "$tmp/node.tar.gz"; then
    rm -rf "$tmp"
    die "Could not download Node.js ${version}."
  fi
  tar -xzf "$tmp/node.tar.gz" -C /usr/local --strip-components=1
  rm -rf "$tmp"
  hash -r

  node_is_usable || die "Node.js installation failed; Node.js 20.19+ or 22.12+ is required."
  ok "Node.js: $(node --version) / npm $(npm --version)"
}

ensure_app_user() {
  local nologin
  nologin="$(command -v nologin || echo /bin/false)"

  if ! getent group "$APP_USER" >/dev/null 2>&1; then
    groupadd --system "$APP_USER"
  fi
  if ! id -u "$APP_USER" >/dev/null 2>&1; then
    useradd --system --gid "$APP_USER" --home-dir "$APP_DIR" \
      --no-create-home --shell "$nologin" "$APP_USER"
  fi

  install -d -m 0755 "$APP_DIR"
  chown "$APP_USER:$APP_USER" "$APP_DIR"
}

fetch_source() {
  if [[ -d "$APP_DIR/.git" ]]; then
    log "Updating source code from $REPO_URL ($BRANCH) ..."
    GIT_TERMINAL_PROMPT=0 git -c "safe.directory=$APP_DIR" -C "$APP_DIR" remote set-url origin "$REPO_URL"
    GIT_TERMINAL_PROMPT=0 git -c "safe.directory=$APP_DIR" -C "$APP_DIR" fetch --prune --depth 1 origin "$BRANCH"
    GIT_TERMINAL_PROMPT=0 git -c "safe.directory=$APP_DIR" -C "$APP_DIR" reset --hard FETCH_HEAD
    GIT_TERMINAL_PROMPT=0 git -c "safe.directory=$APP_DIR" -C "$APP_DIR" clean -fdq
  else
    if [[ -d "$APP_DIR" ]] && [[ -n "$(ls -A "$APP_DIR" 2>/dev/null)" ]]; then
      die "$APP_DIR exists but is not a Git checkout. Move it aside or choose another --dir."
    fi
    log "Cloning $REPO_URL ($BRANCH) into $APP_DIR ..."
    install -d -m 0755 "$APP_DIR"
    GIT_TERMINAL_PROMPT=0 git clone --depth 1 --branch "$BRANCH" "$REPO_URL" "$APP_DIR"
  fi

  [[ -f "$APP_DIR/backend/requirements.txt" && -f "$APP_DIR/frontend/package.json" ]] ||
    die "The repository does not look like MeMenTos (missing backend/frontend files)."
}

install_python_dependencies() {
  VENV="$APP_DIR/.venv"
  log "Creating the Python virtual environment ..."
  rm -rf "$VENV"
  "$PYTHON_BIN" -m venv "$VENV"
  "$VENV/bin/python" -m pip install --upgrade pip wheel
  log "Installing Python dependencies ..."
  "$VENV/bin/python" -m pip install -r "$APP_DIR/backend/requirements.txt"
  ok "Python dependencies installed."
}

build_frontend() {
  log "Installing frontend dependencies and building ..."
  (
    cd "$APP_DIR/frontend"
    if [[ -f package-lock.json ]]; then
      npm ci --no-audit --no-fund
    else
      npm install --no-audit --no-fund
    fi
    npm run build
  )
  [[ -f "$APP_DIR/frontend/dist/index.html" ]] || die "The frontend build did not produce frontend/dist/index.html."
  ok "Frontend built."
}

configure_nginx_paths() {
  if [[ -d /etc/nginx/sites-available && -d /etc/nginx/sites-enabled ]]; then
    NGINX_LAYOUT="debian"
    NGINX_SITE="/etc/nginx/sites-available/mementos.conf"
  else
    NGINX_LAYOUT="confd"
    NGINX_SITE="/etc/nginx/conf.d/mementos.conf"
  fi
}

start_services() {
  if systemctl list-unit-files --type=service 2>/dev/null | grep -q '^mariadb\.service'; then
    DB_SERVICE="mariadb"
  elif systemctl list-unit-files --type=service 2>/dev/null | grep -q '^mysql\.service'; then
    DB_SERVICE="mysql"
  else
    die "Neither mariadb.service nor mysql.service is installed."
  fi

  systemctl enable --now "$DB_SERVICE"
  systemctl enable --now nginx
  ok "MariaDB and nginx are running."
}

current_nginx_hosts() {
  [[ -f "$NGINX_SITE" ]] || return 0
  awk '/^[[:space:]]*server_name[[:space:]]/ {
         for (i = 2; i <= NF; i++) {
           name = $i
           gsub(/;/, "", name)
           if (name != "" && name != "_") print tolower(name)
         }
       }' "$NGINX_SITE" | sort -u
}

existing_nginx_hosts() {
  {
    nginx -T 2>/dev/null || true
  } | awk '/^[[:space:]]*server_name[[:space:]]/ {
           for (i = 2; i <= NF; i++) {
             name = $i
             gsub(/;/, "", name)
             if (name == "" || name == "_" || name == "localhost") continue
             if (name ~ /[?*$]/) continue
             print tolower(name)
           }
         }' | sort -u
}

normalize_host() {
  local raw="$1"
  local host="${raw,,}"
  host="${host#http://}"
  host="${host#https://}"
  if [[ "$host" == */* ]]; then
    local path="${host#*/}"
    [[ -z "$path" || "$path" == "/" ]] ||
      die "Sub-path deployments are not supported: $raw (use the hostname only)."
  fi
  host="${host%%/*}"
  host="${host%.}"
  [[ -n "$host" ]] || die "Empty base URL."
  [[ "$host" != *":"* ]] || die "Base URLs with ports are not supported: $raw"
  [[ "$host" =~ ^[a-z0-9]([a-z0-9.-]*[a-z0-9])?$ ]] || die "Invalid hostname: $raw"
  [[ "$host" != *".."* ]] || die "Invalid hostname: $raw"
  printf '%s\n' "$host"
}

parse_host_list() {
  local raw="$1"
  local token host index
  local -a tokens=()
  local -a parsed=()
  HOSTS=()

  raw="${raw//,/ }"
  read -ra tokens <<< "$raw"

  for token in "${tokens[@]}"; do
    [[ -n "$token" ]] || continue
    if [[ "$token" =~ ^[0-9]+$ ]] && (( ${#EXISTING_HOSTS[@]} > 0 )); then
      index=$((token - 1))
      (( index >= 0 && index < ${#EXISTING_HOSTS[@]} )) ||
        die "Selection $token is out of range."
      token="${EXISTING_HOSTS[$index]}"
    fi
    host="$(normalize_host "$token")"
    parsed+=("$host")
  done

  (( ${#parsed[@]} )) || die "No base URL was selected."
  (( ${#parsed[@]} <= 10 )) || die "Select at most 10 base URLs."

  local seen=" "
  for host in "${parsed[@]}"; do
    [[ "$seen" == *" $host "* ]] && continue
    seen+="$host "
    HOSTS+=("$host")
  done

  (( ${#HOSTS[@]} )) || die "No base URL was selected."
}

select_hostnames() {
  if [[ -n "$HOST_INPUT" ]]; then
    parse_host_list "$HOST_INPUT"
  else
    (( INTERACTIVE == 1 )) || die "--hostname is required in non-interactive mode."

    local current
    current="$(current_nginx_hosts | paste -sd, -)"

    mapfile -t EXISTING_HOSTS < <(existing_nginx_hosts)

    echo
    if (( ${#EXISTING_HOSTS[@]} > 0 )); then
      log "Base URLs already configured in nginx on this server:"
      local i
      for i in "${!EXISTING_HOSTS[@]}"; do
        printf '  %d) %s\n' "$((i + 1))" "${EXISTING_HOSTS[$i]}"
      done
      printf '  n) Add a new base URL\n'
    fi

    local prompt="Base URL or hostname"
    [[ -n "$current" ]] && prompt+=" [keep: $current]"
    prompt+=": "

    local answer=""
    read -r -p "$prompt" answer || true

    if [[ -z "$answer" && -n "$current" ]]; then
      answer="$current"
    fi
    if [[ -z "$answer" ]]; then
      read -r -p "Enter the domain or IP address for this site: " answer || true
    fi
    if [[ "${answer,,}" == "n" || "${answer,,}" == "new" ]]; then
      read -r -p "New base URL or hostname (comma separated for aliases): " answer || true
    fi
    [[ -n "$answer" ]] || die "No base URL was provided."

    parse_host_list "$answer"
  fi

  PRIMARY="${HOSTS[0]}"
  log "Base URL(s): ${HOSTS[*]}"
}

host_used_elsewhere() {
  local host="$1"
  local file
  for file in /etc/nginx/sites-enabled/* /etc/nginx/conf.d/*.conf; do
    [[ -f "$file" ]] || continue
    [[ "$(basename "$file")" == "mementos.conf" ]] && continue
    if awk -v host="$host" '
      /^[[:space:]]*server_name[[:space:]]/ {
        for (i = 2; i <= NF; i++) {
          name = tolower($i)
          gsub(/;/, "", name)
          if (name == host) found = 1
        }
      }
      END { exit(found ? 0 : 1) }
    ' "$file"; then
      printf '%s\n' "$file"
    fi
  done
}

check_host_conflicts() {
  local host conflicts reply
  for host in "${HOSTS[@]}"; do
    conflicts="$(host_used_elsewhere "$host" || true)"
    [[ -n "$conflicts" ]] || continue

    warn "Base URL $host is already used by another nginx site:"
    printf '  %s\n' "$conflicts" >&2
    if (( FORCE_HOST == 1 )); then
      warn "Continuing because --force-host was supplied. nginx may ignore one of the server blocks."
    elif (( INTERACTIVE == 1 )); then
      read -r -p "Add a second nginx server block for $host anyway? [y/N] " reply || true
      [[ "${reply,,}" == y* ]] || die "Choose another base URL, or remove/disable the other site."
    else
      die "Base URL $host is already configured elsewhere. Use --force-host only if you understand the conflict."
    fi
  done
}

decide_tls() {
  local cert="/etc/letsencrypt/live/$PRIMARY/fullchain.pem"
  local all_domains=1 host

  for host in "${HOSTS[@]}"; do
    if [[ "$host" != *.* || ! "$host" =~ [a-z] ]]; then
      all_domains=0
    fi
  done

  case "$TLS_MODE" in
    yes)
      TLS_ENABLED=1
      ;;
    no)
      TLS_ENABLED=0
      ;;
    auto)
      if (( INTERACTIVE == 1 )) && (( all_domains == 1 )); then
        local reply=""
        read -r -p "Enable HTTPS with a free Let's Encrypt certificate? [Y/n] " reply || true
        if [[ "${reply,,}" == n* ]]; then
          TLS_ENABLED=0
        else
          TLS_ENABLED=1
        fi
      elif [[ -f "$cert" ]]; then
        TLS_ENABLED=1
      else
        TLS_ENABLED=0
      fi
      ;;
  esac

  if (( TLS_ENABLED == 1 )); then
    (( all_domains == 1 )) ||
      die "HTTPS requires DNS hostnames; one of the selected base URLs is an IP address or localhost."

    if [[ -z "$TLS_EMAIL" ]]; then
      if (( INTERACTIVE == 1 )); then
        read -r -p "Email address for Let's Encrypt renewal notices: " TLS_EMAIL || true
      elif [[ ! -f "$cert" ]]; then
        die "--email is required with --tls in non-interactive mode."
      fi
    fi
    if [[ -n "$TLS_EMAIL" ]]; then
      [[ "$TLS_EMAIL" == *@*.* ]] || die "Enter a valid email address for Let's Encrypt."
    fi
  fi
}

random_secret() {
  "$PYTHON_BIN" -c 'import secrets; print(secrets.token_urlsafe(48))'
}

env_value() {
  local file="$1" key="$2"
  "$PYTHON_BIN" - "$file" "$key" <<'PY'
import pathlib
import sys

path = pathlib.Path(sys.argv[1])
key = sys.argv[2]
if path.is_file():
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith(key + "="):
            value = line.split("=", 1)[1]
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            print(value)
            break
PY
}

write_env_file() {
  local env_file="$APP_DIR/backend/.env"
  local cors="" host existing_vapid="" existing_media=""
  local existing_password="" existing_secret=""

  install -d -m 0755 "$APP_DIR/backend"

  if [[ -f "$env_file" ]]; then
    existing_password="$(env_value "$env_file" DB_PASSWORD)"
    existing_secret="$(env_value "$env_file" SECRET_KEY)"
    existing_vapid="$(env_value "$env_file" VAPID_SUBJECT)"
    existing_media="$(env_value "$env_file" MEDIA_ROOT)"
  fi

  if [[ -z "$existing_media" ]]; then
    MEDIA_PATH="$APP_DIR/backend/media"
  elif [[ "$existing_media" == /* ]]; then
    MEDIA_PATH="$existing_media"
  else
    MEDIA_PATH="$APP_DIR/backend/$existing_media"
  fi

  if [[ -n "$existing_password" && "$existing_password" != REPLACE_WITH_* ]]; then
    DB_PASSWORD="$existing_password"
  else
    DB_PASSWORD="$(random_secret)"
  fi

  if [[ -n "$existing_secret" && "$existing_secret" != REPLACE_WITH_* ]]; then
    SECRET_KEY="$existing_secret"
  else
    SECRET_KEY="$(random_secret)"
  fi

  for host in "${HOSTS[@]}"; do
    cors+="${cors:+,}http://${host},https://${host}"
  done
  cors+=",http://localhost:${BACKEND_PORT},http://127.0.0.1:${BACKEND_PORT}"

  if [[ -z "$existing_vapid" || "$existing_vapid" == "mailto:you@example.com" ]]; then
    if [[ -n "$TLS_EMAIL" ]]; then
      existing_vapid="mailto:${TLS_EMAIL}"
    else
      existing_vapid="mailto:admin@${PRIMARY}"
    fi
  fi

  MEMENTOS_ENV_FILE="$env_file" \
  MEMENTOS_DB_HOST="$DB_HOST" \
  MEMENTOS_DB_PORT="$DB_PORT" \
  MEMENTOS_DB_NAME="$DB_NAME" \
  MEMENTOS_DB_USER="$DB_USER" \
  MEMENTOS_DB_PASSWORD="$DB_PASSWORD" \
  MEMENTOS_SECRET_KEY="$SECRET_KEY" \
  MEMENTOS_CORS_ORIGINS="$cors" \
  MEMENTOS_MEDIA_ROOT="$MEDIA_PATH" \
  MEMENTOS_VAPID_SUBJECT="$existing_vapid" \
  "$PYTHON_BIN" - <<'PY'
import os
import pathlib
import tempfile

path = pathlib.Path(os.environ["MEMENTOS_ENV_FILE"])
lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []

existing = {}
for line in lines:
    if "=" in line and not line.lstrip().startswith("#"):
        key, value = line.split("=", 1)
        existing[key.strip()] = value

updates = {
    "APP_NAME": "MeMenTos",
    "DB_HOST": os.environ["MEMENTOS_DB_HOST"],
    "DB_PORT": os.environ["MEMENTOS_DB_PORT"],
    "DB_NAME": os.environ["MEMENTOS_DB_NAME"],
    "DB_USER": os.environ["MEMENTOS_DB_USER"],
    "DB_PASSWORD": os.environ["MEMENTOS_DB_PASSWORD"],
    "SECRET_KEY": os.environ["MEMENTOS_SECRET_KEY"],
    "CORS_ORIGINS": os.environ["MEMENTOS_CORS_ORIGINS"],
    "VAPID_SUBJECT": os.environ["MEMENTOS_VAPID_SUBJECT"],
}

# Keep existing operator overrides; only fill in defaults that are missing.
defaults = {
    "TOKEN_EXPIRE_MINUTES": "10080",
    "MEDIA_ROOT": os.environ["MEMENTOS_MEDIA_ROOT"],
    "MAX_UPLOAD_MB": "30",
    "MAX_VIDEO_UPLOAD_MB": "200",
    "MAX_VIDEO_DURATION_SECONDS": "600",
}
for key, value in defaults.items():
    if key not in existing:
        updates[key] = value

result = []
seen = set()
for line in lines:
    if "=" in line and not line.lstrip().startswith("#"):
        key = line.split("=", 1)[0].strip()
        if key in updates:
            result.append(f"{key}={updates[key]}")
            seen.add(key)
            continue
    result.append(line)

for key, value in updates.items():
    if key not in seen:
        result.append(f"{key}={value}")

fd, temporary = tempfile.mkstemp(dir=str(path.parent), prefix=".env.")
with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
    handle.write("\n".join(result).rstrip("\n") + "\n")
os.chmod(temporary, 0o600)
os.replace(temporary, path)
PY

  chmod 600 "$env_file"
  chown "$APP_USER:$APP_USER" "$env_file"
  ok "Wrote $env_file"
}

create_database() {
  local client auth=(-uroot)
  local escaped_password root_password=""

  if command -v mariadb >/dev/null 2>&1; then
    client="mariadb"
  elif command -v mysql >/dev/null 2>&1; then
    client="mysql"
  else
    die "No MariaDB/MySQL client is available."
  fi

  if ! "$client" -uroot -e 'SELECT 1' >/dev/null 2>&1; then
    if (( INTERACTIVE == 1 )); then
      read -r -s -p "MariaDB root password (leave empty to use socket authentication): " root_password || true
      echo
    fi
    if [[ -n "$root_password" ]]; then
      if ! MYSQL_PWD="$root_password" "$client" -uroot -e 'SELECT 1' >/dev/null 2>&1; then
        die "Cannot connect to MariaDB as root with the supplied password."
      fi
      export MYSQL_PWD="$root_password"
    else
      auth=()
      if ! "$client" -e 'SELECT 1' >/dev/null 2>&1; then
        die "Cannot connect to MariaDB as root. Ensure $DB_SERVICE is running and root socket authentication is available."
      fi
    fi
  fi

  escaped_password="${DB_PASSWORD//\\/\\\\}"
  escaped_password="${escaped_password//\'/\'\'}"

  log "Creating/updating database $DB_NAME and user $DB_USER ..."
  "$client" "${auth[@]}" <<SQL
CREATE DATABASE IF NOT EXISTS \`${DB_NAME}\` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS '${DB_USER}'@'localhost' IDENTIFIED BY '${escaped_password}';
ALTER USER '${DB_USER}'@'localhost' IDENTIFIED BY '${escaped_password}';
CREATE USER IF NOT EXISTS '${DB_USER}'@'127.0.0.1' IDENTIFIED BY '${escaped_password}';
ALTER USER '${DB_USER}'@'127.0.0.1' IDENTIFIED BY '${escaped_password}';
GRANT ALL PRIVILEGES ON \`${DB_NAME}\`.* TO '${DB_USER}'@'localhost';
GRANT ALL PRIVILEGES ON \`${DB_NAME}\`.* TO '${DB_USER}'@'127.0.0.1';
FLUSH PRIVILEGES;
SQL
  unset MYSQL_PWD
  ok "Database ready."
}

set_ownership() {
  [[ -n "$MEDIA_PATH" ]] || MEDIA_PATH="$APP_DIR/backend/media"
  install -d -o "$APP_USER" -g "$APP_USER" -m 0750 "$MEDIA_PATH"

  # Media can be large; skip the recursive metadata walk there. -h avoids
  # following symlinks that the service user could have created in the tree.
  find "$APP_DIR" -path "$MEDIA_PATH" -prune -o \
    -exec chown -h "$APP_USER:$APP_USER" {} +
  chown "$APP_USER:$APP_USER" "$MEDIA_PATH"
  chmod 600 "$APP_DIR/backend/.env" 2>/dev/null || true
}

bootstrap_database() {
  log "Applying database schema and seeding an empty database ..."
  local output
  output="$(
    cd "$APP_DIR/backend"
    runuser -u "$APP_USER" -- env HOME="$APP_DIR" "$VENV/bin/python" - <<'PY'
from app.database import Base, SessionLocal, engine
from app.migrations import upgrade_schema
from app.seed import seed_database
from app.models import User

Base.metadata.create_all(bind=engine)
upgrade_schema(engine)
with SessionLocal() as db:
    empty = db.query(User).count() == 0
    seed_database(db)
    print("SEEDED" if empty else "EXISTING")
PY
  )"
  if [[ "$output" == *SEEDED* ]]; then
    SEEDED=1
    ok "Empty database seeded."
  else
    ok "Existing database kept."
  fi
}

set_admin_password() {
  MEMENTOS_ADMIN_PASSWORD="$ADMIN_PASSWORD" \
    runuser -u "$APP_USER" -- env HOME="$APP_DIR" \
      MEMENTOS_ADMIN_PASSWORD="$ADMIN_PASSWORD" \
      "$VENV/bin/python" - <<'PY'
import os

from app.database import SessionLocal
from app.models import User
from app.security import hash_password

password = os.environ["MEMENTOS_ADMIN_PASSWORD"]
with SessionLocal() as db:
    admin = db.query(User).filter(User.role == "admin").order_by(User.id).first()
    if admin is None:
        raise SystemExit("No administrator account found.")
    admin.password_hash = hash_password(password)
    db.commit()
    print(f"Administrator password updated for {admin.username}.")
PY
}

handle_admin_password() {
  (( SEEDED == 1 )) || return 0

  if [[ -z "$ADMIN_PASSWORD" ]] && (( INTERACTIVE == 1 )); then
    local answer=""
    read -r -s -p "Administrator password (leave empty to generate one): " answer || true
    echo
    if [[ -n "$answer" ]]; then
      ADMIN_PASSWORD="$answer"
    else
      ADMIN_PASSWORD="$(random_secret)"
      GENERATED_ADMIN_PASSWORD=1
    fi
  fi

  if [[ -n "$ADMIN_PASSWORD" ]]; then
    set_admin_password
    ok "Administrator password set."
  else
    warn "The default administrator login admin / Admin123! is still active."
    warn "Change it after signing in, or re-run with --admin-password."
  fi
}

write_systemd_unit() {
  log "Writing systemd service ..."
  cat > /etc/systemd/system/mementos.service <<EOF
[Unit]
Description=MeMenTos photo album
Documentation=$REPO_URL
After=network-online.target ${DB_SERVICE}.service
Wants=network-online.target

[Service]
Type=simple
User=$APP_USER
Group=$APP_USER
WorkingDirectory=$APP_DIR/backend
Environment=PYTHONUNBUFFERED=1
Environment=HOME=$APP_DIR
Environment=PATH=/usr/local/bin:/usr/bin:/bin
ExecStart=$VENV/bin/python run.py --host 127.0.0.1 --port $BACKEND_PORT
Restart=on-failure
RestartSec=3
TimeoutStopSec=30
NoNewPrivileges=true
PrivateTmp=true
ProtectHome=true
ProtectSystem=full
ReadWritePaths=$APP_DIR/backend
UMask=0077

[Install]
WantedBy=multi-user.target
EOF

  systemctl daemon-reload
  systemctl enable mementos.service >/dev/null
  systemctl restart mementos.service
  ok "MeMenTos service started."
}

wait_for_backend() {
  log "Waiting for the backend health check ..."
  local attempt health
  health="$(mktemp)"

  for (( attempt = 1; attempt <= 60; attempt++ )); do
    if curl -fsS --max-time 3 "http://127.0.0.1:${BACKEND_PORT}/api/health" -o "$health" 2>/dev/null; then
      if "$PYTHON_BIN" - "$health" <<'PY' 2>/dev/null
import json
import sys

with open(sys.argv[1], encoding="utf-8") as handle:
    data = json.load(handle)
healthy = data.get("database") == "up" and data.get("app") == "MeMenTos"
raise SystemExit(0 if healthy else 1)
PY
      then
        rm -f "$health"
        ok "Backend is healthy."
        return 0
      fi
    fi
    sleep 1
  done

  rm -f "$health"
  journalctl -u mementos.service -n 40 --no-pager >&2 || true
  return 1
}

ipv6_listen() {
  if [[ -f /proc/net/if_inet6 ]]; then
    printf '    listen [::]:%s;\n' "$1"
  fi
}

nginx_proxy_common() {
  cat <<'EOF'
    server_tokens off;
    client_max_body_size 256m;
    client_body_timeout 300s;
    gzip on;
    gzip_proxied any;
    gzip_min_length 1024;
    gzip_types text/plain text/css application/javascript application/json application/manifest+json image/svg+xml;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Forwarded-Host $host;
    proxy_set_header Connection "";
    proxy_read_timeout 1800s;
    proxy_send_timeout 1800s;
    proxy_request_buffering off;

    location /assets/ {
        proxy_pass http://mementos_backend;
        proxy_hide_header Cache-Control;
        add_header Cache-Control "public, max-age=31536000, immutable" always;
        add_header Strict-Transport-Security "max-age=31536000" always;
        add_header X-Content-Type-Options "nosniff" always;
        add_header Referrer-Policy "same-origin" always;
        add_header X-Frame-Options "DENY" always;
    }

    location / {
        proxy_pass http://mementos_backend;
        add_header Strict-Transport-Security "max-age=31536000" always;
        add_header X-Content-Type-Options "nosniff" always;
        add_header Referrer-Policy "same-origin" always;
        add_header X-Frame-Options "DENY" always;
    }
EOF
}

write_nginx_config() {
  local tls="$1"
  local tmp
  tmp="$(mktemp)"

  {
    cat <<EOF
# Managed by the MeMenTos deployment script. Re-run the script instead of
# editing this file; manual changes are overwritten on the next deployment.
# Generated: $(date -u +%Y-%m-%dT%H:%M:%SZ)

upstream mementos_backend {
    server 127.0.0.1:${BACKEND_PORT};
    keepalive 16;
}
EOF

    if (( tls == 1 )); then
      cat <<EOF

server {
    listen 80;
$(ipv6_listen 80)
    server_name ${HOSTS[*]};
    server_tokens off;

    location / {
        return 301 https://\$host\$request_uri;
    }
}
EOF
    else
      cat <<EOF

server {
    listen 80;
$(ipv6_listen 80)
    server_name ${HOSTS[*]};
EOF
      nginx_proxy_common
      echo "}"
    fi

    if (( tls == 1 )); then
      cat <<EOF

server {
    listen 443 ssl;
$(ipv6_listen 443)
    server_name ${HOSTS[*]};

    ssl_certificate     /etc/letsencrypt/live/${PRIMARY}/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/${PRIMARY}/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_prefer_server_ciphers off;
    ssl_session_cache shared:MeMenTosTLS:10m;
    ssl_session_timeout 1d;
    ssl_session_tickets off;
EOF
      nginx_proxy_common
      echo "}"
    fi
  } > "$tmp"

  install -m 0644 "$tmp" "$NGINX_SITE"
  rm -f "$tmp"

  if [[ "$NGINX_LAYOUT" == "debian" ]]; then
    ln -sfn "$NGINX_SITE" /etc/nginx/sites-enabled/mementos.conf
  fi
}

backup_nginx_config() {
  (( NGINX_BACKED_UP == 0 )) || return 0
  NGINX_BACKED_UP=1
  if [[ -f "$NGINX_SITE" ]]; then
    NGINX_BACKUP="$NGINX_SITE.bak.$(date -u +%Y%m%d%H%M%S)"
    cp -a "$NGINX_SITE" "$NGINX_BACKUP"
    log "Backed up the existing nginx config to $NGINX_BACKUP"
  fi
}

restore_nginx_config() {
  if [[ -n "$NGINX_BACKUP" && -f "$NGINX_BACKUP" ]]; then
    cp -a "$NGINX_BACKUP" "$NGINX_SITE"
  else
    rm -f "$NGINX_SITE"
    [[ "$NGINX_LAYOUT" == "debian" ]] && rm -f /etc/nginx/sites-enabled/mementos.conf
  fi
}

prune_nginx_backups() {
  local -a backups=()
  mapfile -t backups < <(ls -1t "$NGINX_SITE".bak.* 2>/dev/null || true)
  if (( ${#backups[@]} > 5 )); then
    rm -f "${backups[@]:5}"
  fi
}

apply_nginx_config() {
  local tls="$1"
  backup_nginx_config
  write_nginx_config "$tls"

  if ! nginx -t; then
    warn "nginx rejected the generated configuration; restoring the previous file."
    restore_nginx_config
    die "Fix the nginx configuration and re-run the script."
  fi

  systemctl reload nginx
  prune_nginx_backups
  ok "nginx configuration applied (${HOSTS[*]})."
}

install_renewal_hook() {
  install -d -m 0755 /etc/letsencrypt/renewal-hooks/deploy
  cat > /etc/letsencrypt/renewal-hooks/deploy/reload-nginx.sh <<'EOF'
#!/bin/sh
systemctl reload nginx
EOF
  chmod 0755 /etc/letsencrypt/renewal-hooks/deploy/reload-nginx.sh
}

install_certbot() {
  log "Installing Certbot ..."
  case "$PKG_MANAGER" in
    apt) pkg_install certbot python3-certbot-nginx ;;
    dnf|yum) pkg_install certbot python3-certbot-nginx ;;
    pacman) pkg_install certbot certbot-nginx ;;
    zypper) pkg_install certbot python3-certbot-nginx ;;
    *) return 1 ;;
  esac
  command -v certbot >/dev/null 2>&1
}

certificate_covers_hosts() {
  local cert="$1" host name found
  local -a names=()

  mapfile -t names < <(
    openssl x509 -in "$cert" -noout -text 2>/dev/null |
      grep -o 'DNS:[^,]*' |
      sed 's/^DNS://' |
      tr '[:upper:]' '[:lower:]' |
      tr -d ' '
  )
  (( ${#names[@]} > 0 )) || return 1

  for host in "${HOSTS[@]}"; do
    found=0
    for name in "${names[@]}"; do
      if [[ "$name" == "$host" ]]; then
        found=1
        break
      fi
      if [[ "$name" == \*.* && "$host" == *"${name#\*}" ]]; then
        found=1
        break
      fi
    done
    (( found == 1 )) || return 1
  done
  return 0
}

ensure_certificate() {
  local cert="/etc/letsencrypt/live/$PRIMARY/fullchain.pem"
  local host

  if [[ -f "$cert" ]] && certificate_covers_hosts "$cert"; then
    ok "Using the existing TLS certificate for $PRIMARY."
    return 0
  fi

  if [[ -f "$cert" && -z "$TLS_EMAIL" ]]; then
    warn "The existing certificate does not cover all selected hostnames and no"
    warn "renewal email is configured; keeping the existing certificate."
    return 0
  fi

  if ! command -v certbot >/dev/null 2>&1; then
    install_certbot || {
      warn "Certbot could not be installed."
      return 1
    }
  fi

  log "Requesting a Let's Encrypt certificate for ${HOSTS[*]} ..."
  local -a args=(
    certonly --nginx --non-interactive --agree-tos --no-eff-email
    --keep-until-expiring --expand --cert-name "$PRIMARY"
    -m "$TLS_EMAIL"
  )
  for host in "${HOSTS[@]}"; do
    args+=(-d "$host")
  done

  if certbot "${args[@]}"; then
    [[ -f "$cert" ]] && return 0
    warn "Certbot finished but $cert was not created."
    return 1
  fi

  if [[ -f "$cert" ]]; then
    warn "Certificate expansion/renewal failed; using the existing certificate."
    warn "Some selected hostnames may not be covered by it."
    return 0
  fi

  warn "Could not obtain a certificate. DNS must point to this server and port 80"
  warn "must be reachable from the internet. The site will stay on HTTP."
  return 1
}

configure_firewall() {
  (( OPEN_FIREWALL == 1 )) || return 0

  if command -v ufw >/dev/null 2>&1 && ufw status 2>/dev/null | grep -q '^Status: active'; then
    ufw allow 80/tcp >/dev/null 2>&1 || true
    ufw allow 443/tcp >/dev/null 2>&1 || true
    ok "Opened TCP 80/443 in ufw."
  fi

  if command -v firewall-cmd >/dev/null 2>&1 && systemctl is-active --quiet firewalld; then
    firewall-cmd --permanent --add-service=http >/dev/null 2>&1 || true
    firewall-cmd --permanent --add-service=https >/dev/null 2>&1 || true
    firewall-cmd --reload >/dev/null 2>&1 || true
    ok "Opened HTTP/HTTPS in firewalld."
  fi
}

configure_selinux() {
  if command -v getenforce >/dev/null 2>&1 && [[ "$(getenforce 2>/dev/null)" == "Enforcing" ]]; then
    if command -v setsebool >/dev/null 2>&1; then
      setsebool -P httpd_can_network_connect 1 || warn "Could not enable httpd_can_network_connect for SELinux."
      ok "Enabled SELinux network connections for nginx."
    else
      warn "SELinux is enforcing but setsebool is unavailable; nginx may not reach the backend."
    fi
  fi
}

configure_nginx_and_tls() {
  configure_nginx_paths
  configure_firewall
  configure_selinux

  apply_nginx_config 0

  if (( TLS_ENABLED == 1 )); then
    if ensure_certificate; then
      TLS_ACTIVE=1
      install_renewal_hook
      apply_nginx_config 1
    else
      TLS_FAILED=1
      warn "Continuing without HTTPS. Re-run the script after fixing DNS/port 80."
    fi
  fi

  if ! nginx -T 2>/dev/null | grep -q 'upstream mementos_backend'; then
    die "nginx did not load $NGINX_SITE. Check that nginx.conf includes the configuration directory."
  fi

  if (( TLS_ACTIVE == 1 )); then
    if curl -fsS --max-time 10 --resolve "$PRIMARY:443:127.0.0.1" \
      "https://$PRIMARY/api/health" -o /dev/null 2>/dev/null; then
      ok "HTTPS proxy check passed."
    else
      warn "The local HTTPS proxy check failed. Check DNS, certificates and SELinux."
    fi
  elif curl -fsS --max-time 10 -H "Host: $PRIMARY" \
    "http://127.0.0.1/api/health" -o /dev/null 2>/dev/null; then
    ok "HTTP proxy check passed."
  else
    warn "The local HTTP proxy check failed. Check nginx and SELinux."
  fi
}

print_summary() {
  local scheme="http" host url hosts_csv tls_hint=""
  (( TLS_ACTIVE == 1 )) && scheme="https"

  hosts_csv="$(printf '%s,' "${HOSTS[@]}")"
  hosts_csv="${hosts_csv%,}"
  [[ "$TLS_MODE" == "no" ]] && tls_hint=" --no-tls"

  echo
  printf '%sMeMenTos is deployed.%s\n' "$C_GREEN" "$C_RESET"
  echo
  for host in "${HOSTS[@]}"; do
    url="${scheme}://${host}"
    printf '  URL:      %s\n' "$url"
  done
  printf '  App dir:  %s\n' "$APP_DIR"
  printf '  Service:  systemctl status mementos\n'
  printf '  Logs:     journalctl -u mementos -f\n'
  printf '  Config:   %s/backend/.env\n' "$APP_DIR"
  printf '  Media:    %s\n' "$MEDIA_PATH"
  printf '  Nginx:    %s\n' "$NGINX_SITE"
  echo
  printf '  Update:   sudo bash %s/deploy/deploy-linux.sh --hostname %s%s\n' "$APP_DIR" "$hosts_csv" "$tls_hint"
  echo

  if (( GENERATED_ADMIN_PASSWORD == 1 )); then
    printf '%sAdministrator password (shown once): %s%s\n\n' "$C_YELLOW" "$ADMIN_PASSWORD" "$C_RESET"
  fi

  if (( SEEDED == 1 )); then
    warn "Demo accounts and demo albums were created. The login page advertises"
    warn "admin / Admin123!, mia / Member123! and vic|sam / Viewer123!."
    warn "Change the administrator password and remove demo users/content before"
    warn "exposing this site to untrusted users."
  fi

  if (( TLS_FAILED == 1 )); then
    warn "HTTPS is not active because no certificate could be issued."
    warn "Point DNS at this server, open port 80, then re-run with --tls --email you@example.com."
  elif (( TLS_ACTIVE == 0 )); then
    warn "This site is served over plain HTTP. Phone installation and push"
    warn "notifications require HTTPS; re-run with --tls --email you@example.com."
  fi

  echo "Back up backend/.env, backend/media/, backend/.vapid-private.pem and the database."
}

main() {
  parse_args "$@"
  validate_args
  detect_package_manager
  install_packages
  ensure_python
  ensure_node
  ensure_app_user

  configure_nginx_paths
  start_services

  select_hostnames
  check_host_conflicts
  decide_tls

  # Only stop the running app once the interactive choices are settled.
  systemctl stop mementos.service 2>/dev/null || true

  fetch_source
  write_env_file
  install_python_dependencies
  build_frontend
  create_database
  set_ownership
  bootstrap_database
  handle_admin_password

  write_systemd_unit
  wait_for_backend || die "The backend did not become healthy. See: journalctl -u mementos -n 80"
  configure_nginx_and_tls

  print_summary
}

main "$@"
