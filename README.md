# Datathon Platform - How It Works

A Django-based datathon platform for **IIFT Kolkata Momentum 2026** — a single-day competition (7 February 2026, 9:00 AM–7:02 PM IST) where teams compete by completing 9 machine learning flags. This document explains **how the platform actually works** under the hood.

---

## 🎯 What This Platform Does

Teams sign up, download datasets at 9 AM IST, work in Google Colab/Jupyter notebooks, submit flag responses, get AI-scored feedback, and unlock flags. The platform tracks progress, enforces time windows, logs activity, and generates backups at 7 PM IST.

---

## 🏗️ Architecture Overview

```
┌─────────────┐
│   Browser   │ ← Participants access the website
└──────┬──────┘
       │ HTTP/HTTPS
       ▼
┌─────────────────────────────────┐
│      Nginx (Reverse Proxy)      │ ← SSL termination, static files
└──────────────┬──────────────────┘
               │
       ┌───────┴───────┐
       │               │
       ▼               ▼
┌─────────────┐  ┌─────────────┐
│  Gunicorn  │  │  PostgreSQL │ ← Django app (workers) + Database
│  (Django)  │  │             │
└──────┬──────┘  └─────────────┘
       │
       ├─→ Groq API (LLM scoring)
       ├─→ Gemini API (fallback LLM)
       └─→ File system (datasets, notebooks)
```

**Tech Stack:**
- **Backend**: Django 6.0 + Django REST Framework
- **Database**: PostgreSQL (production) or SQLite (development)
- **Web Server**: Nginx → Gunicorn (WSGI)
- **AI Scoring**: Groq API (primary), Gemini API (fallback)
- **Static Files**: WhiteNoise middleware
- **Deployment**: EC2 (Ubuntu) with systemd, or Docker

---

## 🔄 How The Platform Works: Request Flow

### 1. **User Authentication & Access Control**

**Middleware Chain** (runs on every request):

```
Request → EventWindowMiddleware → IPAllowlistMiddleware → SessionAuditMiddleware → View
```

**EventWindowMiddleware** (`access_control/middleware.py`):
- Checks if platform is enabled (`PlatformSettings.platform_enabled`)
- Verifies current time is within event window (9 AM–7:02 PM IST)
- At 7:02 PM IST: auto-logouts everyone, redirects to `/event-ended/` (unless emergency unlock is enabled)
- Caches platform settings and active event (30s TTL) to reduce DB queries
- Logs access attempts (throttled: max 1 per user/path per 90 seconds)

**IPAllowlistMiddleware**:
- If `enforce_ip_allowlist` is enabled, checks if request IP is in allowed ranges (`IPRange` model)
- Uses cached IP ranges (30s TTL)

**SessionAuditMiddleware** (`monitoring/middleware.py`):
- Tracks user sessions (`SessionLog`) — throttled to once per session per 5 minutes
- Records login IP and timestamp

**Result**: Users can only access the platform during the event window, from allowed IPs, and all access is logged.

---

### 2. **Team Signup & Notebook Management**

**Signup Flow** (`accounts/views.py`):
1. User fills team signup form (team name, password, members)
2. Creates `User` accounts for each member
3. Creates `Team` and `TeamMembership` records
4. Auto-generates a Jupyter notebook (`TeamNotebook`) via signal (`notebooks/signals.py`)
5. Notebook is stored in `media/team_notebooks/team_{id}.ipynb`

**Notebook Access** (`core/views.py` → `code_page`):
- Participants download their team notebook from `/code/`
- They open it in **Google Colab** or **Jupyter** (local or hosted)
- Code runs in Colab/Jupyter, not on the platform
- Notebook includes starter cells that can load data from uploaded files or the platform API

**Why External Notebooks?**
- No need to run Python code on the server (saves resources)
- Participants get full Colab/Jupyter features (GPU, libraries, etc.)
- Platform focuses on flag submission and scoring

---

### 3. **Dataset Release & Download**

**Schedule** (`core/datathon_schedule.py`):
- Datasets release at **9:00 AM IST** (`datasets_released()`)
- Event ends at **7:02 PM IST** (`datathon_ended()`)

**Dataset Page** (`core/views.py` → `dataset_list`):
- Before 9 AM: Shows "Datasets release at 9:00 AM IST..."
- After 9 AM: Lists `train.csv` and `transactions_datathon_ready.csv`
- Download endpoint (`dataset_download`) serves files from `DATASET_DIR` (whitelisted filenames only)

**Files**:
- Stored in `dataset/` directory (not in git — too large)
- Served directly by Django (or Nginx in production)
- Participants download and upload to Colab/Jupyter

---

### 4. **Flag Submission & AI Scoring**

**Flag System** (`flags/` app):

**9 Flags** (defined in `flags/management/commands/create_datathon_flags.py`):
1. **Problem Statement** — LLM-scored (must reference actual dataset columns)
2. **Data Cleaning** — Schema validation (no missing values, numeric, min columns)
3. **Baseline Signal** — Metric above random baseline
4. **Transactional Gain** — Feature importance delta
5. **Behavioral Heterogeneity** — Variance/dispersion check
6. **Temporal Awareness** — Time-based metric comparison
7. **Segment Sensitivity** — Segment-wise performance gap
8. **Robustness** — Stability under perturbations
9. **Key Insight** — Capstone: description + statistic

**Submission Flow** (`flags/views.py` → `flag_submit`):

```
1. User submits JSON/text payload via POST /api/flags/<code>/submit/
2. Create FlagSubmission record (status=PENDING)
3. Acquire global lock (PostgreSQL advisory lock or threading.Lock)
   → Only ONE AI evaluation runs at a time (prevents Groq rate limits)
4. Call evaluate_flag() → AI scoring happens here
5. Release lock
6. Update submission with score/feedback
7. If score ≥ 7.5: Create FlagProgress (team unlocks flag)
8. If score > 8.5: Mark as PENDING (suspected, needs manual review)
9. Return result to user
```

**AI Scoring** (`flags/validators.py`):

**Dataset Context Loading** (`_get_dataset_context`):
- Reads `train.csv` and `transactions_datathon_ready.csv` with pandas
- Extracts: column names, dtypes, statistics, sample rows
- Cached for 5 minutes (in-memory) to avoid re-reading large CSVs
- Truncated to ~38K chars to fit Groq context limits

**Programmatic Check** (`_check_dataset_specificity`):
- Verifies submission mentions actual dataset column names
- If no columns referenced → fails immediately (score 0.0)
- Prevents generic/AI-generated answers from passing

**LLM Scoring** (`_score_with_groq_try_all`):
- Tries multiple Groq models in order (fallback chain)
- Models: `llama-3.3-70b-versatile` (primary), then `llama-3.1-70b`, `llama-3.1-8b`, etc.
- If Groq fails → tries Gemini API (if `GEMINI_API_KEY` is set)
- Prompt includes: flag rubric, dataset context, validation questions, submission text
- LLM returns: score (0–10) + feedback sentence
- **Pass threshold**: 7.5 (configurable per flag via `min_score`)

**Special Cases**:
- **Score > 8.5**: Marked as PENDING, sent for manual review (suspected high score)
- **Groq/Gemini fails**: Submission stays PENDING, message: "AI is still scoring; sent for manual review"
- **No API keys**: Returns error, submission stays PENDING

**Why Serialize AI Calls?**
- Groq free tier has rate limits (requests per minute)
- Multiple simultaneous requests → failures
- Lock ensures one submission is scored at a time
- Users see "Submitting… (please wait — only one submission is scored at a time)" until their turn

---

### 5. **Progress Tracking**

**Progress Page** (`core/views.py` → `progress_flags`):
- Shows: "X of 9 flags unlocked"
- Lists achieved flags (any team member passing unlocks it for the team)
- Uses `FlagProgress` model (one record per flag per participant)
- Team progress = union of all team members' `FlagProgress` records

**API** (`flags/views.py` → `progress_summary`):
- `GET /api/flags/progress/` returns `achieved_count`, `total_flags`, `achieved_flags`
- Frontend can refresh progress without page reload

**Flags Page** (`core/views.py` → `flags_page`):
- Shows all 9 flags with descriptions
- Each flag has a submission form (text/JSON)
- On load: fetches latest submission status per flag (`GET /api/flags/submissions/`)
- Shows "Unlocked" badge if team has `FlagProgress` for that flag

---

### 6. **Admin Features**

**Django Admin** (`/admin/`):
- **Flag Submissions**: View all submissions, approve/reject manually
- **Flag Progress**: See which teams unlocked which flags
- **Access Logs**: View all access attempts (`AccessLog`)
- **Session Logs**: Track user sessions (`SessionLog`)
- **Focus Events**: Monitor tab switches (`FocusEvent` — logged but no lockout)
- **Platform Settings**: Enable/disable platform, emergency unlock, IP allowlist

**Manual Approval** (`flags/admin.py`):
- Admins can approve PENDING submissions
- Creates `FlagProgress` record (unlocks flag for team)
- Useful for: high-score reviews (>8.5), Groq failures, edge cases

---

### 7. **Monitoring & Security**

**Access Logging** (`access_control/models.py` → `AccessLog`):
- Every authenticated request logs: user, IP, path, user agent, timestamp
- Throttled: max 1 log per (user, path) per 90 seconds (prevents DB bloat)
- Capped at 3000 entries in memory (cleared when exceeded)

**Session Tracking** (`monitoring/models.py` → `SessionLog`):
- Tracks user sessions: login IP, login time, session key
- Throttled: max 1 record per session per 5 minutes

**Focus/Tab Tracking** (`monitoring/models.py` → `FocusEvent`):
- JavaScript in `base.html` sends focus/blur events to `/api/monitoring/focus/`
- Records: page URL, page title, timestamp
- **No lockout**: Tab switching is logged but doesn't block access (Colab/Jupyter workflow allowed)

**IP Allowlist** (`access_control/models.py` → `IPRange`):
- Admins can define CIDR ranges (e.g., `192.168.1.0/24`)
- If `enforce_ip_allowlist` is enabled, only requests from allowed IPs are accepted
- Useful for on-campus-only access

---

### 8. **Performance Optimizations**

**Database** (`config/settings.py`):
- `CONN_MAX_AGE = 60`: Reuse PostgreSQL connections (reduces latency)
- `CONN_HEALTH_CHECKS = True`: Verify connections before use (prevents stale connection crashes)

**Middleware Caching** (`access_control/middleware.py`):
- Platform settings and active event cached for 30 seconds
- Reduces DB queries from 2–3 per request to ~0 (after first request)
- On DB error: returns last cached value (prevents crashes)

**Throttle Dicts**:
- `_ACCESS_LOG_LAST`: Capped at 3000 entries (prevents memory growth)
- `_SESSION_AUDIT_LAST`: Capped at 2000 entries
- Old entries cleared when limit exceeded

**Dataset Context Cache** (`flags/validators.py`):
- Dataset context cached for 5 minutes (in-memory)
- Key includes file mtimes (invalidates if files change)
- Avoids re-reading large CSVs on every flag submission

---

### 9. **7 PM IST Backup**

**Management Command** (`notebooks/management/commands/generate_7pm_zips.py`):
- Runs at 7:00 PM IST (via cron)
- For each team: creates ZIP with:
  - Both datasets (`train.csv`, `transactions_datathon_ready.csv`)
  - Team notebook (`team_{id}.ipynb`)
- Stores ZIP in `media/team_zips/`
- Participants download from `/code/` page after 7 PM

**Cron Setup**:
```bash
0 19 * * * TZ=Asia/Kolkata /srv/datathon/.venv/bin/python /srv/datathon/manage.py generate_7pm_zips
```

---

## 🚀 Deployment

### EC2 Deployment (Current Setup)

**Server**: Ubuntu 24.04 on EC2 (`ec2-54-167-121-94.compute-1.amazonaws.com`)

**Architecture**:
```
Nginx (port 80) → Gunicorn (127.0.0.1:8000) → Django → PostgreSQL
```

**Process**:
1. Code synced to `/home/ubuntu/datathon-app/` via SCP
2. Copied to `/srv/datathon/`
3. `collectstatic` runs
4. `systemctl restart datathon` (Gunicorn service)
5. Nginx reloads config

**Gunicorn Service** (`deploy/datathon.service`):
- Runs as `ubuntu` user
- 1–2 workers (depending on RAM)
- Timeout: 120 seconds (allows queued flag submissions)
- Auto-restarts on crash

**See**: `deploy/EC2_MAKE_LIVE.md` for full setup instructions.

---

## 📁 Project Structure

```
Datathon_website/
├── accounts/          # User signup, team creation
├── access_control/   # IP allowlist, event window middleware
├── core/             # Main views, templates, platform settings
├── datasets/         # Dataset models (not used much)
├── events/           # Event model, ensure_datathon_event command
├── flags/            # Flag system, AI scoring, validators
├── leaderboard/      # Leaderboard (if implemented)
├── monitoring/       # Session logs, focus events
├── notebooks/        # Team notebook generation, 7 PM ZIPs
├── submissions/      # Submission models (legacy?)
├── config/           # Django settings, URLs, WSGI
├── dataset/          # Actual CSV files (not in git)
├── deploy/           # Deployment configs (systemd, nginx)
└── media/            # Team notebooks, ZIPs (generated)
```

---

## 🔧 Key Configuration

**Environment Variables** (`.env`):
- `GROQ_API_KEY`: Required for AI flag scoring (free at https://console.groq.com)
- `GEMINI_API_KEY`: Optional fallback for LLM scoring
- `DATASET_DIR`: Path to dataset CSV files (default: `dataset/`)
- `DATASET_SCORING_SAMPLE_ROWS`: Max rows for LLM context (default: 800)
- `DB_ENGINE`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`: Database config
- `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`: Security settings

**Platform Settings** (Django Admin → Core → Platform Settings):
- `platform_enabled`: Master on/off switch
- `emergency_unlock`: Bypass 7:02 PM lock
- `enforce_ip_allowlist`: Enable IP filtering
- `max_tab_switches`: Not enforced (logged only)

---

## 🎓 How Participants Use It

1. **Sign up** → Create team, add members
2. **Download notebook** → `/code/` page, open in Colab/Jupyter
3. **Wait for 9 AM** → Datasets release
4. **Download datasets** → `/datasets/` page
5. **Work in notebook** → Code, analyze, model
6. **Submit flags** → `/flags/` page, paste JSON/text, get scored
7. **Check progress** → `/progress/` page, see unlocked flags
8. **At 7 PM** → Platform locks, download backup ZIP

---

## 🐛 Troubleshooting

**Flag scoring fails**:
- Check `GROQ_API_KEY` is set
- Check server logs: `sudo journalctl -u datathon -n 200`
- Check submission feedback in Django Admin (shows actual error)
- Verify dataset files exist in `DATASET_DIR`

**Website is slow**:
- Check Gunicorn workers: `sudo systemctl status datathon`
- Increase workers if RAM allows (edit `datathon.service`)
- Enable Nginx gzip (see `deploy/EC2_MAKE_LIVE.md`)
- Check DB connection health (`CONN_HEALTH_CHECKS = True`)

**Can't push to GitHub**:
- Large files (`*.csv`, `*.pdf`) are in `.gitignore` but may be in git history
- See `REMOVE_LARGE_FILES.md` for cleanup steps

---

## 📚 Additional Resources

- **Deployment**: `deploy/EC2_MAKE_LIVE.md`
- **Push to EC2**: `deploy/PUSH_TO_EC2.md`
- **Flag Details**: `flags/management/commands/create_datathon_flags.py`
- **AI Scoring**: `flags/validators.py`

---

## 📝 License & Credits

Built for **IIFT Kolkata Momentum 2026**. Platform code is proprietary.

**Technologies Used**:
- Django 6.0
- PostgreSQL
- Groq API (LLM scoring)
- Google Colab / Jupyter (external execution)
- Nginx + Gunicorn (production server)

---

For setup instructions, see the original README sections above or `deploy/EC2_MAKE_LIVE.md`.
