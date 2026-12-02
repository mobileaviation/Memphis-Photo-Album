# AGENTS.md

Instructions for agents working in this repo (MeMenTos: Vue 3 + Vite frontend,
FastAPI + SQLAlchemy + MariaDB backend).

## Verification gate

No linter, formatter or typecheck is configured — do not invent one. Run these
before claiming a change is done:

```powershell
# Backend, from backend/. Deps come from backend/vendor (gitignored, present
# locally); run.py inserts vendor into sys.path, but unittest does not.
$env:PYTHONPATH='vendor'
python -m unittest discover -s tests          # ~119 tests, ~25 s
python -m unittest tests.test_faces           # single module

# Frontend, from frontend/. Plain node assert scripts, no runner.
# README's test list is stale (missing activation, faces, ratings) — run all:
Get-ChildItem scripts -Filter 'test-*.mjs' | ForEach-Object {
  node $_.FullName; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

# Builds. Both root and sub-path must compile.
npm run build
$env:MEMENTOS_BASE_PATH='/photos/'; npm run build   # sub-path variant; reset env after

# Native mobile (Kotlin Multiplatform + Compose), from mobile/.
# Needs JDK 17 and Android SDK 35; iOS needs macOS/Xcode and is skipped here.
$env:JAVA_HOME = 'C:\path\to\jdk-17'
$env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
.\gradlew.bat :composeApp:assembleDebug
```

Also: `python frontend/scripts/test_branding.py` from the repo root (after a
build). `bash deploy/test-deploy-script.sh` needs bash — unavailable on this
Windows host (WSL has no distro, no Git Bash); skip it locally.

If `backend/vendor/` is missing (fresh clone), install
`backend/requirements.txt` into a venv instead and activate it. `test_faces.py`
asserts a working OpenCV detector, so cv2 must be importable
(`opencv-python-headless` is in requirements).

## Architecture

- `backend/app/main.py` owns the FastAPI app and lifespan: creates tables, runs
  additive migrations, seeds an empty DB, starts background workers.
- Schema changes are **not** Alembic: add columns/tables to `app/models.py` and a
  guarded `ADD COLUMN IF NOT EXISTS` entry to `app/migrations.py`. Startup applies
  both to existing MariaDB installs.
- Routers live in `backend/app/routers/` and must be registered in
  `backend/app/routers/__init__.py`.
- Background workers (face-scan queue, web push, Piwigo importer) run as
  in-process asyncio tasks — run exactly **one** API worker
  (`python run.py --host 127.0.0.1 --port 8000`). The API also serves the built
  frontend from `frontend/dist` on :8000; `npm run dev` serves :5173 and proxies
  `/api` to :8000.
- Sub-path deploys (`/photos/`): `MEMENTOS_BASE_PATH` is baked in at build time
  and drives the Vite base, Vue router, service-worker scope and API base.
  Frontend API/media URLs must go through `src/api.js` (`api`, `mediaUrl`,
  `faceCropUrl` use `APP_BASE`) — never hardcode `/api/...`.
- Auth: JWT in localStorage `memphis.token`. Media endpoints also accept
  `?token=<jwt>` because `<img>`/`<video>` cannot send headers
  (`deps.get_current_user` reads the query param) — new media routes need this.
- PWA/service worker is generated only by production builds. When verifying a
  new build locally, unregister the SW and clear caches first, or you see stale
  assets.

## Conventions and gotchas

- **i18n**: every literal `$t('...')`/`t('...')` key needs an entry in
  `frontend/src/locales/nl.js` (or `en.js`); `scripts/test-i18n.mjs` enforces
  this. nl.js is the primary dictionary; en.js only holds keys whose English
  text differs from the key itself.
- Frontend test scripts parse `<script setup>` blocks out of SFC source and
  eval them with stubbed Vue APIs. Refactoring component internals can break
  them with no compile error — run them after touching components.
- Shell is Windows PowerShell: `&&` is invalid (use `;`). Installed git is
  2.17.1: `git branch --show-current` fails, use `git rev-parse --abbrev-ref
  HEAD`. Keep `*.sh` files LF (`.gitattributes`).
- Never commit or force-add: `backend/.env`, `backend/.vapid-private.pem`,
  `backend/media/`, `backend/vendor/`, `frontend/node_modules/`,
  `frontend/dist/`, logs. All are already gitignored.
- Backend tests use SQLite fixtures — no MariaDB needed for tests. Running the
  app needs MariaDB plus `backend/.env` (copy from `backend/.env.example`).
- Dev login accounts (seeded, development only): `admin/Admin123!`,
  `mia/Member123!`, `vic/Viewer123!`, `sam/Viewer123!`.
