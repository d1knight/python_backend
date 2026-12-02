# Деплой платформы на Linux VPS (без Docker)

Стек: **Ubuntu 22.04 / 24.04 (или Debian 12) + PostgreSQL + Redis + Python `.venv` + Gunicorn + systemd + Nginx + Certbot (HTTPS)**.

## 1. Архитектура и безопасность
- Веб-приложение работает под системным пользователем `edtech` (группа `www-data`), без прав `root`.
- Секреты хранятся только в `/etc/edtech/edtech.env` (`chmod 600 root:root`), systemd передаёт их процессу через `EnvironmentFile`.
- `systemd` запускает Gunicorn в изолированном окружении (`ProtectSystem=strict`, `PrivateTmp=true`, `ProtectHome=true`, `NoNewPrivileges=true`, `MemoryMax=1536M`, `TasksMax=128`), а для дочерних процессов `run_exercise` (`CODE_EXEC_ENABLED=True`) дополнительно включаются POSIX `rlimit` (CPU 10s, RAM 512 MB, файлы 10 MB, 64 дескриптора) и убийство всей группы процессов по таймауту.
- Подключение к PostgreSQL идёт по TCP `127.0.0.1` под отдельной ролью `edtech_db` (не `edtech`), чтобы локальный раннер не мог подключиться к БД через `peer`-авторизацию Unix-сокета.
- Nginx отдаёт `/static/` и `/media/` напрямую и проксирует остальные запросы через Unix-сокет `/run/edtech/gunicorn.sock`.

---

## 2. Подготовка кода и DNS
1. Зафиксируйте и отправьте изменения в Git-репозиторий (локально на Windows `.gitattributes` переводит скрипты и конфиги в `LF`).
2. В панели DNS вашего домена добавьте `A`-запись, указывающую на публичный IPv4-адрес VPS (например, `learn.example.uz -> 203.0.113.10`).

---

## 3. Быстрый автоматический деплой на VPS
Подключитесь к серверу по SSH и клонируйте проект в `/opt/edtech`:

```bash
sudo mkdir -p /opt/edtech
sudo git clone <URL_ВАШЕГО_РЕПОЗИТОРИЯ> /opt/edtech
sudo bash /opt/edtech/deploy/setup_vps.sh learn.example.uz admin@example.uz
```

Что сделает скрипт [`deploy/setup_vps.sh`](deploy/setup_vps.sh):
1. Установит `postgresql`, `redis-server`, `nginx`, `certbot`, `python3-certbot-nginx`, `ufw`.
2. Создаст пользователя `edtech`, базу `edtech` и роль `edtech_db` со случайным паролем.
3. Сгенерирует `/etc/edtech/edtech.env` с надёжным `SECRET_KEY`.
4. Создаст `/opt/edtech/.venv`, выполнит `migrate`, `collectstatic`, загрузит и опубликует все уроки командой `load_all_lessons --publish`.
5. Настроит и запустит `systemd`-сервис `edtech`, конфигурацию Nginx и UFW-фаервол.
6. Получит бесплатный SSL-сертификат Let's Encrypt через Certbot и включит принудительный редирект на HTTPS (`SECURE_SSL_REDIRECT=True`).

> Если домен ещё не переключился на IP сервера, передайте только домен без email:  
> `sudo bash /opt/edtech/deploy/setup_vps.sh learn.example.uz`  
> а после обновления DNS выпустите SSL одной командой `certbot`.

Создать администратора Django:

```bash
cd /opt/edtech && sudo bash -c 'set -a; source /etc/edtech/edtech.env; set +a; DJANGO_SETTINGS_MODULE=config.settings.prod .venv/bin/python manage.py createsuperuser'
```

---

## 4. Ручной деплой (если нужен полный контроль)
1. Установка пакетов и создание БД:
   ```bash
   sudo apt update && sudo apt install -y python3-venv postgresql redis-server nginx certbot python3-certbot-nginx ufw git
   sudo useradd --system --gid www-data --home /opt/edtech --shell /usr/sbin/nologin edtech
   sudo mkdir -p /var/lib/edtech/media /etc/edtech
   sudo chown -R edtech:www-data /var/lib/edtech
   sudo -u postgres psql -c "CREATE USER edtech_db WITH PASSWORD 'СИЛЬНЫЙ_ПАРОЛЬ';"
   sudo -u postgres createdb -O edtech_db edtech
   ```
2. Конфиг окружения: скопируйте `deploy/edtech.env.prod.example` в `/etc/edtech/edtech.env` (`chmod 600`), пропишите `DOMAIN`, `SECRET_KEY` и пароль БД; до получения SSL поставьте `SECURE_SSL_REDIRECT=False`.
3. Установка зависимостей, миграций и уроков:
   ```bash
   cd /opt/edtech
   python3 -m venv .venv
   .venv/bin/pip install -r requirements/base.txt
   set -a; source /etc/edtech/edtech.env; set +a
   export DJANGO_SETTINGS_MODULE=config.settings.prod
   .venv/bin/python manage.py migrate --noinput
   .venv/bin/python manage.py collectstatic --noinput
   .venv/bin/python manage.py load_all_lessons --publish
   sudo chown -R edtech:www-data /opt/edtech/staticfiles /var/lib/edtech/media
   ```
4. Сервисы `systemd` и `nginx`:
   ```bash
   sudo cp /opt/edtech/deploy/systemd/edtech.service /etc/systemd/system/
   sudo systemctl daemon-reload && sudo systemctl enable --now edtech
   sudo sed "s/__DOMAIN__/learn.example.uz/g" /opt/edtech/deploy/nginx/edtech.conf | sudo tee /etc/nginx/sites-available/edtech >/dev/null
   sudo ln -sf /etc/nginx/sites-available/edtech /etc/nginx/sites-enabled/edtech
   sudo rm -f /etc/nginx/sites-enabled/default
   sudo nginx -t && sudo systemctl reload nginx
   ```
5. HTTPS через Certbot:
   ```bash
   sudo certbot --nginx -d learn.example.uz --redirect
   sudo sed -i 's/^SECURE_SSL_REDIRECT=.*/SECURE_SSL_REDIRECT=True/' /etc/edtech/edtech.env
   sudo systemctl restart edtech
   ```

---

## 5. Обновление одной командой (`deploy-python`), логи и бэкап
- **Один раз создайте глобальную команду `deploy-python` на сервере**:
  ```bash
  ln -sf /var/www/python_backend/deploy/update.sh /usr/local/bin/deploy-python
  chmod +x /var/www/python_backend/deploy/update.sh
  ```
- **Дальнейшее обновление после любого `git push`** (загружает код, ставит новые пакеты только при изменении `requirements/`, применяет миграции, собирает статику, загружает уроки при изменении `content/fixtures/`, перезапускает **только** `edtech.service` и проверяет `/healthz/`):
  ```bash
  deploy-python
  ```
  *(При необходимости принудительно переустановить зависимости и перегрузить все уроки: `deploy-python --full`.)*
- **Посмотреть логи приложения и Nginx**:
  ```bash
  sudo journalctl -u edtech -n 100 -f
  sudo tail -f /var/log/nginx/error.log
  ```
- **Проверить работоспособность**:
  ```bash
  curl -i https://python.mdauletov.uz/healthz/
  ```
- **Резервная копия БД**:
  ```bash
  sqlite3 /var/lib/edtech/db.sqlite3 ".backup '/root/edtech_$(date +%F).sqlite3'"
  ```
