# Push code updates to EC2

Run these from **Windows** (PowerShell or Command Prompt), then on **EC2**.

---

## 1. On Windows – sync and upload

```powershell
cd D:\Datathon_website

# Copy project to deploy-bundle (exclude .env, .git, cache)
robocopy D:\Datathon_website D:\Datathon_website\deploy-bundle /E /XD .git __pycache__ .venv upload_staging deploy-bundle /XF .env

# Upload to EC2
scp -i "D:\Datathon_website\datathon.pem" -r D:\Datathon_website\deploy-bundle\* ubuntu@ec2-54-167-121-94.compute-1.amazonaws.com:/home/ubuntu/datathon-app/
```

Or run the script:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File D:\Datathon_website\deploy\upload-to-ec2.ps1
```

---

## 2. On EC2 – deploy and restart

SSH in, then run:

```bash
cp -r /home/ubuntu/datathon-app/* /srv/datathon/
cd /srv/datathon
source .venv/bin/activate
python manage.py collectstatic --noinput
sudo systemctl restart datathon
```

Or in one line from Windows (after upload):

```powershell
ssh -i "D:\Datathon_website\datathon.pem" ubuntu@ec2-54-167-121-94.compute-1.amazonaws.com "cp -r /home/ubuntu/datathon-app/* /srv/datathon/ && cd /srv/datathon && source .venv/bin/activate && python manage.py collectstatic --noinput && sudo systemctl restart datathon"
```

---

## If the app keeps crashing or is unstable

1. **Check logs on EC2:**  
   `sudo journalctl -u datathon -n 200 --no-pager`  
   Look for Python tracebacks or "connection already closed".

2. **Service user:** In `/etc/systemd/system/datathon.service`, `User=` must be the user that owns `/srv/datathon` (e.g. `ubuntu` on EC2). If it says `www-data`, change to `ubuntu` and run `sudo systemctl daemon-reload && sudo systemctl restart datathon`.

3. **Latest code** includes: DB connection health checks (avoids stale-connection crashes), middleware cache fallback on DB errors, and caps on in-memory throttle dicts (avoids memory growth). Deploy and restart so these are active.

---

## What this deploys

- **Flags:** Score > 8.5 → PENDING + "Suspected — sent for manual review"; Groq failure → "AI is still scoring" message.
- **Progress page:** No cache, dynamic total flags, Refresh button + `/api/flags/progress/` so the page updates.
- **Stability:** CONN_HEALTH_CHECKS, safe middleware cache on DB errors, bounded throttle dicts.
