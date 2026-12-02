from django.db import migrations

# (order, slug, title_ru, title_qq, description_ru, description_qq)
MODULES = [
    (1, "python-base", "Python Base (с нуля до ООП)", "Python tiykarları (nolden OOPǵa shekem)",
     "Переменные, циклы, функции, коллекции, исключения и объектно-ориентированное программирование.",
     "Ózgeriwshiler, cikller, funkciyalar, kollekciyalar, qátelikler hám obyektke baǵdarlanǵan baǵdarlamalastırıw."),
    (2, "sql-postgresql", "SQL и PostgreSQL", "SQL hám PostgreSQL",
     "Проектирование таблиц, запросы, JOIN, индексы, транзакции и работа с базой из Python.",
     "Kestelerdi joybarlaw, sorawlar, JOIN, indeksler, tranzakciyalar hám Python arqalı maǵlıwmatlar bazası menen islew."),
    (3, "telegram-bots", "Telegram-боты (Aiogram 3, FSM, Middlewares, БД)",
     "Telegram botlar (Aiogram 3, FSM, Middlewares, maǵlıwmatlar bazası)",
     "Создание ботов: хендлеры, клавиатуры, машина состояний, middlewares и хранение данных.",
     "Botlar jaratıw: handlerler, klaviaturalar, jaǵday avtomatı (FSM), middlewares hám maǵlıwmatlardı saqlaw."),
    (4, "django-drf", "Django и DRF", "Django hám DRF",
     "ORM, сериализаторы, JWT, права доступа, select_related / prefetch_related и тестирование API.",
     "ORM, serializatorlar, JWT, ruxsatlar, select_related / prefetch_related hám API di testlew."),
    (5, "fastapi-sqlalchemy", "FastAPI и асинхронный SQLAlchemy 2.0", "FastAPI hám asinxron SQLAlchemy 2.0",
     "Асинхронные API, Pydantic v2, зависимости, миграции Alembic и слоистая архитектура.",
     "Asinxron API, Pydantic v2, baylanıslar (Depends), Alembic migraciyaları hám qatlamlı arxitektura."),
    (6, "redis-celery", "Redis и Celery / Celery Beat", "Redis hám Celery / Celery Beat",
     "Кэширование, очереди задач, повторные попытки, периодические задачи по расписанию.",
     "Keshlew, tapsırmalar nawbeti, qayta urınıwlar hám kestege say dawamlı islenetuǵın tapsırmalar."),
    (7, "senior-architecture", "Senior: архитектура, Pytest, Highload", "Senior dárejesi: arxitektura, Pytest, Highload",
     "Чистый код, паттерны, тестирование, профилирование, масштабирование и безопасность.",
     "Taza kod, úlgiler (patternler), testlew, profillaw, masshtablaw hám qáwipsizlik."),
    (8, "linux-docker-deploy", "Linux, Docker, Nginx, SSL, CI/CD", "Linux, Docker, Nginx, SSL, CI/CD",
     "Развёртывание на сервере: Docker Compose, Nginx, HTTPS-сертификаты и автоматический деплой.",
     "Serverde ornatıw: Docker Compose, Nginx, HTTPS sertifikatları hám avtomat deploy."),
]


def seed(apps, schema_editor):
    Module = apps.get_model("courses", "Module")
    for order, slug, t_ru, t_qq, d_ru, d_qq in MODULES:
        Module.objects.update_or_create(
            order=order,
            defaults=dict(slug=slug, title_ru=t_ru, title_qq=t_qq, description_ru=d_ru, description_qq=d_qq),
        )


class Migration(migrations.Migration):
    dependencies = [("courses", "0001_initial")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
