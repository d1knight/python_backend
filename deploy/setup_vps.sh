#!/usr/bin/env bash
set -euo pipefail

if [[ $EUID -ne 0 ]]; then
  echo "Запустите скрипт с sudo: sudo bash $0 <DOMAIN> [EMAIL_FOR_CERTBOT]" >&2
  exit 1
fi

if [[ $# -lt 1 ]]; then
  echo "Использование: sudo bash $0 <DOMAIN> [EMAIL_FOR_CERTBOT]" >&2
  exit 1
fi

DOMAIN="$1"
EMAIL="${2:-}"
APP_DIR="/opt/edtech"
ENV_FILE="/etc/edtech/edtech.env"

echo "==> Установка системных пакетов..."
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y \
  python3 python3-venv python3-pip \
  postgresql postgresql-contrib redis-server \
  nginx certbot python3-certbot-nginx ufw curl git

echo "==> Создание пользователя edtech и каталогов..."
if ! id -u edtech >/dev/null 2>&1; then
  useradd --system --gid www-data --home "$APP_DIR" --shell /usr/sbin/nologin edtech
fi
mkdir -p /var/lib/edtech/media /etc/edtech
chown -R edtech:www-data /var/lib/edtech
chmod 750 /var/lib/edtech/media
chmod 700 /etc/edtech

systemctl enable --now postgresql redis-server

if [[ ! -f "$ENV_FILE" ]]; then
  echo "==> Генерация /etc/edtech/edtech.env и настройка PostgreSQL..."
  DB_PASS="$(python3 -c 'import secrets; print(secrets.token_hex(16))')"
  DJANGO_SECRET="$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')"

  su - postgres -c "psql -v ON_ERROR_STOP=1" <<SQL
DO \$\$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'edtech_db') THEN
    CREATE ROLE edtech_db WITH LOGIN PASSWORD '$DB_PASS';
  ELSE
    ALTER ROLE edtech_db WITH PASSWORD '$DB_PASS';
  END IF;
END
\$\$;
SQL

  if ! su - postgres -c "psql -tAc \"SELECT 1 FROM pg_database WHERE datname='edtech'\"" | grep -q 1; then
    su - postgres -c "createdb -O edtech_db edtech"
  fi

  cat >"$ENV_FILE" <<ENV
DEBUG=False
SECRET_KEY=$DJANGO_SECRET
ALLOWED_HOSTS=$DOMAIN
CSRF_TRUSTED_ORIGINS=https://$DOMAIN,http://$DOMAIN
DATABASE_URL=postgres://edtech_db:$DB_PASS@127.0.0.1:5432/edtech
REDIS_URL=redis://127.0.0.1:6379/1
STATIC_ROOT=$APP_DIR/staticfiles
MEDIA_ROOT=/var/lib/edtech/media
SECURE_SSL_REDIRECT=False
SESSION_COOKIE_SECURE=True
CSRF_COOKIE_SECURE=True
SECURE_HSTS_SECONDS=31536000
CODE_EXEC_ENABLED=True
CODE_EXEC_MEM_MB=512
ENV
  chown root:root "$ENV_FILE"
  chmod 600 "$ENV_FILE"
else
  echo "==> Используется существующий $ENV_FILE"
fi

echo "==> Настройка Python venv и зависимостей..."
if [[ ! -d "$APP_DIR/.venv" ]]; then
  python3 -m venv "$APP_DIR/.venv"
fi
"$APP_DIR/.venv/bin/pip" install --upgrade pip
"$APP_DIR/.venv/bin/pip" install -r "$APP_DIR/requirements/base.txt"

echo "==> Миграции, статика и загрузка уроков..."
set -a
source "$ENV_FILE"
set +a
export DJANGO_SETTINGS_MODULE=config.settings.prod

cd "$APP_DIR"
"$APP_DIR/.venv/bin/python" manage.py migrate --noinput
"$APP_DIR/.venv/bin/python" manage.py collectstatic --noinput
"$APP_DIR/.venv/bin/python" manage.py load_all_lessons --publish
chown -R edtech:www-data "$APP_DIR/staticfiles" /var/lib/edtech/media

echo "==> Установка systemd-сервиса edtech..."
cp "$APP_DIR/deploy/systemd/edtech.service" /etc/systemd/system/edtech.service
systemctl daemon-reload
systemctl enable --now edtech

echo "==> Настройка Nginx..."
sed "s/__DOMAIN__/$DOMAIN/g" "$APP_DIR/deploy/nginx/edtech.conf" >/etc/nginx/sites-available/edtech
ln -sf /etc/nginx/sites-available/edtech /etc/nginx/sites-enabled/edtech
rm -f /etc/nginx/sites-enabled/default
nginx -t
systemctl reload nginx

echo "==> Настройка UFW..."
ufw allow OpenSSH
ufw allow 'Nginx Full'
ufw --force enable

echo "==> Проверка /healthz/ по HTTP..."
sleep 2
curl -fsS -H "Host: $DOMAIN" http://127.0.0.1/healthz/
echo

if [[ -n "$EMAIL" ]]; then
  echo "==> Выпуск SSL-сертификата Let's Encrypt..."
  certbot --nginx --non-interactive --agree-tos -m "$EMAIL" -d "$DOMAIN" --redirect
  sed -i 's/^SECURE_SSL_REDIRECT=.*/SECURE_SSL_REDIRECT=True/' "$ENV_FILE"
  sed -i "s|^CSRF_TRUSTED_ORIGINS=.*|CSRF_TRUSTED_ORIGINS=https://$DOMAIN|" "$ENV_FILE"
  systemctl restart edtech
  echo "Готово! Сайт доступен по https://$DOMAIN"
else
  echo "Готово по HTTP! После привязки DNS выполните для HTTPS:"
  echo "  sudo certbot --nginx -d $DOMAIN --redirect"
  echo "  sudo sed -i 's/^SECURE_SSL_REDIRECT=.*/SECURE_SSL_REDIRECT=True/' $ENV_FILE && sudo systemctl restart edtech"
fi
