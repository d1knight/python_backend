    # Project: Bilingual Python EdTech Platform (0 to Senior Backend)

    ## Tech Stack
    - Backend: Django 5 + Django REST Framework (или FastAPI)
    - Database: PostgreSQL + Redis (кэш, сессии, Celery)
    - Containerization: Docker, Docker Compose, Nginx
    - Languages: Russian (`ru`) & Karakalpak Latin (`qq`)

    ## Core Rules (ЖЕСТКИЕ ПРАВИЛА)
    1. **Двуязычность (RU + QQ):** Весь контент и UI должны иметь два поля/перевода: `ru` (русский) и `qq` (каракалпакский на современной латинице, живой понятный язык, IT-термины в скобках или оригинале с пояснением).
    2. **Педагогика ("На человеческом языке"):** Каждая тема содержит: бытовую аналогию, текстовую схему/диаграмму (ASCII/Mermaid), построчный разбор кода и блок "Типичные ошибки".
    3. **Практика (7-8 задач на урок):** В каждом уроке строго 8 задач по нарастающей сложности (1-2 разминка, 3-5 база, 6-7 прикладной кейс, 8 задача на логику без высшей математики). У каждой задачи есть `hint` (подсказка) и `solution` (решение).
    4. **Тесты (10 вопросов + Пересдача):** В каждом уроке строго 10 вопросов (4 варианта ответа + подробное объяснение `explanation_ru`/`explanation_qq`). Порог прохождения — 8/10 (80%). Если меньше — тест не зачтен, вопросы и ответы перемешиваются для пересдачи (Retake).
    5. **ЗАПРЕТ НА СОКРАЩЕНИЯ:** Никогда не пиши `# TODO`, `...остальные задачи по аналогии` или `// заполнить позже`. Всегда генерируй все 8 задач и все 10 вопросов целиком!

    ## Course Roadmap (8 Modules)
    1. Python Base (С нуля до ООП)
    2. SQL & PostgreSQL
    3. Telegram Bots (Aiogram 3, FSM, Middlewares, БД)
    4. Django & DRF (ORM, Serializers, JWT, select/prefetch_related)
    5. FastAPI & Async SQLAlchemy 2.0
    6. Redis & Celery / Celery Beat
    7. Senior Architecture, Pytest, Highload
    8. Linux, Docker, Docker Compose, Nginx, SSL, CI/CD Deploy
