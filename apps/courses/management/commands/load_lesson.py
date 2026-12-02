"""Загрузка урока из JSON-фикстуры: python manage.py load_lesson content/fixtures/module_01/lesson_01.json

Идемпотентно (upsert по slug урока), всё в одной транзакции. Перед записью проверяет:
  * ровно 8 задач (номера 1..8) и 10 вопросов (номера 1..10, по 4 варианта);
  * оба языка и отсутствие заглушек (full_clean моделей);
  * решение каждой задачи проходит её тесты, а стартовый код — НЕ проходит (--no-verify отключает).
"""
import json
from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.courses.models import EXERCISES_PER_LESSON, QUESTIONS_PER_LESSON, Lesson, Module
from apps.practice.models import Exercise
from apps.quizzes.models import OPTIONS, QuizQuestion
from apps.web.services import run_exercise


class Command(BaseCommand):
    help = "Загрузить урок (теория, 8 задач, 10 вопросов) из JSON-фикстуры."

    def add_arguments(self, parser):
        parser.add_argument("path")
        parser.add_argument("--publish", action="store_true", help="Опубликовать урок и его модуль.")
        parser.add_argument("--no-verify", action="store_true", help="Не запускать решения задач.")

    def handle(self, *args, **opts):
        path = Path(opts["path"])
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            raise CommandError(f"Не удалось прочитать {path}: {e}")

        try:
            self.check_shape(data)
            if not opts["no_verify"]:
                self.verify_solutions(data["exercises"])
            with transaction.atomic():
                lesson = self.save(data, publish=opts["publish"])
        except ValidationError as e:
            raise CommandError("Ошибка валидации: " + "; ".join(e.messages))

        c = lesson.completeness()
        self.stdout.write(self.style.SUCCESS(
            f"OK: {lesson.slug} — задач {c['exercises']}/{EXERCISES_PER_LESSON}, "
            f"вопросов {c['questions']}/{QUESTIONS_PER_LESSON}, опубликован: {lesson.is_published}"
        ))

    # ---- проверки формы ----
    def check_shape(self, data):
        for key in ("module_order", "lesson", "exercises", "questions"):
            if key not in data:
                raise CommandError(f"В фикстуре нет ключа «{key}».")
        ex_numbers = sorted(e.get("difficulty") for e in data["exercises"])
        if ex_numbers != list(range(1, EXERCISES_PER_LESSON + 1)):
            raise CommandError(f"Нужно ровно {EXERCISES_PER_LESSON} задач с номерами 1..8, получено: {ex_numbers}")
        q_numbers = sorted(q.get("number") for q in data["questions"])
        if q_numbers != list(range(1, QUESTIONS_PER_LESSON + 1)):
            raise CommandError(f"Нужно ровно {QUESTIONS_PER_LESSON} вопросов с номерами 1..10, получено: {q_numbers}")
        for q in data["questions"]:
            for lang in ("ru", "qq"):
                opts = q.get(f"options_{lang}")
                if not isinstance(opts, list) or len(opts) != OPTIONS:
                    raise CommandError(f"Вопрос {q['number']}: нужно ровно {OPTIONS} вариантов options_{lang}.")

    def verify_solutions(self, exercises):
        for e in exercises:
            n = e["difficulty"]
            good = run_exercise(e["solution_code"], e["test_code"], force=True)
            if not good["ok"]:
                raise CommandError(f"Задача {n}: решение не проходит тесты.\n{good.get('output', '')}")
            bare = run_exercise(e.get("starter_code", ""), e["test_code"], force=True)
            if bare["ok"]:
                raise CommandError(f"Задача {n}: стартовый код уже проходит тесты (задача решена «из коробки»).")
            self.stdout.write(f"  задача {n}: решение ✓, стартовый код ✗ (как и должно быть)")

    # ---- запись ----
    def save(self, data, publish):
        try:
            module = Module.objects.get(order=data["module_order"])
        except Module.DoesNotExist:
            raise CommandError(f"Модуль №{data['module_order']} не найден (миграция 0002_seed_modules).")

        lesson_data = dict(data["lesson"])
        slug = lesson_data.pop("slug")
        lesson, _ = Lesson.objects.get_or_create(
            slug=slug, defaults={**lesson_data, "module": module, "is_published": False}
        )
        for field, value in lesson_data.items():
            setattr(lesson, field, value)
        lesson.module = module
        lesson.is_published = False  # публикуем только после проверки комплектности
        lesson.full_clean()
        lesson.save()

        keep = []
        for e in data["exercises"]:
            obj, _ = Exercise.objects.update_or_create(lesson=lesson, difficulty=e["difficulty"], defaults={
                k: v for k, v in e.items() if k != "difficulty"
            })
            obj.full_clean()
            keep.append(obj.pk)
        lesson.exercises.exclude(pk__in=keep).delete()

        keep = []
        for q in data["questions"]:
            fields = {k: v for k, v in q.items() if not k.startswith("options_") and k != "number"}
            for lang in ("ru", "qq"):
                for i, text in enumerate(q[f"options_{lang}"], start=1):
                    fields[f"option_{i}_{lang}"] = text
            obj, _ = QuizQuestion.objects.update_or_create(lesson=lesson, number=q["number"], defaults=fields)
            obj.full_clean()
            keep.append(obj.pk)
        lesson.questions.exclude(pk__in=keep).delete()

        if publish:
            lesson.is_published = True
            lesson.full_clean()
            lesson.save(update_fields=["is_published"])
            if not module.is_published:
                module.is_published = True
                module.save(update_fields=["is_published"])
        return lesson
