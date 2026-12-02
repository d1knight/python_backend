# ROADMAP — Bilingual Python EdTech Platform (0 → Senior Backend)

Источник правил: [SPEC.md](SPEC.md). Языки контента: `ru` + `qq` (каракалпакская латиница).
Окружение: виртуальное окружение `.venv` уже создано в корне проекта (не пересоздавать).

---

## Часть A. Технический план разработки платформы

### A1. Архитектурные решения

| Вопрос | Решение | Обоснование |
|---|---|---|
| Бэкенд платформы | **Django 5 + DRF** | Админка «из коробки» для контент-менеджеров, зрелая ORM, i18n. FastAPI изучается как учебный модуль (М5), а не как основа платформы |
| БД | PostgreSQL 16 | JSONB для фикстур задач/тестов, полнотекстовый поиск |
| Кэш / очереди | Redis 7 + Celery + Celery Beat | Сессии, кэш курсов, e-mail, напоминания, пересчёт прогресса |
| Двуязычность | Модель «две колонки на поле» (`title_ru`, `title_qq`) | Жёсткое правило SPEC.md: у всего контента оба перевода; проще валидировать, чем gettext-каталоги для контента. gettext (`.po`) — только для статичного UI |
| Исполнение кода учеников | Изолированный sandbox-контейнер (Docker, без сети, лимиты CPU/RAM/time) вызывается Celery-воркером | Безопасность — код пользователя никогда не исполняется в процессе Django |
| Деплой | Docker Compose: `nginx`, `web` (gunicorn), `worker`, `beat`, `postgres`, `redis`, `bot` | Совпадает с программой М8 |

### A2. Структура репозитория

```
python-backend/
├── .venv/                      # уже создан
├── SPEC.md
├── ROADMAP.md
├── requirements/{base,dev,prod}.txt
├── manage.py
├── config/                     # settings/{base,dev,prod}.py, urls.py, celery.py
├── apps/
│   ├── accounts/               # пользователи, JWT, выбор языка ru/qq
│   ├── courses/                # Module, Lesson, Theory-блоки (bilingual)
│   ├── practice/               # Task (8 на урок), hint, solution
│   ├── quizzes/                # Question (10 на урок), Choice, Attempt, Retake
│   ├── progress/               # прогресс, сертификаты, XP
│   ├── sandbox/                # запуск кода в изоляции + проверка решений
│   └── bot/                    # Telegram-бот (aiogram 3) — клиент платформы
├── content/
│   ├── fixtures/module_01/lesson_01.json   # итог работы /gen-lesson
│   └── schema/lesson.schema.json           # JSON Schema валидации урока
├── tests/
├── docker/ + docker-compose.yml + nginx/
└── .github/workflows/ci.yml
```

### A3. Модель данных (ядро)

- `Module(order, slug, title_ru, title_qq, description_ru, description_qq)`
- `Lesson(module FK, order, slug, title_ru/qq, analogy_ru/qq, diagram (ascii|mermaid), theory_ru/qq, code_walkthrough JSON, common_mistakes_ru/qq)`
- `Task(lesson FK, number 1..8, level[warmup|base|applied|logic], statement_ru/qq, hint_ru/qq, solution_code, solution_explanation_ru/qq, tests JSON)` — `UNIQUE(lesson, number)`, `CHECK number BETWEEN 1 AND 8`
- `Question(lesson FK, number 1..10, text_ru/qq, explanation_ru/qq)`; `Choice(question FK, text_ru/qq, is_correct)` — ровно 4, ровно 1 верный
- `QuizAttempt(user, lesson, score, passed, seed, created_at)` — порог `score >= 8`
- `TaskSubmission(user, task, code, status, output)`; `LessonProgress(user, lesson, theory_done, tasks_done, quiz_passed)`

**Инварианты (валидируются в `clean()`, в схеме JSON и в CI-тесте):**
1. У урока ровно 8 задач и ровно 10 вопросов.
2. Любое текстовое поле имеет заполненные `ru` и `qq`.
3. Нет подстрок `TODO`, `по аналогии`, `заполнить позже`, `...`-заглушек.
4. У каждой задачи есть `hint` и `solution`; у вопроса — 4 варианта и оба `explanation`.
5. Урок содержит: аналогию, диаграмму, построчный разбор кода, «Типичные ошибки».

### A4. Логика пересдачи (Retake)

1. `POST /api/lessons/{id}/quiz/start` → создаёт `QuizAttempt(seed)`; порядок вопросов и вариантов — `random.Random(seed).shuffle`.
2. `POST /api/quiz/{attempt}/submit` → считает `score`; `passed = score >= 8`.
3. Если `passed=False` — следующий `start` выдаёт **новый seed** (новые порядки), результат фиксируется, показываются `explanation_*` по ошибкам.
4. Урок засчитан только при `quiz_passed` (+ опционально все задачи выполнены).

### A5. API (DRF, версия `/api/v1/`)

`auth/register|login|refresh` · `modules/` · `modules/{slug}/lessons/` · `lessons/{slug}/` · `lessons/{slug}/tasks/` · `tasks/{id}/hint` · `tasks/{id}/solution` (после попытки) · `tasks/{id}/run` (async → Celery) · `lessons/{slug}/quiz/start|submit` · `me/progress/`. Язык — заголовок `Accept-Language: ru|qq` либо `?lang=`.

### A6. Этапы разработки платформы

| Этап | Содержание | Результат / критерий готовности |
|---|---|---|
| P0. Каркас | Активация `.venv`, `requirements`, Django-проект, настройки base/dev/prod, `.env`, pre-commit (ruff, black) | `manage.py check` проходит, линтер зелёный |
| P1. Docker dev | `docker-compose` (postgres, redis, web), healthchecks | `docker compose up` поднимает всё |
| P2. Ядро контента | Модели Module/Lesson/Task/Question/Choice, миграции, админка с двумя языками | Можно завести урок через админку |
| P3. Загрузка контента | JSON Schema + management-команда `load_lesson <file>` (идемпотентная, upsert по slug) + валидатор инвариантов A3 | Фикстура урока грузится или отклоняется с понятной ошибкой |
| P4. Auth и профиль | Регистрация, JWT, язык интерфейса | Тесты auth |
| P5. Чтение и прогресс | API модулей/уроков, `LessonProgress` | Фронт видит программу на ru и qq |
| P6. Тесты и Retake | Раздел A4 | Покрытие unit-тестами порога 7/8/9 и смены seed |
| P7. Sandbox | Контейнер-исполнитель, Celery-задача, таймаут 5с, лимит памяти 128МБ, без сети | Задача проверяется на тест-кейсах |
| P8. Фоновые задачи | Celery Beat: напоминания, стрик, очистка попыток | Расписание работает |
| P9. Telegram-бот | Уроки/тесты в боте (aiogram 3, FSM) поверх API | Прохождение теста в Telegram |
| P10. Качество | Pytest ≥ 85% покрытия ядра, нагрузка (locust), кэширование каталога | CI зелёный |
| P11. Прод-деплой | Nginx + SSL (Let's Encrypt), CI/CD, бэкапы Postgres, Sentry | Публичный домен с HTTPS |
| P12. Контент-конвейер | Генерация уроков через `/gen-lesson` модуль за модулем, CI валидирует каждую фикстуру | Все уроки из части B загружены |

### A7. Конвейер контента

1. Берём строку урока из части B → навык `gen-lesson` → `content/fixtures/module_NN/lesson_NN.json`.
2. CI: `jsonschema` + проверка инвариантов A3 + прогон `solution` каждой задачи в sandbox (решение обязано проходить собственные тесты).
3. Языковая проверка `qq`: латиница, термины в скобках/оригинале с пояснением; ревью носителем перед публикацией.
4. `load_lesson` → staging → публикация.

### A8. Контроль качества

- Определение готовности урока (DoD): 8 задач + 10 вопросов, оба языка, схема пройдена, решения запущены, ревью `qq`.
- Определение готовности модуля: все уроки DoD + итоговый проект + итоговый экзамен (20 вопросов из банка, порог 80%).

---

## Часть B. Программа курса — 8 модулей

Формат каждого урока: аналогия → диаграмма → теория → построчный разбор кода → «Типичные ошибки» → **8 задач** (1–2 разминка, 3–5 база, 6–7 прикладной кейс, 8 логика) → **тест 10 вопросов (порог 8/10, Retake)**.
Идентификатор урока: `M{модуль}-L{номер}`.

### Модуль 1. Python Base (с нуля до ООП) — 32 урока

**Блок 1.1 Первые шаги**
- M1-L01 Введение в Python, переменные и типы данных (аналогия «коробка с наклейкой», `type()`, f-строки) — *объединяет бывшие L01, L03 и L04*
- M1-L02 Редактор, терминал и первая программа: `print` (`sep`, `end`), комментарии, чтение ошибок, запуск из `.venv`
- M1-L03 Переменные и память: имена как ссылки, множественное присваивание, обмен значений, `+=`, константы
- M1-L04 Типы данных вглубь: `int`/`float`, неточность дробей, приведение типов, `bool` и истинность значений
- M1-L05 Арифметика и операторы (`//`, `%`, `**`), приоритеты
- M1-L06 Строки: индексы, срезы, методы
- M1-L07 Форматирование: f-строки, `format`
- M1-L08 Ввод `input()` и приведение типов

**Блок 1.2 Управление потоком**
- M1-L09 Сравнения и логические операторы
- M1-L10 Условия `if / elif / else`
- M1-L11 Цикл `while`, `break`, `continue`
- M1-L12 Цикл `for` и `range`
- M1-L13 Вложенные циклы и паттерны
- M1-L14 Отладка: чтение traceback, `print`-debug, `pdb`

**Блок 1.3 Структуры данных**
- M1-L15 Списки (`list`) и методы
- M1-L16 Кортежи (`tuple`) и распаковка
- M1-L17 Словари (`dict`)
- M1-L18 Множества (`set`)
- M1-L19 Генераторы списков/словарей/множеств
- M1-L20 Сортировка, `sorted`, `key`, `lambda`, `map/filter/zip/enumerate`

**Блок 1.4 Функции и модули**
- M1-L21 Функции: параметры, `return`, область видимости
- M1-L22 `*args`, `**kwargs`, значения по умолчанию, ловушка мутабельных аргументов
- M1-L23 Рекурсия, замыкания
- M1-L24 Модули, пакеты, `import`, стандартная библиотека (`math`, `random`, `datetime`, `collections`)
- M1-L25 Работа с файлами, `with`, `pathlib`, CSV, JSON

**Блок 1.5 Ошибки и ООП**
- M1-L26 Исключения: `try/except/else/finally`, `raise`, свои исключения
- M1-L27 Классы и объекты, `__init__`, атрибуты, методы
- M1-L28 Инкапсуляция, `@property`, `@classmethod`, `@staticmethod`
- M1-L29 Наследование, `super()`, полиморфизм, MRO
- M1-L30 Магические методы (`__str__`, `__repr__`, `__eq__`, `__len__`…), `dataclass`
- M1-L31 Итераторы, генераторы (`yield`), декораторы, контекстные менеджеры
- M1-L32 Типизация (`typing`), `venv`/`pip`, итоговый проект: консольное приложение «Менеджер задач» с сохранением в JSON

### Модуль 2. SQL & PostgreSQL — 18 уроков

- M2-L01 Что такое БД, реляционная модель, установка PostgreSQL, `psql`, pgAdmin
- M2-L02 Типы данных, `CREATE TABLE`, ограничения (`PRIMARY KEY`, `NOT NULL`, `UNIQUE`, `CHECK`)
- M2-L03 `INSERT`, `UPDATE`, `DELETE`
- M2-L04 `SELECT`, `WHERE`, `ORDER BY`, `LIMIT/OFFSET`, `DISTINCT`
- M2-L05 Операторы: `LIKE/ILIKE`, `IN`, `BETWEEN`, `NULL`-логика
- M2-L06 Агрегаты: `COUNT/SUM/AVG/MIN/MAX`, `GROUP BY`, `HAVING`
- M2-L07 Связи: `FOREIGN KEY`, 1:N, N:M, проектирование схемы, ER-диаграммы
- M2-L08 `JOIN`: `INNER`, `LEFT`, `RIGHT`, `FULL`, `CROSS`
- M2-L09 Подзапросы и `EXISTS`
- M2-L10 CTE (`WITH`), рекурсивные CTE
- M2-L11 Оконные функции: `ROW_NUMBER`, `RANK`, `SUM() OVER`, `LAG/LEAD`
- M2-L12 Нормализация (1НФ–3НФ) и денормализация
- M2-L13 Транзакции, ACID, `BEGIN/COMMIT/ROLLBACK`, уровни изоляции, блокировки
- M2-L14 Индексы: B-tree, GIN, составные, `EXPLAIN ANALYZE`, проблема N+1 на уровне SQL
- M2-L15 Представления, функции, триггеры, `JSONB`, массивы, полнотекстовый поиск
- M2-L16 Миграции и версионирование схемы (идея Alembic/Django migrations), роли и права
- M2-L17 Python + PostgreSQL: `psycopg 3`, параметризованные запросы, защита от SQL-инъекций, пул соединений
- M2-L18 Итоговый проект: схема БД платформы (users, modules, lessons, tasks, questions, attempts) + аналитические запросы

### Модуль 3. Telegram Bots (Aiogram 3, FSM, Middlewares, БД) — 15 уроков

- M3-L01 Как работает Telegram Bot API, BotFather, токен, webhook vs long polling
- M3-L02 Асинхронность для бота: `async/await`, `asyncio` минимум
- M3-L03 Первый бот на aiogram 3: `Bot`, `Dispatcher`, `Router`, `/start`
- M3-L04 Хендлеры и фильтры (`Command`, `F`-фильтры, `Text`-сообщения)
- M3-L05 Клавиатуры: Reply и Inline, `CallbackQuery`, `CallbackData`-фабрики
- M3-L06 FSM: `StatesGroup`, `FSMContext`, пошаговые анкеты
- M3-L07 Хранилище FSM: `MemoryStorage` → `RedisStorage`
- M3-L08 Middlewares: логирование, антиспам (throttling), внедрение сессии БД
- M3-L09 Работа с медиа: фото, документы, файлы, `FSInputFile`
- M3-L10 База данных в боте: SQLAlchemy async + PostgreSQL, репозиторий пользователей
- M3-L11 Мультиязычность бота (ru/qq): выбор языка, словари/`i18n`-middleware
- M3-L12 Бот-тренажёр платформы: показ урока, 8 задач, тест из 10 вопросов, порог 8/10, пересдача
- M3-L13 Админ-функции: рассылки, статистика, роли, обработка ошибок
- M3-L14 Webhook, `aiohttp`/FastAPI-приёмник, секретный токен, тестирование ботов (`pytest-asyncio`)
- M3-L15 Итоговый проект: полнофункциональный образовательный бот, подключённый к API платформы

### Модуль 4. Django & DRF — 22 урока

- M4-L01 Архитектура Django (MTV), `startproject/startapp`, структура, настройки
- M4-L02 URL-маршрутизация, views, шаблоны
- M4-L03 Модели и ORM: поля, `Meta`, миграции
- M4-L04 QuerySet: `filter/exclude/get`, `Q`, `F`, ленивые вычисления
- M4-L05 Связи: `ForeignKey`, `OneToOne`, `ManyToMany`, `related_name`
- M4-L06 Агрегации и аннотации: `annotate`, `aggregate`, `Count`, `Subquery`
- M4-L07 `select_related` / `prefetch_related`, `Prefetch`, проблема N+1, `django-debug-toolbar`
- M4-L08 Django Admin: кастомизация, inline, `list_display`, actions
- M4-L09 Формы и валидация, CSRF
- M4-L10 Аутентификация, сессии, права, `AbstractUser`
- M4-L11 Интернационализация: `LocaleMiddleware`, gettext, bilingual-модели ru/qq
- M4-L12 DRF: `Serializer`, `ModelSerializer`, валидация, вложенные сериализаторы
- M4-L13 DRF: `APIView`, `GenericAPIView`, `ViewSet`, `Router`
- M4-L14 Пагинация, фильтрация (`django-filter`), поиск, сортировка
- M4-L15 JWT (`simplejwt`): access/refresh, blacklist, кастомные claims
- M4-L16 Permissions, throttling, роли (student/teacher/admin)
- M4-L17 Транзакции в ORM: `atomic`, `select_for_update`, гонки данных
- M4-L18 Сигналы, кастомные management-команды, загрузка фикстур уроков
- M4-L19 Документация API: `drf-spectacular`, OpenAPI/Swagger
- M4-L20 Тестирование Django/DRF: `APIClient`, factory-boy
- M4-L21 Оптимизация: индексы в моделях, `only/defer`, кэширование запросов
- M4-L22 Итоговый проект: backend платформы — модули, уроки, задачи, тесты с Retake, прогресс (реализация этапов P2–P6)

### Модуль 5. FastAPI & Async SQLAlchemy 2.0 — 16 уроков

- M5-L01 `async/await` глубоко: event loop, `asyncio.gather`, блокирующий vs неблокирующий код
- M5-L02 ASGI, Uvicorn, первый FastAPI-проект, авто-документация
- M5-L03 Path/Query параметры, тело запроса, `response_model`
- M5-L04 Pydantic v2: модели, валидаторы, `Field`, настройки (`pydantic-settings`)
- M5-L05 Зависимости: `Depends`, переиспользуемые сервисы
- M5-L06 SQLAlchemy 2.0: `DeclarativeBase`, `Mapped`, `mapped_column`, типизация
- M5-L07 Async-движок и сессия: `create_async_engine`, `AsyncSession`, lifecycle
- M5-L08 CRUD: `select()`, `insert/update/delete`, `scalars()`
- M5-L09 Связи и загрузка: `selectinload`, `joinedload`, `lazy="raise"`, борьба с N+1
- M5-L10 Alembic: миграции, async-окружение, автогенерация
- M5-L11 Аутентификация: OAuth2 Password flow, JWT, хеширование паролей (argon2/bcrypt)
- M5-L12 Слоистая архитектура: router → service → repository, Unit of Work
- M5-L13 Обработка ошибок, middleware, CORS, lifespan, background tasks
- M5-L14 WebSocket и стриминг (живой прогресс проверки кода)
- M5-L15 Тестирование: `pytest-asyncio`, `httpx.AsyncClient`, тестовая БД, переопределение зависимостей
- M5-L16 Итоговый проект: микросервис «Sandbox-проверка решений» на FastAPI + async SQLAlchemy

### Модуль 6. Redis & Celery / Celery Beat — 11 уроков

- M6-L01 Что такое Redis, структуры данных (`string/hash/list/set/zset`), `redis-cli`
- M6-L02 `redis-py` и `redis.asyncio`, TTL, транзакции, pipeline
- M6-L03 Кэширование: cache-aside, инвалидация, cache stampede, Django cache framework
- M6-L04 Сессии, rate limiting, блокировки (`SET NX`), рейтинг лидеров на `zset`
- M6-L05 Pub/Sub и Streams, Redis как FSM-хранилище бота
- M6-L06 Зачем очереди задач; архитектура Celery: broker, worker, backend
- M6-L07 Первые задачи: `@shared_task`, `delay/apply_async`, результаты, статусы
- M6-L08 Надёжность: retries, `acks_late`, идемпотентность, таймауты, dead-letter-подход
- M6-L09 Цепочки и группы: `chain`, `group`, `chord`; маршрутизация очередей, приоритеты
- M6-L10 Celery Beat: периодические задачи, crontab, `django-celery-beat`, напоминания и стрики
- M6-L11 Мониторинг (Flower), итоговый проект: e-mail/Telegram-уведомления, пересчёт рейтинга, кэш каталога (этапы P7–P8)

### Модуль 7. Senior Architecture, Pytest, Highload — 18 уроков

**Блок 7.1 Качество кода**
- M7-L01 Чистый код: именование, функции, комментарии, code review
- M7-L02 Принципы SOLID на Python, DRY/KISS/YAGNI
- M7-L03 Паттерны проектирования: Factory, Strategy, Observer, Adapter, Repository, Unit of Work
- M7-L04 Типизация: `mypy`, `Protocol`, `Generic`, `TypedDict`
- M7-L05 Линтеры и форматеры: `ruff`, `black`, `pre-commit`

**Блок 7.2 Тестирование**
- M7-L06 Pytest основы: assert, фикстуры, `parametrize`, маркеры
- M7-L07 Моки и патчи: `unittest.mock`, `pytest-mock`, изоляция внешних сервисов
- M7-L08 Тесты БД и API: транзакционные фикстуры, `factory-boy`, покрытие `pytest-cov`
- M7-L09 TDD на практике, тестовая пирамида, property-based тесты (`hypothesis`)

**Блок 7.3 Архитектура и Highload**
- M7-L10 Чистая/гексагональная архитектура, DDD-основы, bounded contexts
- M7-L11 Монолит vs микросервисы, модульный монолит, границы сервисов
- M7-L12 Профилирование: `cProfile`, `py-spy`, память, GIL, `multiprocessing` vs `threading` vs `asyncio`
- M7-L13 Масштабирование БД: пулы соединений (PgBouncer), реплики, партиционирование, шардинг
- M7-L14 Кэширование на нескольких уровнях, CDN, идемпотентные API, rate limiting
- M7-L15 Очереди сообщений: RabbitMQ/Kafka (обзор), паттерн Outbox, eventual consistency
- M7-L16 Безопасность: OWASP Top 10, SQL-инъекции, XSS, CSRF, секреты, JWT-ловушки
- M7-L17 Наблюдаемость: структурные логи, метрики Prometheus, Grafana, Sentry, трассировка
- M7-L18 Нагрузочное тестирование (`locust`), SLO/SLA, итоговый проект: аудит и оптимизация платформы под 1000 RPS (этап P10)

### Модуль 8. Linux, Docker, Docker Compose, Nginx, SSL, CI/CD Deploy — 16 уроков

- M8-L01 Linux: файловая система, команды, права `chmod/chown`, пользователи
- M8-L02 Процессы, `systemd`, логи `journalctl`, `grep/awk/sed`, pipe
- M8-L03 SSH: ключи, `scp/rsync`, `ufw`, `fail2ban`, первичная настройка VPS
- M8-L04 Сети: порты, DNS, `curl`, `ss`, понимание HTTP/HTTPS
- M8-L05 Docker: образы, контейнеры, `docker run`, volumes, networks
- M8-L06 `Dockerfile` для Python: слои, multi-stage, `.dockerignore`, non-root, размер образа
- M8-L07 Docker Compose: сервисы, depends_on + healthcheck, env, volumes
- M8-L08 Полный стек в Compose: Django/FastAPI + Postgres + Redis + Celery + Beat + bot
- M8-L09 Gunicorn/Uvicorn workers, статика и медиа, миграции при старте
- M8-L10 Nginx: reverse proxy, `upstream`, gzip, кэш статики, лимиты, WebSocket-проксирование
- M8-L11 Домен и DNS, SSL: Let's Encrypt, Certbot, автообновление, HSTS, редирект HTTP→HTTPS
- M8-L12 Управление секретами и конфигурацией: `.env`, Docker secrets, 12-factor
- M8-L13 Git workflow и GitHub Actions: lint → test → build → push образа в registry
- M8-L14 CD: автоматический деплой по SSH, zero-downtime (rolling/blue-green), откат
- M8-L15 Бэкапы и восстановление Postgres, мониторинг, алерты, `healthcheck`
- M8-L16 Итоговый проект: боевой деплой платформы на VPS под своим доменом с HTTPS и CI/CD (этап P11)

---

## Сводка

| Модуль | Тема | Уроков | Задач (×8) | Вопросов (×10) |
|---|---|---|---|---|
| 1 | Python Base | 32 | 256 | 320 |
| 2 | SQL & PostgreSQL | 18 | 144 | 180 |
| 3 | Telegram Bots | 15 | 120 | 150 |
| 4 | Django & DRF | 22 | 176 | 220 |
| 5 | FastAPI & Async SQLAlchemy | 16 | 128 | 160 |
| 6 | Redis & Celery | 11 | 88 | 110 |
| 7 | Senior Architecture | 18 | 144 | 180 |
| 8 | Linux / Docker / Deploy | 16 | 128 | 160 |
| **Итого** | | **148** | **1184** | **1480** |

## Рекомендуемый порядок работы

1. P0–P3 (каркас, модели, загрузчик, схема) — до генерации контента.
2. Генерация контента идёт модулями строго по порядку: **М1 → М2 → М3 → М4 → М5 → М6 → М7 → М8**. В М3 боты работают с SQLite/PostgreSQL напрямую, к API платформы их подключаем в М4.
3. Параллельно с контентом — этапы P4–P10 платформы; P11 (деплой) — после готовности М8.
4. Первый урок для пилота: **M1-L01**, чтобы отладить формат фикстуры, валидатор и `qq`-качество, затем масштабировать.
