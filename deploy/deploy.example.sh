#!/bin/bash
# Botni Linux serverga (systemd) joylash namunasi.
# Ishlatish:  DEPLOY_HOST=root@sizning-server bash deploy/deploy.example.sh
# Server tomonda: /srv/sanoqchi/{app,venv,data,zaxira,.env}, alohida "sanoqchi" foydalanuvchisi.
set -euo pipefail
: "${DEPLOY_HOST:?DEPLOY_HOST=foydalanuvchi@server ko'rsating}"
cd "$(dirname "$0")/.."
PY=$(command -v python3 || command -v python)
"$PY" -m unittest -q test_sanoqchi
tar czf /tmp/sanoqchi.tgz bot.py db.py reklama.py qoidalar.py requirements.txt deploy
scp /tmp/sanoqchi.tgz "$DEPLOY_HOST":/tmp/sanoqchi.tgz
ssh "$DEPLOY_HOST" 'set -e
id sanoqchi >/dev/null 2>&1 || useradd --system --home /srv/sanoqchi --shell /usr/sbin/nologin sanoqchi
mkdir -p /srv/sanoqchi/app /srv/sanoqchi/data /srv/sanoqchi/zaxira
tar xzf /tmp/sanoqchi.tgz -C /srv/sanoqchi/app && rm /tmp/sanoqchi.tgz
[ -f /srv/sanoqchi/.env ] || { echo "BOT_TOKEN=" > /srv/sanoqchi/.env; }
chown root:sanoqchi /srv/sanoqchi/.env; chmod 640 /srv/sanoqchi/.env
[ -x /srv/sanoqchi/venv/bin/python ] || python3 -m venv /srv/sanoqchi/venv
/srv/sanoqchi/venv/bin/pip install -q -r /srv/sanoqchi/app/requirements.txt
chown -R root:root /srv/sanoqchi/app /srv/sanoqchi/venv
chown -R sanoqchi:sanoqchi /srv/sanoqchi/data /srv/sanoqchi/zaxira
chmod 750 /srv/sanoqchi/data /srv/sanoqchi/zaxira
cp /srv/sanoqchi/app/deploy/sanoqchi.service /srv/sanoqchi/app/deploy/sanoqchi-zaxira.service /srv/sanoqchi/app/deploy/sanoqchi-zaxira.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now sanoqchi-zaxira.timer >/dev/null
if grep -q "^BOT_TOKEN=." /srv/sanoqchi/.env; then
  systemctl enable sanoqchi >/dev/null; systemctl restart sanoqchi; sleep 4
  systemctl is-active sanoqchi; journalctl -u sanoqchi -n 5 --no-pager -o cat
else
  echo "TOKEN YOQ: serverda /srv/sanoqchi/.env fayliga BOT_TOKEN=... (va GROUP_ID=...) yozing, keyin: systemctl enable --now sanoqchi"
fi'
