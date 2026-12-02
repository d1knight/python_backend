#!/usr/bin/env bash
set -euo pipefail

if [[ $EUID -ne 0 ]]; then
  echo "Запустите скрипт с sudo: sudo bash $0" >&2
  exit 1
fi

APP_DIR="/opt/edtech"
ENV_FILE="/etc/edtech/edtech.env"

cd "$APP_DIR"
git pull --ff-only
"$APP_DIR/.venv/bin/pip" install -r "$APP_DIR/requirements/base.txt"

set -a
source "$ENV_FILE"
set +a
export DJANGO_SETTINGS_MODULE=config.settings.prod

"$APP_DIR/.venv/bin/python" manage.py migrate --noinput
"$APP_DIR/.venv/bin/python" manage.py collectstatic --noinput
"$APP_DIR/.venv/bin/python" manage.py load_all_lessons --publish
chown -R edtech:www-data "$APP_DIR/staticfiles" /var/lib/edtech/media

systemctl restart edtech
sleep 2
DOMAIN="$(echo "$ALLOWED_HOSTS" | cut -d',' -f1)"
curl -fsSk -H "Host: $DOMAIN" http://127.0.0.1/healthz/ || curl -fsSk "https://$DOMAIN/healthz/"
echo "Обновление завершено успешно."
