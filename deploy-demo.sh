#!/usr/bin/env bash
# Deploy the Pharos chat demo to the EC2 as https://demo.oggagan.co.in
# Run from this machine:  bash pharmacy-copilot/app/deploy-demo.sh
# (uses ../oggagan.co.in.pem + direct SSH; demo.oggagan.co.in resolves via the Route53 wildcard)
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
PEM="$HERE/../../oggagan.co.in.pem"
HOST=ubuntu@13.206.163.16
SSHO=(-i "$PEM" -o StrictHostKeyChecking=accept-new -o ConnectTimeout=20)
DOMAIN=demo.pharos.oggagan.co.in
EMAIL=admin@strategicventures.co.in
PORT=8031

command -v rsync >/dev/null || { echo "rsync required"; exit 1; }

echo "==> 1/4 upload app"
rsync -az --delete --exclude '.venv' --exclude '__pycache__' --exclude '*.pyc' \
  --exclude '.pytest_cache' --exclude 'docs' --exclude '*.db' --exclude 'evals/baseline.json' \
  -e "ssh ${SSHO[*]}" "$HERE/" "$HOST:~/pharos-app-src/"

echo "==> 2/4 install venv + systemd service"
ssh "${SSHO[@]}" "$HOST" "PORT=$PORT bash -s" <<'REMOTE'
set -euo pipefail
sudo mkdir -p /opt/pharos-app
# preserve the live conversation store (data/, *.db) across deploys
sudo rsync -a --delete --exclude '.venv' --exclude 'data' --exclude '*.db' "$HOME/pharos-app-src/" /opt/pharos-app/
[ -x /opt/pharos-app/backend/.venv/bin/python ] || sudo python3 -m venv /opt/pharos-app/backend/.venv
sudo /opt/pharos-app/backend/.venv/bin/pip install -q --upgrade pip
sudo /opt/pharos-app/backend/.venv/bin/pip install -q -r /opt/pharos-app/backend/requirements.txt
sudo chown -R pharos:pharos /opt/pharos-app
sudo tee /etc/systemd/system/pharos-app.service >/dev/null <<UNIT
[Unit]
Description=Pharos chat demo (FastAPI + LangGraph)
After=network.target
[Service]
Type=simple
User=pharos
Group=pharos
WorkingDirectory=/opt/pharos-app/backend
Environment=PYTHONPATH=/opt/pharos-app/backend
ExecStart=/opt/pharos-app/backend/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port ${PORT}
Restart=always
RestartSec=3
NoNewPrivileges=true
PrivateTmp=true
[Install]
WantedBy=multi-user.target
UNIT
sudo systemctl daemon-reload
sudo systemctl enable pharos-app >/dev/null 2>&1 || true
sudo systemctl restart pharos-app   # always restart so new code loads
sleep 2
echo "  service: $(sudo systemctl is-active pharos-app)  health: $(curl -s http://127.0.0.1:${PORT}/health)"
REMOTE

echo "==> 3/4 nginx vhost (SSE-friendly)"
ssh "${SSHO[@]}" "$HOST" "DOMAIN=$DOMAIN PORT=$PORT bash -s" <<'REMOTE'
set -euo pipefail
# edge rate-limit zones (http context, via conf.d)
sudo tee /etc/nginx/conf.d/pharos-demo-ratelimit.conf >/dev/null <<'ZONE'
limit_req_zone $binary_remote_addr zone=pharosdemo_req:10m rate=2r/s;
limit_conn_zone $binary_remote_addr zone=pharosdemo_conn:10m;
ZONE
sudo tee /etc/nginx/sites-available/pharos-demo >/dev/null <<NGINX
server {
    listen 80;
    server_name ${DOMAIN};
    location / {
        limit_req zone=pharosdemo_req burst=10 nodelay;
        limit_conn pharosdemo_conn 10;
        limit_req_status 429;
        limit_conn_status 429;
        proxy_pass http://127.0.0.1:${PORT};
        proxy_http_version 1.1;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
        proxy_set_header Connection "";
        proxy_buffering off;
        proxy_read_timeout 300s;
        client_max_body_size 1m;
    }
}
NGINX
sudo ln -sf /etc/nginx/sites-available/pharos-demo /etc/nginx/sites-enabled/pharos-demo
sudo nginx -t && sudo systemctl reload nginx
REMOTE

echo "==> 4/4 TLS via certbot"
ssh "${SSHO[@]}" "$HOST" "sudo certbot --nginx -d $DOMAIN --non-interactive --agree-tos -m $EMAIL --redirect"
echo "==> LIVE: https://$DOMAIN"
