#!/bin/bash
# Example: installing the bot on a Linux server (systemd).
# Usage:  DEPLOY_HOST=root@your-server bash deploy/deploy.example.sh
# On the server: /srv/sanoqchi/{app,venv,data,backups,.env}, run by a dedicated "sanoqchi" user.
set -euo pipefail
: "${DEPLOY_HOST:?set DEPLOY_HOST=user@server}"
cd "$(dirname "$0")/.."
PY=$(command -v python3 || command -v python)
"$PY" -m unittest -q test_bot
tar czf /tmp/sanoqchi.tgz bot.py db.py ads.py rules.py texts.py requirements.txt deploy
scp /tmp/sanoqchi.tgz "$DEPLOY_HOST":/tmp/sanoqchi.tgz
ssh "$DEPLOY_HOST" 'set -e
id sanoqchi >/dev/null 2>&1 || useradd --system --home /srv/sanoqchi --shell /usr/sbin/nologin sanoqchi
mkdir -p /srv/sanoqchi/app /srv/sanoqchi/data /srv/sanoqchi/backups
tar xzf /tmp/sanoqchi.tgz -C /srv/sanoqchi/app && rm /tmp/sanoqchi.tgz
[ -f /srv/sanoqchi/.env ] || { echo "BOT_TOKEN=" > /srv/sanoqchi/.env; }
chown root:sanoqchi /srv/sanoqchi/.env; chmod 640 /srv/sanoqchi/.env
[ -x /srv/sanoqchi/venv/bin/python ] || python3 -m venv /srv/sanoqchi/venv
/srv/sanoqchi/venv/bin/pip install -q -r /srv/sanoqchi/app/requirements.txt
chown -R root:root /srv/sanoqchi/app /srv/sanoqchi/venv
chown -R sanoqchi:sanoqchi /srv/sanoqchi/data /srv/sanoqchi/backups
chmod 750 /srv/sanoqchi/data /srv/sanoqchi/backups
cp /srv/sanoqchi/app/deploy/sanoqchi.service /srv/sanoqchi/app/deploy/sanoqchi-backup.service /srv/sanoqchi/app/deploy/sanoqchi-backup.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now sanoqchi-backup.timer >/dev/null
if grep -q "^BOT_TOKEN=." /srv/sanoqchi/.env; then
  systemctl enable sanoqchi >/dev/null; systemctl restart sanoqchi; sleep 4
  systemctl is-active sanoqchi; journalctl -u sanoqchi -n 5 --no-pager -o cat
else
  echo "NO TOKEN: write BOT_TOKEN=... (and GROUP_ID=...) into /srv/sanoqchi/.env on the server, then run: systemctl enable --now sanoqchi"
fi'
