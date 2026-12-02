# SPEC — Bilingual Python EdTech Platform (0 → Senior Backend)

Единая спецификация проекта для работы в Antigravity. Подробный план этапов платформы и список всех 148 уроков — в [ROADMAP.md](ROADMAP.md).

---

## 1. Обзор проекта и стек

Двуязычная образовательная платформа по Python Backend с нуля до Senior на русском (`ru`) и каракалпакском на современной латинице (`qq`).

- **Backend:** Django 5 (`>=5.1,<5.3`) + Django REST Framework (`>=3.15,<4`), `django-environ`, `django-filter`
- **БД и кэш:** SQLite (`db.sqlite3`) для локальной разработки по умолчанию; PostgreSQL 16 (`psycopg 3`) + Redis 7 + Celery 5.4 для продакшена (`DATABASE_URL`, `REDIS_URL`)
- **Контент и рендер:** Markdown + Pygments (подсветка кода), двуязычные SVG/ASCII/Mermaid-диаграммы, Vanilla JS + CSS (светлая/тёмная тема)
- **Учебные зависимости в окружении:** `aiogram>=3.13,<4`, `SQLAlchemy[asyncio]>=2.0,<3`, `aiosqlite>=0.20` (для проверки задач модулей 3 и 5)
- **Тесты:** `pytest` + `pytest-django` (`pytest.ini` → `config.settings.base`)
- **Инфраструктура:** Docker (`python:3.12-slim`), Docker Compose (`db`, `redis`, `web` на Gunicorn); Nginx + SSL + CI/CD запланированы на этап P11 (Модуль 8)
- **Окружение:** виртуальное окружение `.venv` уже создано в корне репозитория — **не пересоздавать**, запускать команды через `.\.venv\Scripts\python.exe` и `.\.venv\Scripts\pytest.exe`.

---

## 2. Жёсткие правила (Core Rules)

Нарушение любого из правил ниже недопустимо; ключевые инварианты проверяются автоматически в моделях (`clean()`), загрузчике (`load_lesson`) и тестах.

### 2.1 Двуязычность (`ru` + `qq`)
- Весь контент и UI обязаны иметь **оба перевода**: `ru` (русский) и `qq` (каракалпакский на современной латинице).
- **Стиль `qq`:** живой, естественный и понятный язык (современная латиница: `á, ǵ, ı, ń, ó, ú, h`); строго соблюдайте сингармонизм и каракалпакскую орфографию (например, `nolden`, `indeksler`, `moduller`, `cikller`, а не узбекские/смешанные окончания `-dan`/`-lar` на мягких основах); IT-термины сохраняются в оригинале или в скобках с понятным пояснением. В примерах и задачах допустимы локальные имена (`Neslixan`, `Maman`, `Gulzira`, `Ruslan`, `Ernazar`, `Ajiniyaz` и т. п.).
- **Хранение в БД:** модель «две колонки на поле» (`<name>_ru` / `<name>_qq`) через абстрактный базовый класс `apps.core.models.BilingualModel`.
- **Отображение в UI:** обе языковые версии рендерятся в DOM (`data-l="ru"` и `data-l="qq"` через теги `{% bi %}`, `{% tr %}`, `{% bihtml %}` и JS-хелпер `App.bi()`), переключение мгновенное на клиенте через `<html data-lang>` + cookie `lang` + `localStorage`.

### 2.2 Педагогика («На человеческом языке»)
Каждый урок обязан содержать все 5 блоков (на обоих языках):
1. **Бытовая аналогия** (`analogy_ru` / `analogy_qq`, Markdown) — понятное объяснение концепции через жизненную ситуацию.
2. **Визуальная схема/диаграмма** (`diagram` + `diagram_format`) — предпочтительно двуязычный `svg` (см. раздел 4.2); поддерживаются также `ascii` и `mermaid`.
3. **Теория** (`theory_ru` / `theory_qq`, Markdown) — структурированное объяснение с таблицами и короткими примерами кода.
4. **Пример кода и построчный разбор** (`code_example_ru` / `code_example_qq` — одинаковая логика, но комментарии, строки вывода и docstring на языке урока; `code_walkthrough_ru` / `code_walkthrough_qq`).
5. **Типичные ошибки** (`common_mistakes_ru` / `common_mistakes_qq`, Markdown) — нумерованный список частых граблей с объяснением причин и исправлением.

### 2.3 Практика (строго 8 задач на урок)
- В каждом уроке **ровно 8 задач** (`EXERCISES_PER_LESSON = 8`) по нарастающей сложности (`difficulty` 1..8):
  - **1–2** — `warmup` (Разминка / Qızıw)
  - **3–5** — `base` (База / Tiykar)
  - **6–7** — `applied` (Прикладной кейс / Ámeliy másele)
  - **8** — `logic` (Задача на логику / Logika — без высшей математики)
- У каждой задачи обязательно есть:
  - `statement_ru`, `statement_qq` (Markdown)
  - `hint_ru`, `hint_qq`
  - `starter_code`
  - `test_code` (Python `assert`-проверки)
  - `solution_code`
  - `solution_explanation_ru`, `solution_explanation_qq` (Markdown)
- **Обязательная проверка раннером:** `solution_code` обязан проходить `test_code` (код возврата `0`), а `starter_code` **не должен** проходить `test_code` (задача не может быть решена «из коробки»).

### 2.4 Тесты (строго 10 вопросов + Пересдача / Retake)
- В каждом уроке **ровно 10 вопросов** (`QUESTIONS_PER_LESSON = 10`, `number` 1..10).
- У каждого вопроса **ровно 4 уникальных варианта ответа** на каждом языке (`options_ru`, `options_qq`), индекс правильного `correct_option` (`1..4`) и подробное объяснение `explanation_ru` / `explanation_qq`.
- **Порог прохождения:** `>= 8/10` (80%, `PASS_THRESHOLD = 8`).
- **Логика пересдачи (`QuizAttempt`):**
  - 1-я попытка (`attempt_number = 1`, `seed = 0`) — исходный порядок вопросов и вариантов.
  - Если тест не сдан (`score < 8`), следующая попытка получает новый случайный `seed` (`1..2^31-1`), которым детерминированно перемешиваются и вопросы, и варианты ответа (`QuizAttempt.build_layout`).
  - Незавершённая попытка переиспользуется; изменить ответ на уже отвеченный вопрос нельзя; разбор вопроса показывается сразу после ответа (и в итоговом ревью).

### 2.5 ЗАПРЕТ НА СОКРАЩЕНИЯ
- **Запрещено** писать `# TODO`, `TODO`, `...остальные задачи по аналогии`, `заполнить позже`, `fill later` или любые заглушки.
- Все 8 задач и все 10 вопросов всегда генерируются **полностью**.
- Инвариант проверяется автоматически: `FORBIDDEN_MARKERS = ("TODO", "по аналогии", "заполнить позже", "fill later")` в `apps/core/models.py` и проверка `TODO` в `Exercise.clean()`.

---

## 3. Архитектура и структура репозитория

```text
d:/edtech/python-backend/
├── SPEC.md                          # эта спецификация
├── ROADMAP.md                       # этапы P0–P12 и каталог 148 уроков
├── manage.py
├── pytest.ini
├── Dockerfile / docker-compose.yml
├── .env.example
├── requirements/{base,dev}.txt
├── config/
│   ├── urls.py                      # /admin/ + apps.web.urls
│   ├── asgi.py / wsgi.py
│   └── settings/{base,prod}.py
├── apps/
│   ├── core/models.py               # BilingualModel, FORBIDDEN_MARKERS
│   ├── courses/
│   │   ├── models.py                # Module, Lesson, completeness(), publish guard
│   │   ├── admin.py                 # админка с индикатором готовности и publish_ready
│   │   ├── migrations/              # 0002_seed_modules засеивает 8 модулей
│   │   └── management/commands/load_lesson.py
│   ├── practice/
│   │   ├── models.py                # Exercise (1..8), ExerciseProgress
│   │   └── admin.py
│   ├── quizzes/
│   │   ├── models.py                # QuizQuestion (1..10), QuizAttempt (Retake)
│   │   └── admin.py
│   └── web/
│       ├── urls.py / views.py       # HTML-страницы + интерактивный JSON API
│       ├── services.py              # render_markdown, highlight_python, run_exercise
│       ├── context_processors.py    # LANG из cookie
│       ├── templatetags/web_extras.py # bi, tr, bihtml
│       ├── templates/               # base, home, module, lesson, login/register
│       └── static/web/              # app.css, pygments.css, app.js, lesson.js
├── content/
│   └── fixtures/module_01..08/lesson_NN.json
└── tests/
    ├── test_content_models.py       # модели, инварианты, Retake
    ├── test_load_lesson.py          # загрузчик, раннер, валидация фикстур М1
    └── test_web.py                  # страницы, i18n, прогресс, API упражнений и тестов
```

### 3.1 Текущие маршруты и API (`apps/web/urls.py`)
- **Страницы:** `/` (каталог модулей и прогресс), `/m/<slug>/` (уроки модуля), `/lesson/<slug>/` (урок: теория + 8 задач + тест), `/accounts/login|logout|register/`, `/admin/`.
- **Интерактивный JSON API** (все `POST`, CSRF, требуется авторизация → иначе `401`):
  - `POST /api/exercise/<exercise_id>/hint/` — выдаёт `hint.{ru,qq}`, ставит `hint_viewed=True`.
  - `POST /api/exercise/<exercise_id>/solution/` — выдаёт `code_html` + `explanation_html.{ru,qq}`, ставит `solution_viewed=True`.
  - `POST /api/exercise/<exercise_id>/check/` — тело `{"code": "..."}` (до 20 000 символов), запускает `run_exercise`, обновляет `ExerciseProgress`.
  - `POST /api/lesson/<slug>/quiz/start/` — возвращает текущую открытую или новую попытку с вопросами на обоих языках (без правильных ответов).
  - `POST /api/quiz/<attempt_id>/answer/` — тело `{"question_id": int, "option": 0..3}`, фиксирует ответ, возвращает разбор и завершает попытку на 10-м ответе.

> **Безопасность `run_exercise` (`apps/web/services.py`):** сейчас используется локальный dev-раннер (`python -I`, `TIMEOUT_SECONDS = 10`, `MAX_OUTPUT = 4000`, `CODE_EXEC_ENABLED = DEBUG`), который **не изолирует ФС и сеть**. Для публичного деплоя включать автопроверку можно только после реализации контейнерной песочницы (этап P7 из `ROADMAP.md`).

---

## 4. Формат фикстуры урока и конвейер контента

### 4.1 JSON-схема (`content/fixtures/module_NN/lesson_NN.json`)

```json
{
  "module_order": 3,
  "lesson": {
    "slug": "m3-l05",
    "order": 5,
    "title_ru": "...",
    "title_qq": "...",
    "analogy_ru": "...",
    "analogy_qq": "...",
    "diagram_format": "svg",
    "diagram": "<svg viewBox=\"0 0 760 ...\" xmlns=\"http://www.w3.org/2000/svg\" class=\"dg\" role=\"img\" aria-label=\"...\">...</svg>",
    "theory_ru": "...",
    "theory_qq": "...",
    "code_example_ru": "...",
    "code_example_qq": "...",
    "code_walkthrough_ru": "...",
    "code_walkthrough_qq": "...",
    "common_mistakes_ru": "...",
    "common_mistakes_qq": "..."
  },
  "exercises": [
    {
      "difficulty": 1,
      "statement_ru": "...",
      "statement_qq": "...",
      "hint_ru": "...",
      "hint_qq": "...",
      "starter_code": "...",
      "test_code": "...",
      "solution_code": "...",
      "solution_explanation_ru": "...",
      "solution_explanation_qq": "..."
    }
  ],
  "questions": [
    {
      "number": 1,
      "text_ru": "...",
      "text_qq": "...",
      "options_ru": ["...", "...", "...", "..."],
      "options_qq": ["...", "...", "...", "..."],
      "correct_option": 1,
      "explanation_ru": "...",
      "explanation_qq": "..."
    }
  ]
}
```

### 4.2 Стандарт SVG-диаграмм (`diagram_format: "svg"`)
- Корневой тег: `<svg viewBox="0 0 760 H" xmlns="http://www.w3.org/2000/svg" class="dg" role="img" aria-label="...">`.
- Все текстовые подписи с переводом дублируются парами `<text data-l="ru" ...>` и `<text data-l="qq" ...>` с одинаковыми координатами — CSS автоматически скрывает неактивный язык.
- Использовать существующие CSS-классы из `apps/web/static/web/app.css` (поддерживают светлую и тёмную тему):
  - Блоки: `.dg-box` + цветовые модификаторы `.dg-str`, `.dg-int`, `.dg-float`, `.dg-bool`, `.dg-none`; карточки `.dg-card`, теги `.dg-tag`, бэйджи `.dg-badge`, терминал `.dg-term` (`.dg-termtext`, `.dg-termgreen`).
  - Текст: `.dg-title`, `.dg-name`, `.dg-val`, `.dg-type`, `.dg-code`, `.dg-op`, `.dg-mono-s`, `.dg-cap`, `.dg-cap2`, `.dg-strong`, `.dg-num`.
  - Линии/стрелки: `.dg-line`, `.dg-line2`, `.dg-link`, `.dg-arrow`, `.dg-arrowhead`, `.dg-brace`.

### 4.3 Стандарт тестов в упражнениях (`test_code`)
- Раннер (`apps/web/services.py`) выполняет `solution.py` в чистом пространстве имён, сохраняет stdout в переменную `output`, затем выполняет `checks.py`.
- Для нескольких тест-кейсов (и защиты от хардкода) блоки в `test_code` разделяются строкой `#---`; строки вида `# stdin: значение` подаются в `input()`.
- **Модуль 2 (SQL):** проверки выполняются через встроенный `sqlite3` (in-memory) с `PRAGMA foreign_keys = ON`.
- **Модуль 3 (Aiogram 3):** проверки выполняются оффлайн без реального токена и сети — через `RecordingSession(BaseSession)` и `await dp.feed_update(bot, update)`.

### 4.4 Алгоритм создания и загрузки нового урока
1. Определить тему и номер следующего урока по `ROADMAP.md` (Часть B), проверить предыдущий урок модуля для согласованности терминологии и стиля.
2. Сформировать полный файл `content/fixtures/module_NN/lesson_NN.json` (без сокращений: все 5 блоков теории + SVG + 8 задач + 10 вопросов на `ru` и `qq`).
3. Загрузить в БД с полной верификацией и публикацией:
   ```powershell
   .\.venv\Scripts\python.exe manage.py load_lesson content/fixtures/module_NN/lesson_NN.json --publish
   ```
4. Убедиться, что команда вывела `задача 1..8: решение ✓, стартовый код ✗` и `OK: mX-lYY — задач 8/8, вопросов 10/10, опубликован: True`.
5. Проверить тесты (`pytest`) при изменении кода приложения или добавлении новых проверок.

---

## 5. Программа курса (8 модулей) и текущий статус

Слаг каждого модуля зафиксирован в `apps/courses/migrations/0002_seed_modules.py`:

| № | Slug | Тема | План (уроков) | Готово и опубликовано |
|---|---|---|---|---|
| 1 | `python-base` | Python Base (с нуля до ООП) | 32 | **32 / 32** |
| 2 | `sql-postgresql` | SQL и PostgreSQL | 18 | **18 / 18** |
| 3 | `telegram-bots` | Telegram-боты (Aiogram 3, FSM, Middlewares, БД) | 15 | **15 / 15** |
| 4 | `django-drf` | Django и DRF (ORM, Serializers, JWT, select/prefetch_related) | 22 | **22 / 22** |
| 5 | `fastapi-sqlalchemy` | FastAPI и Async SQLAlchemy 2.0 | 16 | 0 / 16 *(следующий: `M5-L01`)* |
| 6 | `redis-celery` | Redis и Celery / Celery Beat | 11 | 0 / 11 |
| 7 | `senior-architecture` | Senior Architecture, Pytest, Highload | 18 | 0 / 18 |
| 8 | `linux-docker-deploy` | Linux, Docker, Docker Compose, Nginx, SSL, CI/CD Deploy | 16 | 0 / 16 |
| **Итого** | | | **148** | **87 / 148** |

---

## 6. Основные команды разработки

```powershell
# Проверка конфигурации Django
.\.venv\Scripts\python.exe manage.py check

# Миграции
.\.venv\Scripts\python.exe manage.py migrate

# Локальный сервер
.\.venv\Scripts\python.exe manage.py runserver

# Загрузка и проверка урока (идемпотентно по slug)
.\.venv\Scripts\python.exe manage.py load_lesson content/fixtures/module_03/lesson_05.json --publish

# Запуск тестов (быстрые тесты ядра и веба)
.\.venv\Scripts\pytest.exe tests/test_content_models.py tests/test_web.py

# Полный прогон тестов (включая верификацию всех фикстур М1)
.\.venv\Scripts\pytest.exe

# Docker Compose (Postgres + Redis + Gunicorn)
docker compose up -d --build
```
