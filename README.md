# Datathon Platform (Django)

Pure datathon platform: **one event** (7 February 2026, 9:00 AM–7:00 PM IST). No organiser role. **Signup starts immediately** once the event exists; **everything is team-based**: one notebook per team, one submission flow per team, and **teams collect flags** (when any member passes a flag, the team has it). Datasets release at 9:00 AM IST; event ends 7:00 PM IST. Secure, on‑campus Kaggle‑style setup.

## Quick start (local)

1. Create `.env` from `.env.example`.
2. Start services:

```bash
docker-compose up --build
```

3. Create admin:

```bash
docker-compose exec web python manage.py createsuperuser
```

### Local run without Docker

**Option A – SQLite (no PostgreSQL needed)**

1. Create `.env` from `.env.example` and set:
   ```
   DB_ENGINE=django.db.backends.sqlite3
   ```
   (Comment out or remove the PostgreSQL `DB_NAME`/`DB_USER`/`DB_PASSWORD`/`DB_HOST` lines if you like; they are ignored when using SQLite.)

2. In the project directory with your venv activated:
   ```bash
   pip install -r requirements.txt
   python manage.py migrate
   python manage.py createsuperuser
   python manage.py runserver
   ```
   The database file will be `db.sqlite3` in the project root.

**Option B – PostgreSQL on your machine**

1. Create `.env` from `.env.example`. Use `DB_HOST=localhost` (or leave unset).
2. Create the database and user in PostgreSQL (as a superuser, e.g. `psql -U postgres`):
   ```sql
   CREATE USER datathon WITH PASSWORD 'datathon';
   CREATE DATABASE datathon OWNER datathon;
   GRANT ALL ON SCHEMA public TO datathon;
   ```
3. Run the same commands as in Option A (migrate, createsuperuser, runserver).

If your PostgreSQL user or password differ, set `DB_USER` and `DB_PASSWORD` in `.env` to match.

## Production deploy (Docker)

1. Create `.env.production` from `.env.production.example` and set real values.
2. Build and run:

```bash
docker-compose -f docker-compose.prod.yml up --build -d
```

3. Create admin:

```bash
docker-compose -f docker-compose.prod.yml exec web python manage.py createsuperuser
```

Notes:
- Static files are served by WhiteNoise in the app container.
- `entrypoint.sh` runs `migrate` and `collectstatic` on container start.

### Free-tier EC2 (e.g. t2.micro / t3.micro, 1 vCPU, 1 GB RAM)

- **Gunicorn:** Use 1–2 workers (e.g. `GUNICORN_WORKERS=1` in env). More workers use more RAM.
- **Notebook:** Code is run in **Google Colab or Jupyter** (local or hosted); there is no in-site cell execution.
- **Swap:** If the instance is tight on memory, add a small swap file so the app doesn’t get killed under load.

## Production deploy (without Docker)

On a Linux server (e.g. Ubuntu) with Python 3.11+, PostgreSQL, and Nginx:

1. **Prerequisites**
   - Python 3.11+ and `venv`
   - PostgreSQL (local or remote)
   - Nginx (or another reverse proxy) for SSL and proxying to Gunicorn

2. **Database**
   - Create DB and user, e.g.:
     ```sql
     CREATE DATABASE datathon;
     CREATE USER datathon WITH PASSWORD 'your-password';
     ALTER ROLE datathon SET client_encoding TO 'utf8';
     GRANT ALL PRIVILEGES ON DATABASE datathon TO datathon;
     GRANT ALL ON SCHEMA public TO datathon;
     ```

3. **App directory**
   ```bash
   cd /srv/datathon   # or your chosen path
   git clone <your-repo> .
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

4. **Environment**
   - Copy `.env.production.example` to `.env` (or set env vars another way).
   - Set: `DJANGO_SECRET_KEY`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `DB_HOST` (e.g. `localhost` or your DB server), `DB_PASSWORD`, and other production values.

5. **Migrate and static**
   ```bash
   python manage.py migrate --noinput
   python manage.py collectstatic --noinput
   mkdir -p media/team_notebooks media/team_zips
   python manage.py createsuperuser
   ```

6. **Run the app**
   - With Gunicorn directly (for testing):
     ```bash
     gunicorn config.wsgi:application --bind 127.0.0.1:8000 --workers 3 --timeout 120
     ```
   - For production, run Gunicorn under systemd (see `deploy/datathon.service`).

7. **Nginx**
   - Put SSL on Nginx and proxy to `127.0.0.1:8000`. Example config is in `deploy/nginx-datathon.conf`.

8. **7 PM IST backup**
   - Add a cron job (run as the same user that runs the app):
     ```bash
     0 19 * * * TZ=Asia/Kolkata /srv/datathon/.venv/bin/python /srv/datathon/manage.py generate_7pm_zips
     ```

Static and media are served by WhiteNoise and the app; for high traffic you can have Nginx serve `/static/` and `/media/` directly.

## Datathon schedule (single event)

This is a **pure datathon platform** with **one event**:

- **Datathon**: 7 February 2026
  - **Dataset release**: 9:00 AM IST (datasets become available at `/datasets/` and for download)
  - **End**: 7:00 PM IST — 7 PM IST backup ZIP is generated; **all users are auto-logged out and the platform is locked** (no one can log in or re-enter until an admin enables **Emergency unlock** in Platform settings).

There is no organiser role; the platform is self-service. **Team signup is open as soon as the event exists** (run `ensure_datathon_event`). One notebook per team; submissions and flag progress are per team.

## Core controls

- Global enable/disable + emergency unlock: `core.PlatformSettings`
- Single event: `events.Event` (slug `datathon`; created by `ensure_datathon_event`)
- Dataset release time: `core.datathon_schedule` (9:00 AM IST 7 Feb 2026)
- IP allowlist: `access_control.IPRange`
- Flags and validation rules: `flags.Flag`
- **No tab-switch lockout**: Focus events are logged only; there is no lock or warning for switching tabs (Colab/Jupyter workflow is allowed).

## Datasets and team notebooks

- **Datasets for everyone**: The two competition files in `dataset/` (`train.csv`, `transactions_datathon_ready.csv`) are listed and downloadable at **/datasets/** for all logged-in participants **from 9:00 AM IST on 7 February 2026** (before that, the page shows “Datasets release at 9:00 AM IST on 7 February 2026”).
- **Team notebook**: Each team has one `.ipynb` notebook. It is created automatically when a team is created (or on first access for existing teams). Participants download it from **Participant App** → “Download team notebook”.
- **7 PM IST backup ZIP**: At 7:00 PM IST, run the management command to generate a ZIP per team (both datasets + that team’s notebook). Participants can download it from **Participant App** → “Download 7 PM IST backup”.

  Schedule with cron (e.g. inside the web container or a worker):

  ```bash
  0 19 * * * TZ=Asia/Kolkata python /app/manage.py generate_7pm_zips
  ```

  Or run manually: `python manage.py generate_7pm_zips`
- **Notebook: Colab or Jupyter**. Participants download the team notebook and open it in **Google Colab or Jupyter** (local or hosted; no in-website notebook). Code runs in either environment. The `.ipynb` is available for download and is included in the 7 PM ZIP. **In Colab or Jupyter, everything works as usual:** `pip install`, all standard imports (pandas, numpy, sklearn, matplotlib, requests, etc.), and the starter cell loads data from files uploaded to Colab (`/content/`) or from the platform API if `PLATFORM_URL` is set.

## Flags (9 evaluation criteria)

The platform supports nine automatable flags. Participants submit JSON (or code artifacts) per flag; the backend evaluates and records pass/fail.

1. **Problem Statement** (`problem_statement`) — LLM-scored (Gemini, with Groq free-tier fallback). Set `GEMINI_API_KEY` and/or `GROQ_API_KEY` in env. Pass if score ≥ 6.
2. **Data Cleaning** (`data_cleaning`) — Schema check: no missing values, all numeric, min columns.
3. **Baseline Signal** (`baseline_signal`) — Metric (auc/rmse/f1) above random baseline + ε.
4. **Transactional Gain** (`transactional_gain`) — Delta (with − without transactions) ≥ threshold.
5. **Behavioral Heterogeneity** (`behavioral_heterogeneity`) — Dispersion (e.g. std) of per-user stats above minimum.
6. **Temporal Awareness** (`temporal_awareness`) — |recent − older| metric ≥ δ.
7. **Segment Sensitivity** (`segment_sensitivity`) — Segment metric gap ≥ δ.
8. **Robustness** (`robustness`) — Degradation (original − perturbed) ≤ tolerance.
9. **Key Insight** (`key_insight`) — Capstone: description + statistic + verification columns.

**Setup**

- Run once to create the single Datathon event (7 Feb 2026, 9:00 AM–7:00 PM IST):  
  `python manage.py ensure_datathon_event`
- Then create the nine flags:  
  `python manage.py create_datathon_flags`
- Optional: set `GEMINI_API_KEY` and/or `GROQ_API_KEY` (free at https://console.groq.com) in `.env` for LLM scoring. If Gemini fails (e.g. quota), Groq is used automatically.

**API** (authenticated)

- `GET /api/flags/` — List flags for the active event (with achieved status).
- `POST /api/flags/<code>/submit/` — Submit payload; returns `passed`, `score`, `feedback`.
- `GET /api/flags/submissions/` — My submissions (all or filter by `?code=...`).

Thresholds and options are stored in each `Flag.config` (editable in Django admin).

## Execution model

Code runs in **Google Colab or Jupyter** (local or hosted). Participants download the team notebook and open it in their chosen environment; there is no in-site code execution.

## Network restrictions: your internet + Colab/Jupyter + docs only

If you enforce on **your internet** so that (1) your website is only reachable from your network and (2) participant devices can only access your site, Colab/Jupyter, and documentation sites, **LLM APIs (Gemini, Groq, or Grok) will still work** for flag scoring.

Reason: **Flag scoring calls the LLM from your server**, not from the participant’s browser. The participant only talks to your site; your Django app then calls Gemini/Groq (and optionally Grok) from the **server**. So:

- **Restrict participant traffic** (e.g. Squid proxy, firewall) to: your site, `colab.research.google.com` (if using Colab), and doc sites (e.g. `*.python.org`, `pandas.pydata.org`, etc.). If participants use local Jupyter, no additional network access is needed. No need to allow participant access to any LLM API domain.
- **Server outbound**: The machine running Django (e.g. EC2 or your server) must be able to reach the LLM APIs. If that machine has normal outbound internet, nothing else is needed. If you also restrict **outbound** from the server, allowlist at least:
  - **Gemini**: `generativelanguage.googleapis.com` (and possibly other `*.googleapis.com` if needed)
  - **Groq**: `api.groq.com`
  - **Grok (xAI)** (if you add it later): `api.x.ai`

So: lock down participant access to your site + Colab/Jupyter + docs; keep (or allowlist) server → LLM API access, and Groq/Gemini (and Grok when you use it) will work.

## AWS free‑tier plan (high‑level)

- `EC2 t3.micro` (app + worker) or `ECS Fargate` with strict limits
- `RDS PostgreSQL` free‑tier (or single EC2 Postgres for dev)
- `S3` for datasets and logs
- `CloudWatch` for audit log export
- `Security Group` restricted to campus IP ranges
- `AWS Budgets` to enforce free‑tier guardrails
