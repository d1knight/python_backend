from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from apps.core.models import BilingualModel
from apps.courses.models import EXERCISES_PER_LESSON, Lesson


class Exercise(BilingualModel):
    """Задача урока. `difficulty` 1..8 одновременно её номер в уроке.

    1-2 разминка, 3-5 база, 6-7 прикладной кейс, 8 логика.
    """

    class Level(models.TextChoices):
        WARMUP = "warmup", "Разминка"
        BASE = "base", "База"
        APPLIED = "applied", "Прикладной кейс"
        LOGIC = "logic", "Логика"

    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name="exercises", verbose_name="Урок")
    difficulty = models.PositiveSmallIntegerField("Сложность / номер (1-8)")

    statement_ru = models.TextField("Условие (RU)")
    statement_qq = models.TextField("Условие (QQ)")
    hint_ru = models.TextField("Подсказка (RU)")
    hint_qq = models.TextField("Подсказка (QQ)")

    starter_code = models.TextField("Стартовый код", blank=True)
    test_code = models.TextField(
        "Проверочные тесты (Python, assert-ы)",
        help_text="Выполняются после кода ученика в песочнице; любое исключение = задача не решена.",
    )
    solution_code = models.TextField("Решение (код)")
    solution_explanation_ru = models.TextField("Разбор решения (RU)")
    solution_explanation_qq = models.TextField("Разбор решения (QQ)")

    bilingual_fields = ("statement", "hint", "solution_explanation")

    class Meta:
        ordering = ["lesson", "difficulty"]
        verbose_name = "Задача"
        verbose_name_plural = "Задачи"
        constraints = [
            models.UniqueConstraint(fields=["lesson", "difficulty"], name="uniq_exercise_number_in_lesson"),
            models.CheckConstraint(
                condition=models.Q(difficulty__gte=1, difficulty__lte=EXERCISES_PER_LESSON),
                name="exercise_difficulty_1_8",
            ),
        ]

    @property
    def level(self) -> str:
        if self.difficulty <= 2:
            return self.Level.WARMUP
        if self.difficulty <= 5:
            return self.Level.BASE
        if self.difficulty <= 7:
            return self.Level.APPLIED
        return self.Level.LOGIC

    def clean(self):
        super().clean()
        for field in ("test_code", "solution_code"):
            value = getattr(self, field) or ""
            if not value.strip():
                raise ValidationError({field: "Обязательное поле."})
            if "TODO" in value:
                raise ValidationError({field: "Запрещены заглушки (TODO)."})

    def __str__(self):
        return f"{self.lesson.slug} · задача {self.difficulty}"


class ExerciseProgress(models.Model):
    """Прогресс ученика по задаче: последний код, попытки, решена ли, смотрел ли решение."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="exercise_progress")
    exercise = models.ForeignKey(Exercise, on_delete=models.CASCADE, related_name="progress")
    code = models.TextField("Последний код", blank=True)
    attempts = models.PositiveIntegerField("Проверок", default=0)
    solved = models.BooleanField("Решена", default=False)
    hint_viewed = models.BooleanField("Подсказка открыта", default=False)
    solution_viewed = models.BooleanField("Решение открыто", default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Прогресс по задаче"
        verbose_name_plural = "Прогресс по задачам"
        constraints = [
            models.UniqueConstraint(fields=["user", "exercise"], name="uniq_progress_user_exercise"),
        ]

    def __str__(self):
        return f"{self.user} · {self.exercise} · {'✓' if self.solved else '…'}"
