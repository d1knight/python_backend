"""Быстрая пакетная загрузка всех фикстур уроков: python manage.py load_all_lessons --publish."""
import json
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.courses.management.commands.load_lesson import Command as LoadLessonCommand


class Command(BaseCommand):
    help = "Загрузить все уроки (module_*/lesson_*.json) из каталога фикстур."

    def add_arguments(self, parser):
        parser.add_argument(
            "--fixtures-dir",
            default=str(Path(settings.BASE_DIR) / "content" / "fixtures"),
            help="Каталог с подкаталогами module_*/lesson_*.json",
        )
        parser.add_argument("--publish", action="store_true", help="Опубликовать уроки и их модули.")
        parser.add_argument("--verify", action="store_true", help="Проверить решения и стартовый код каждой задачи.")

    def handle(self, *args, **opts):
        root = Path(opts["fixtures_dir"])
        files = sorted(root.glob("module_*/lesson_*.json"))
        if not files:
            raise CommandError(f"Фикстуры module_*/lesson_*.json не найдены в {root}")

        loader = LoadLessonCommand()
        loader.stdout = self.stdout
        loaded = 0
        modules_seen = set()

        for path in files:
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as e:
                raise CommandError(f"Не удалось прочитать {path}: {e}")

            try:
                loader.check_shape(data)
                if opts["verify"]:
                    loader.verify_solutions(data["exercises"])
                with transaction.atomic():
                    lesson = loader.save(data, publish=opts["publish"])
            except ValidationError as e:
                raise CommandError(f"Ошибка валидации в {path.name}: " + "; ".join(e.messages))

            loaded += 1
            if lesson.module.is_published:
                modules_seen.add(lesson.module_id)

        self.stdout.write(
            self.style.SUCCESS(f"OK: загружено уроков: {loaded}, опубликовано модулей: {len(modules_seen)}")
        )
