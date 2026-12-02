#!/usr/bin/env bash
set -euo pipefail

if [[ $EUID -ne 0 ]]; then
  echo "Запустите от root (или через sudo): deploy-python" >&2
  exit 1
fi

APP_DIR="${APP_DIR:-/var/www/python_backend}"
ENV_FILE="${ENV_FILE:-/etc/edtech/edtech.env}"
DATA_DIR="${DATA_DIR:-/var/lib/edtech}"
SERVICE_NAME="${SERVICE_NAME:-edtech}"
SOCK_PATH="${SOCK_PATH:-/run/edtech/gunicorn.sock}"

FORCE_FULL=0
if [[ "${1:-}" == "--full" ]]; then
  FORCE_FULL=1
fi

cd "$APP_DIR"
OLD_HEAD="$(git rev-parse HEAD)"

echo "==> [1/6] Получение изменений из Git (main)..."
git fetch origin main
git pull --ff-only origin main
NEW_HEAD="$(git rev-parse HEAD)"

chmod -R a+rX "$APP_DIR"
chmod +x "$APP_DIR/deploy/update.sh"

CHANGED_FILES=""
if [[ "$OLD_HEAD" != "$NEW_HEAD" ]]; then
  CHANGED_FILES="$(git diff --name-only "$OLD_HEAD" "$NEW_HEAD")"
fi

if [[ "$FORCE_FULL" == "1" ]] || grep -q '^requirements/' <<<"$CHANGED_FILES"; then
  echo "==> [2/6] Обновление Python-зависимостей (--no-cache-dir)..."
  "$APP_DIR/.venv/bin/pip" install --no-cache-dir -r "$APP_DIR/requirements/base.txt"
  chmod -R a+rX "$APP_DIR/.venv"
else
  echo "==> [2/6] Зависимости не менялись — пропускаем pip install."
fi

set -a
source "$ENV_FILE"
set +a
export DJANGO_SETTINGS_MODULE=config.settings.prod

echo "==> [3/6] Применение миграций и сбор статики..."
"$APP_DIR/.venv/bin/python" manage.py migrate --noinput
"$APP_DIR/.venv/bin/python" manage.py collectstatic --noinput

if [[ "$FORCE_FULL" == "1" || "$OLD_HEAD" == "$NEW_HEAD" ]] || grep -q '^content/fixtures/' <<<"$CHANGED_FILES"; then
  echo "==> [4/6] Загрузка и публикация уроков..."
  "$APP_DIR/.venv/bin/python" manage.py load_all_lessons --publish
else
  echo "==> [4/6] Фикстуры уроков не менялись — пропускаем загрузку."
fi

echo "==> [5/6] Обновление прав и перезапуск только сервиса $SERVICE_NAME..."
chown -R edtech:www-data "$DATA_DIR" "$APP_DIR/staticfiles"
chmod 750 "$DATA_DIR" "$DATA_DIR/media"
chmod -R a+rX "$APP_DIR/staticfiles"

systemctl restart "$SERVICE_NAME"

echo "==> [6/6] Проверка /healthz/ через Unix-сокет Gunicorn..."
DOMAIN="$(echo "${ALLOWED_HOSTS:-localhost}" | cut -d',' -f1 | xargs)"
OK=0
for _ in 1 2 3 4 5; do
  if curl --unix-socket "$SOCK_PATH" -fsS -H "Host: ${DOMAIN:-localhost}" "http://127.0.0.1/healthz/" >/dev/null; then
    OK=1
    break
  fi
  sleep 1
done

if [[ "$OK" != "1" ]]; then
  echo "ОШИБКА: сервис $SERVICE_NAME не ответил на /healthz/!" >&2
  systemctl status "$SERVICE_NAME" --no-pager || true
  exit 1
fi

SHORT_SHA="$(git rev-parse --short HEAD)"
echo "OK: ${DOMAIN:-python.mdauletov.uz} обновлён ($SHORT_SHA)"
