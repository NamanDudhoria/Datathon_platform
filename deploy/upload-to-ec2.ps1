# Upload code to EC2 (excludes .env). Run from project root or deploy folder.
# EC2 host from EC2_MAKE_LIVE.md
$EC2_HOST = "ec2-54-167-121-94.compute-1.amazonaws.com"
$PEM = "D:\Datathon_website\datathon.pem"
$PROJECT = "D:\Datathon_website"
$BUNDLE = "$PROJECT\deploy-bundle"

Write-Host "1. Refreshing deploy-bundle (excluding .env, .git, cache)..." -ForegroundColor Cyan
robocopy $PROJECT $BUNDLE /E /XD .git __pycache__ .venv upload_staging deploy-bundle /XF .env | Out-Null
if ($LASTEXITCODE -ge 8) { Write-Host "Robocopy had errors (exit $LASTEXITCODE)" -ForegroundColor Yellow }

Write-Host "2. Uploading to ubuntu@${EC2_HOST}:/home/ubuntu/datathon-app/ ..." -ForegroundColor Cyan
scp -i $PEM -r "$BUNDLE\*" "ubuntu@${EC2_HOST}:/home/ubuntu/datathon-app/"

Write-Host "3. On EC2 run:" -ForegroundColor Green
Write-Host "   cp -r /home/ubuntu/datathon-app/* /srv/datathon/"
Write-Host "   cd /srv/datathon && source .venv/bin/activate && python manage.py collectstatic --noinput && sudo systemctl restart datathon"
