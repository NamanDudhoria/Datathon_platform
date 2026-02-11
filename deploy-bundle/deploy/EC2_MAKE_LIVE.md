# Make Datathon EC2 Live (no Docker)

Follow these steps to run the Datathon app on your **EC2** instance using **Python, PostgreSQL, Gunicorn, and Nginx** (no Docker).

---

## 1. AWS Console

### 1.1 Start the instance (if stopped)
- EC2 → **Instances** → select **Datathon** (`i-074cb4cec92318b54`)
- **Instance state** → **Start instance** (if it says Stopped)

### 1.2 Security group – allow HTTP/HTTPS and SSH
- Select the instance → **Security** tab → click the **Security group** link
- **Edit inbound rules** → **Add rule**:
  - **SSH** (22) – Source: Your IP (or `0.0.0.0/0` if you need access from anywhere)
  - **HTTP** (80) – Source: `0.0.0.0/0`
  - **HTTPS** (443) – Source: `0.0.0.0/0`
- **Save rules**

### 1.3 Get Public IP
- Back to **Instances** → note **Public IPv4 address** (e.g. `54.167.121.94`). You'll use this as `<EC2_PUBLIC_IP>` below.

---

## 2. SSH into EC2

From your Windows machine (with fixed `.pem` permissions):

```powershell
ssh -i "D:\Datathon_website\datathon.pem" ubuntu@<EC2_PUBLIC_IP>
```

---

## 3. On EC2 – Install PostgreSQL, Python, Nginx

Run these on the **EC2 instance** (Ubuntu 24.04).

### 3.1 System packages

```bash
sudo apt-get update
sudo apt-get install -y python3.12 python3.12-venv python3-pip build-essential \
  libpq-dev postgresql postgresql-contrib nginx
```

### 3.2 Create PostgreSQL database and user

```bash
sudo -u postgres psql
```

In the `psql` prompt:

```sql
CREATE DATABASE datathon;
CREATE USER datathon WITH PASSWORD 'your-secure-password';
ALTER ROLE datathon SET client_encoding TO 'utf8';
GRANT ALL PRIVILEGES ON DATABASE datathon TO datathon;
GRANT ALL ON SCHEMA public TO datathon;
\q
```

Use the same password in `.env` as `DB_PASSWORD` in the next step.

---

## 4. App directory and code

### 4.1 Create app directory

```bash
sudo mkdir -p /srv/datathon
sudo chown ubuntu:ubuntu /srv/datathon
cd /srv/datathon
```

### 4.2 Get your code onto the server

**Option A – Git**
```bash
git clone <YOUR_REPO_URL> .
```

**Option B – Upload from Windows (PowerShell)**

*Exclude `.env` so the server’s existing `.env` is not overwritten.*

**B1 – Upload excluding .env (recommended)**  
Copy project to a folder without `.env`, then SCP that folder:

```powershell
# Exclude .env, .git, __pycache__, .venv, upload_staging
robocopy D:\Datathon_website D:\Datathon_website\deploy-bundle /E /XD .git __pycache__ .venv upload_staging deploy-bundle /XF .env

scp -i "D:\Datathon_website\datathon.pem" -r D:\Datathon_website\deploy-bundle\* ubuntu@<EC2_PUBLIC_IP>:/home/ubuntu/datathon-app/
```

**B2 – Upload everything, then on EC2 keep existing .env**  
If you upload without using B1 (so `.env` is in the bundle), on EC2 backup the server’s `.env` before copying, then restore it:

```bash
cp /srv/datathon/.env /srv/datathon/.env.bak
cp -r /home/ubuntu/datathon-app/* /srv/datathon/
mv /srv/datathon/.env.bak /srv/datathon/.env
```

**Then on EC2** (after upload):
```bash
# If you did not exclude .env (B1): keep server .env by running these first:
#   cp /srv/datathon/.env /srv/datathon/.env.bak
#   cp -r /home/ubuntu/datathon-app/* /srv/datathon/
#   mv /srv/datathon/.env.bak /srv/datathon/.env
# If you excluded .env (B1): just copy:
cp -r /home/ubuntu/datathon-app/* /srv/datathon/
cd /srv/datathon
source .venv/bin/activate
python manage.py collectstatic --noinput
sudo systemctl restart datathon
```

### 4.3 Python venv and dependencies

```bash
cd /srv/datathon
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

---

## 5. Environment and Django setup

### 5.1 Create `.env`

```bash
cd /srv/datathon
cp .env.production.example .env
nano .env
```

Set (replace with your **EC2 public IP** and the **DB password** you chose):

```env
DJANGO_SECRET_KEY=<generate-a-long-random-string>
DEBUG=False
ALLOWED_HOSTS=<EC2_PUBLIC_IP>
CSRF_TRUSTED_ORIGINS=http://<EC2_PUBLIC_IP>,https://<EC2_PUBLIC_IP>
DB_ENGINE=django.db.backends.postgresql
DB_NAME=datathon
DB_USER=datathon
DB_PASSWORD=your-secure-password
DB_HOST=localhost
DB_PORT=5432
SECURE_SSL_REDIRECT=False
USE_X_FORWARDED_HOST=True
DATASET_DIR=/srv/datathon/dataset
```

- Use your EC2 **Public IP** in `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` if you don’t have a domain yet.
- **Free-tier (t2.micro / t3.micro):** use 1–2 Gunicorn workers (set in systemd step below).
- Set `SECURE_SSL_REDIRECT=True` only after you have HTTPS (e.g. Nginx + certbot).

Save and exit (Ctrl+O, Enter, Ctrl+X).

### 5.2 Migrate, static, media, admin

```bash
cd /srv/datathon
source .venv/bin/activate
python manage.py migrate --noinput
python manage.py collectstatic --noinput
mkdir -p media/team_notebooks media/team_zips
python manage.py createsuperuser
python manage.py ensure_datathon_event
python manage.py create_datathon_flags
```

---

## 6. Gunicorn with systemd

### 6.1 Install the service file

```bash
sudo cp /srv/datathon/deploy/datathon.service /etc/systemd/system/
```

### 6.2 Edit for your setup (optional)

For **free-tier** (1 GB RAM), use 1 worker:

```bash
sudo nano /etc/systemd/system/datathon.service
```

Set `User=ubuntu` and `Group=ubuntu` (so it runs as your user), and in the `ExecStart` line use `--workers 1`:

```ini
[Unit]
Description=Datathon Platform (Gunicorn)
After=network.target postgresql.service

[Service]
User=ubuntu
Group=ubuntu
WorkingDirectory=/srv/datathon
EnvironmentFile=/srv/datathon/.env
ExecStart=/srv/datathon/.venv/bin/gunicorn config.wsgi:application \
    --bind 127.0.0.1:8000 \
    --workers 1 \
    --timeout 120 \
    --access-logfile - \
    --error-logfile -
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

Save and exit.

### 6.3 Enable and start Gunicorn

```bash
sudo systemctl daemon-reload
sudo systemctl enable datathon
sudo systemctl start datathon
sudo systemctl status datathon
```

---

## 7. Nginx (port 80 → Gunicorn 8000)

### 7.1 Copy and edit Nginx config

```bash
sudo cp /srv/datathon/deploy/nginx-datathon.conf /etc/nginx/sites-available/datathon
sudo nano /etc/nginx/sites-available/datathon
```

For **HTTP only** (no domain, no SSL yet), use this simplified config:

```nginx
upstream datathon_gunicorn {
    server 127.0.0.1:8000 fail_timeout=0;
}

server {
    listen 80;
    server_name _;

    client_max_body_size 20M;

    location / {
        proxy_redirect off;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_connect_timeout 120;
        proxy_read_timeout 120;
        proxy_send_timeout 120;
        proxy_pass http://datathon_gunicorn;
    }

    location /static/ {
        alias /srv/datathon/staticfiles/;
    }

    location /media/ {
        alias /srv/datathon/media/;
    }
}
```

Save and exit.

### 7.2 Enable site and reload Nginx

```bash
sudo ln -s /etc/nginx/sites-available/datathon /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl reload nginx
```

### 7.3 If the site is slow (free-tier / small instance)

- **Gunicorn:** Use **1 worker** on 1 GB RAM. If you have **2 GB RAM**, use `--workers 2` in `datathon.service` so two requests run in parallel.
- **Dataset context:** Flag scoring caches the dataset context for 5 minutes, so repeated submissions don’t re-read the large CSVs every time.
- **Nginx:** Add at the top of the `server { }` block: `gzip on;` and `gzip_types text/plain text/css application/json application/javascript;`. In the existing `location /static/` block add: `expires 1d;` and `add_header Cache-Control "public, immutable";`. Then `sudo nginx -t && sudo systemctl reload nginx`.

---

## 8. Open in browser

- **http://&lt;EC2_PUBLIC_IP&gt;**

You should see the Datathon home. Sign up a team and use the site.

---

## 9. (Optional) HTTPS with a domain

When you have a **domain** pointing to this EC2 IP:

1. In Nginx config, set `server_name your-domain.com` and add the SSL block from `deploy/nginx-datathon.conf` (listen 443, ssl_certificate, etc.).
2. Install certbot: `sudo apt install certbot python3-certbot-nginx` then `sudo certbot --nginx -d your-domain.com`.
3. In `.env`: set `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` to your domain, and `SECURE_SSL_REDIRECT=True`.
4. Restart: `sudo systemctl restart datathon` and `sudo systemctl reload nginx`.

---

## 10. (Optional) 7 PM IST backup cron

As the user that runs the app (e.g. `ubuntu`):

```bash
crontab -e
```

Add:

```
0 19 * * * TZ=Asia/Kolkata /srv/datathon/.venv/bin/python /srv/datathon/manage.py generate_7pm_zips
```

---

## Quick checklist

- [ ] Instance state = **Running**
- [ ] Security group: 22 (SSH), 80 (HTTP), 443 (HTTPS)
- [ ] SSH works with `datathon.pem`
- [ ] PostgreSQL installed; DB `datathon` and user `datathon` created
- [ ] Code at `/srv/datathon`, venv created, `pip install -r requirements.txt`
- [ ] `.env` with correct `ALLOWED_HOSTS`, `DB_HOST=localhost`, `DB_PASSWORD`
- [ ] `migrate`, `collectstatic`, `createsuperuser`, `ensure_datathon_event`, `create_datathon_flags` done
- [ ] `datathon.service` installed and running (`--workers 1` on free-tier)
- [ ] Nginx config in place and reloaded
- [ ] **http://&lt;your-ec2-ip&gt;** loads the site
