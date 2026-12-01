# Gridstock API

Django REST Framework backend for Gridstock, a warehouse management app for a 5×5 shuttle-served floor (A1 is the transfer point, 24 storage locations). The UI, design notes and test results live in the UI repository, https://github.com/SunnyBhagwat35/gridstock-frontend: see its `README.md`, `DESIGN.md` and `AI_USAGE.md`.

Hosted: https://gridstock-api-sxsi.onrender.com (readiness `/health/`), deployed on Render's free tier from `render.yaml` (web service plus free Postgres). The free instance sleeps after about 15 minutes idle, so the first request then takes about 30–60 s.

## Requirements

- **Python 3.12** (tested with 3.12.10; 3.11+ should work).
- SQLite for local use (built in). Hosted deployments use Postgres through `DATABASE_URL`.

## Setup

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

Set the environment (see `.env.example`; placeholders only). At minimum for local use:

```bash
export SQLITE_PATH=./db.sqlite3
export EVAL_ADMIN_USERNAME=demo_admin        EVAL_ADMIN_PASSWORD=<12+ chars, no spaces>
export EVAL_AUDITOR_USERNAME=demo_auditor    EVAL_AUDITOR_PASSWORD=<12+ chars, no spaces>
export EVAL_TECHNICIAN_USERNAME=demo_technician EVAL_TECHNICIAN_PASSWORD=<12+ chars, no spaces>
```

Then:

```bash
python manage.py migrate --noinput
python manage.py seed_demo
python manage.py runserver 127.0.0.1:8000 --noreload
```

Readiness: `GET /health/` returns `{"status": "ok"}` without authentication.

### Commands

| Command | What it does |
|---|---|
| `seed_demo` | Creates or updates the three demo accounts from `EVAL_*`, the 25 locations and shuttle SH-01. Adds sample stock and its 7-day history **only if the database has no pallets**. Safe to repeat: no duplicates, existing data untouched. `--no-sample` skips stock. |
| `reset_demo --sqlite-file <path> --yes` | **Destructive.** Deletes all pallets and movements, then reseeds. Refuses unless the active database is SQLite *and* its file is exactly `<path>`. |

`evaluation.json` runs `seed_demo` after migrations and points readiness at `/health/`.

## Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `SQLITE_PATH` | `./db.sqlite3` | SQLite file (local). |
| `DATABASE_URL` | – | Postgres URL; overrides SQLite (hosted). |
| `DJANGO_SECRET_KEY` | insecure local key | **Required when hosted.** |
| `DJANGO_DEBUG` | `false` | |
| `DJANGO_ALLOWED_HOSTS` | `127.0.0.1,localhost` | Comma list. |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | UI origin(s). |
| `DJANGO_SECURE` / `CSRF_TRUSTED_ORIGINS` | off | HTTPS hardening behind a proxy. |
| `APP_TIME_ZONE` | `UTC` | Where "end of day" falls for the history chart. |
| `LOGIN_THROTTLE_RATE` | `30/min` | Login attempts per client IP. |
| `EVAL_*_USERNAME` / `EVAL_*_PASSWORD` | `demo_*` / – | Demo accounts for `seed_demo`. |

## API

All endpoints except `/health/` and login need `Authorization: Token <token>`.

| Method & path | Roles | Notes |
|---|---|---|
| `POST /api/auth/login/` | public | `{username, password}` → `{token, user}`. Same error for a wrong password and a removed account. Rate-limited. |
| `POST /api/auth/logout/` | any | Deletes the user's token. |
| `GET /api/auth/me/` | any | Current user and role. |
| `GET /api/locations/` | any | All 25 cells with status and pallet; polled by the UI. |
| `GET /api/pallets/?search=&status=` | any | In-stock pallets by default; `status=all` includes dispatched. |
| `POST /api/operations/load/` | admin, technician | `{pallet_number, barcode, product_name, quantity, location}`. |
| `POST /api/operations/unload/` | admin, technician | `{location, pallet_number?}`. `pallet_number` guards against a stale map. |
| `GET /api/movements/?limit=` | any | Activity log, newest first. |
| `GET /api/shuttle/` | any | Shuttle id, status, battery, position (from the database). |
| `GET /api/dashboard/` | admin, auditor | Counts, 7-day history, stock age, fill by row. |
| `GET/POST /api/users/` | admin | List; create auditor or technician. |
| `PATCH /api/users/<id>/` | admin | `{role}` or `{is_active}`; removing access revokes the token. |
| `POST /api/users/<id>/set-password/` | admin | Resets the password and signs the user out. |

Errors: `400` field errors as `{field: [message]}`, `401` no or invalid token, `403` wrong role, `409` conflict (occupied location, duplicate pallet or barcode in stock, stale unload) with `{detail, field?}`.

## Tests

```bash
python manage.py test
```

28 tests: auth, role enforcement on every protected endpoint, load and unload validation and conflicts, the database-level race guard, user administration safeguards, seed idempotency and the history calculation.

## Local vs hosted

| | Local evaluation | Hosted |
|---|---|---|
| Database | SQLite at `SQLITE_PATH` | Postgres via `DATABASE_URL` |
| Concurrency | SQLite serialises writers (20 s busy timeout) | Row locks (`select_for_update`) |
| Secrets | insecure fallback key | `DJANGO_SECRET_KEY` set |
| HTTPS | none | `DJANGO_SECURE=true` behind the provider's TLS |

The partial unique indexes that stop two pallets sharing a location work the same on both.
