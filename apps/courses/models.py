from django.core.exceptions import ValidationError
from django.db import models

from apps.core.models import BilingualModel

EXERCISES_PER_LESSON = 8
QUESTIONS_PER_LESSON = 10


class Module(BilingualModel):
    order = models.PositiveSmallIntegerField("Порядок", unique=True)
    slug = models.SlugField("Слаг", unique=True)
    title_ru = models.CharField("Название (RU)", max_length=200)
    title_qq = models.CharField("Название (QQ)", max_length=200)
    description_ru = models.TextField("Описание (RU)")
    description_qq = models.TextField("Описание (QQ)")
    is_published = models.BooleanField("Опубликован", default=False)

    bilingual_fields = ("title", "description")

    class Meta:
        ordering = ["order"]
        verbose_name = "Модуль"
        verbose_name_plural = "Модули"

    def __str__(self):
        return f"М{self.order}. {self.title_ru}"


class Lesson(BilingualModel):
    class DiagramFormat(models.TextChoices):
        ASCII = "ascii", "ASCII"
        MERMAID = "mermaid", "Mermaid"
        SVG = "svg", "SVG (рисунок)"

    module = models.ForeignKey(Module, on_delete=models.CASCADE, related_name="lessons", verbose_name="Модуль")
    order = models.PositiveSmallIntegerField("Номер в модуле")
    slug = models.SlugField("Слаг (напр. m1-l01)", unique=True)
    title_ru = models.CharField("Название (RU)", max_length=200)
    title_qq = models.CharField("Название (QQ)", max_length=200)

    analogy_ru = models.TextField("Бытовая аналогия (RU)")
    analogy_qq = models.TextField("Бытовая аналогия (QQ)")

    diagram = models.TextField("Схема / диаграмма")
    diagram_format = models.CharField(
        "Формат схемы", max_length=10, choices=DiagramFormat.choices, default=DiagramFormat.ASCII
    )

    theory_ru = models.TextField("Теория (RU, Markdown)")
    theory_qq = models.TextField("Теория (QQ, Markdown)")

    # Код один и тот же по логике, но строки, комментарии и docstring — на языке урока.
    code_example_ru = models.TextField("Пример кода (RU)")
    code_example_qq = models.TextField("Пример кода (QQ)")
    code_walkthrough_ru = models.TextField("Построчный разбор кода (RU)")
    code_walkthrough_qq = models.TextField("Построчный разбор кода (QQ)")

    common_mistakes_ru = models.TextField("Типичные ошибки (RU)")
    common_mistakes_qq = models.TextField("Типичные ошибки (QQ)")

    is_published = models.BooleanField("Опубликован", default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    bilingual_fields = ("title", "analogy", "theory", "code_example", "code_walkthrough", "common_mistakes")

    class Meta:
        ordering = ["module__order", "order"]
        verbose_name = "Урок"
        verbose_name_plural = "Уроки"
        constraints = [
            models.UniqueConstraint(fields=["module", "order"], name="uniq_lesson_order_in_module"),
        ]

    def __str__(self):
        return f"{self.slug.upper()} — {self.title_ru}"

    def completeness(self) -> dict:
        """Готовность урока по правилам SPEC.md: ровно 8 задач и 10 вопросов."""
        if not self.pk:
            return {"exercises": 0, "questions": 0, "complete": False}
        exercises = self.exercises.count()
        questions = self.questions.count()
        return {
            "exercises": exercises,
            "questions": questions,
            "complete": exercises == EXERCISES_PER_LESSON and questions == QUESTIONS_PER_LESSON,
        }

    def clean(self):
        super().clean()
        if self.is_published and not self.completeness()["complete"]:
            raise ValidationError(
                f"Нельзя опубликовать: нужно ровно {EXERCISES_PER_LESSON} задач и "
                f"{QUESTIONS_PER_LESSON} вопросов теста."
            )
