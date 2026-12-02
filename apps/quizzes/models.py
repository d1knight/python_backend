import random

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction
from django.utils import timezone

from apps.core.models import BilingualModel
from apps.courses.models import QUESTIONS_PER_LESSON, Lesson

PASS_THRESHOLD = 8  # >= 8/10 (80%)
OPTIONS = 4


class QuizQuestion(BilingualModel):
    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name="questions", verbose_name="Урок")
    number = models.PositiveSmallIntegerField("Номер (1-10)")
    text_ru = models.TextField("Вопрос (RU)")
    text_qq = models.TextField("Вопрос (QQ)")

    option_1_ru = models.CharField("Вариант 1 (RU)", max_length=500)
    option_1_qq = models.CharField("Вариант 1 (QQ)", max_length=500)
    option_2_ru = models.CharField("Вариант 2 (RU)", max_length=500)
    option_2_qq = models.CharField("Вариант 2 (QQ)", max_length=500)
    option_3_ru = models.CharField("Вариант 3 (RU)", max_length=500)
    option_3_qq = models.CharField("Вариант 3 (QQ)", max_length=500)
    option_4_ru = models.CharField("Вариант 4 (RU)", max_length=500)
    option_4_qq = models.CharField("Вариант 4 (QQ)", max_length=500)

    correct_option = models.PositiveSmallIntegerField(
        "Верный вариант (1-4)", validators=[MinValueValidator(1), MaxValueValidator(OPTIONS)]
    )
    explanation_ru = models.TextField("Объяснение (RU)")
    explanation_qq = models.TextField("Объяснение (QQ)")

    bilingual_fields = ("text", "option_1", "option_2", "option_3", "option_4", "explanation")

    class Meta:
        ordering = ["lesson", "number"]
        verbose_name = "Вопрос теста"
        verbose_name_plural = "Вопросы теста"
        constraints = [
            models.UniqueConstraint(fields=["lesson", "number"], name="uniq_question_number_in_lesson"),
            models.CheckConstraint(
                condition=models.Q(number__gte=1, number__lte=QUESTIONS_PER_LESSON),
                name="question_number_1_10",
            ),
            models.CheckConstraint(
                condition=models.Q(correct_option__gte=1, correct_option__lte=OPTIONS),
                name="question_correct_option_1_4",
            ),
        ]

    def options(self, lang: str = "ru") -> list[str]:
        """Варианты в исходном порядке (индекс 0 = вариант 1)."""
        return [self.tr(f"option_{i}", lang) for i in range(1, OPTIONS + 1)]

    def __str__(self):
        return f"{self.lesson.slug} · вопрос {self.number}"


class QuizAttempt(models.Model):
    """Одна попытка теста.

    Пересдача: первая попытка идёт в исходном порядке, каждая следующая — с новым
    `seed`, которым детерминированно перемешиваются и вопросы, и варианты ответов.
    Порог зачёта: score >= PASS_THRESHOLD из 10.
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="quiz_attempts", verbose_name="Ученик"
    )
    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name="attempts", verbose_name="Урок")
    attempt_number = models.PositiveIntegerField("Номер попытки", default=1)
    seed = models.PositiveIntegerField("Seed перемешивания (0 = исходный порядок)", default=0)
    # {"questions": [id, ...], "options": {"<id>": [исходный_индекс, ...]}} — что видел ученик
    layout = models.JSONField("Порядок показа", default=dict)
    answers = models.JSONField("Ответы ученика", default=dict, blank=True)  # {"<qid>": показанный_индекс 0..3}
    score = models.PositiveSmallIntegerField("Баллы", default=0)
    total = models.PositiveSmallIntegerField("Всего вопросов", default=QUESTIONS_PER_LESSON)
    passed = models.BooleanField("Зачтён", default=False)
    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField("Завершён", null=True, blank=True)

    class Meta:
        ordering = ["-started_at"]
        verbose_name = "Попытка теста"
        verbose_name_plural = "Попытки тестов"
        constraints = [
            models.UniqueConstraint(fields=["user", "lesson", "attempt_number"], name="uniq_attempt_number"),
        ]

    def __str__(self):
        status = "зачёт" if self.passed else ("не зачтён" if self.finished_at else "в процессе")
        return f"{self.user} · {self.lesson.slug} · #{self.attempt_number} ({status})"

    @property
    def is_finished(self) -> bool:
        return self.finished_at is not None

    @classmethod
    def start(cls, user, lesson: Lesson) -> "QuizAttempt":
        """Вернуть незавершённую попытку или создать новую (пересдачу с перемешиванием)."""
        with transaction.atomic():
            open_attempt = cls.objects.filter(user=user, lesson=lesson, finished_at__isnull=True).first()
            if open_attempt:
                return open_attempt
            questions = list(lesson.questions.order_by("number"))
            if len(questions) != QUESTIONS_PER_LESSON:
                raise ValidationError(f"В тесте урока должно быть ровно {QUESTIONS_PER_LESSON} вопросов.")
            number = cls.objects.filter(user=user, lesson=lesson).count() + 1
            seed = 0 if number == 1 else random.SystemRandom().randrange(1, 2**31)
            return cls.objects.create(
                user=user,
                lesson=lesson,
                attempt_number=number,
                seed=seed,
                total=len(questions),
                layout=cls.build_layout([q.id for q in questions], seed),
            )

    @staticmethod
    def build_layout(question_ids: list[int], seed: int) -> dict:
        order = list(question_ids)
        options = {str(qid): list(range(OPTIONS)) for qid in order}
        if seed:  # seed=0 — исходный порядок (первая попытка)
            rng = random.Random(seed)
            rng.shuffle(order)
            for qid in order:
                rng.shuffle(options[str(qid)])
        return {"questions": order, "options": options}

    def answer(self, question_id: int, shown_index: int) -> dict:
        """Ответ на один вопрос (нельзя изменить). Возвращает разбор этого вопроса.

        Когда отвечены все вопросы, попытка завершается автоматически.
        """
        if self.is_finished:
            raise ValidationError("Попытка уже завершена.")
        if question_id not in self.layout["questions"]:
            raise ValidationError("Вопрос не относится к этой попытке.")
        if isinstance(shown_index, bool) or not isinstance(shown_index, int) or not 0 <= shown_index < OPTIONS:
            raise ValidationError("Некорректный вариант ответа.")
        key = str(question_id)
        if key in self.answers:
            raise ValidationError("На этот вопрос уже отвечено.")
        self.answers[key] = shown_index
        if len(self.answers) == len(self.layout["questions"]):
            self.finish()
        else:
            self.save(update_fields=["answers"])
        return self.review_one(question_id)

    def finish(self) -> None:
        by_id = {q.id: q for q in self.lesson.questions.all()}
        self.score = sum(
            1
            for qid in self.layout["questions"]
            if str(qid) in self.answers
            and self.layout["options"][str(qid)][self.answers[str(qid)]] + 1 == by_id[qid].correct_option
        )
        self.passed = self.score >= PASS_THRESHOLD
        self.finished_at = timezone.now()
        self.save(update_fields=["answers", "score", "passed", "finished_at"])

    def review_one(self, question_id: int) -> dict:
        """Разбор вопроса на обоих языках; индексы — в порядке показа ученику."""
        q = self.lesson.questions.get(pk=question_id)
        order = self.layout["options"][str(question_id)]
        shown = self.answers.get(str(question_id))
        return {
            "id": question_id,
            "your": shown,
            "correct": order.index(q.correct_option - 1),
            "is_correct": shown is not None and order[shown] + 1 == q.correct_option,
            "explanation": {"ru": q.explanation_ru, "qq": q.explanation_qq},
        }

    def render(self, lang: str = "ru") -> list[dict]:
        """Вопросы так, как их видит ученик (без правильных ответов)."""
        by_id = {q.id: q for q in self.lesson.questions.all()}
        result = []
        for qid in self.layout["questions"]:
            q = by_id[qid]
            original = q.options(lang)
            result.append(
                {
                    "id": q.id,
                    "text": q.tr("text", lang),
                    "options": [original[i] for i in self.layout["options"][str(qid)]],
                }
            )
        return result

    def submit(self, answers: dict) -> "QuizAttempt":
        """`answers`: {question_id: индекс показанного варианта 0..3}. Неотвеченный = неверно."""
        if self.is_finished:
            raise ValidationError("Попытка уже завершена.")
        by_id = {q.id: q for q in self.lesson.questions.all()}
        normalized = {}
        score = 0
        for qid in self.layout["questions"]:
            shown = answers.get(qid, answers.get(str(qid)))
            if shown is None:
                continue
            if not isinstance(shown, int) or isinstance(shown, bool) or not 0 <= shown < OPTIONS:
                raise ValidationError(f"Некорректный ответ на вопрос {qid}.")
            normalized[str(qid)] = shown
            original_idx = self.layout["options"][str(qid)][shown]
            if original_idx + 1 == by_id[qid].correct_option:
                score += 1
        self.answers = normalized
        self.score = score
        self.passed = score >= PASS_THRESHOLD
        self.finished_at = timezone.now()
        self.save(update_fields=["answers", "score", "passed", "finished_at"])
        return self

    def review(self, lang: str = "ru") -> list[dict]:
        """Разбор после завершения: ответ ученика, верный ответ и объяснение."""
        if not self.is_finished:
            raise ValidationError("Разбор доступен после завершения попытки.")
        by_id = {q.id: q for q in self.lesson.questions.all()}
        rows = []
        for qid in self.layout["questions"]:
            q = by_id[qid]
            order = self.layout["options"][str(qid)]
            shown = self.answers.get(str(qid))
            rows.append(
                {
                    "id": qid,
                    "text": q.tr("text", lang),
                    "your_answer": None if shown is None else q.options(lang)[order[shown]],
                    "correct_answer": q.options(lang)[q.correct_option - 1],
                    "is_correct": shown is not None and order[shown] + 1 == q.correct_option,
                    "explanation": q.tr("explanation", lang),
                }
            )
        return rows
