import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from apps.courses.models import Lesson, Module
from apps.practice.models import Exercise
from apps.quizzes.models import PASS_THRESHOLD, QuizAttempt, QuizQuestion

pytestmark = pytest.mark.django_db


def make_lesson(exercises=8, questions=10, slug="m1-l01"):
    module, _ = Module.objects.get_or_create(
        order=1,
        defaults=dict(slug="python-base", title_ru="Python", title_qq="Python", description_ru="d", description_qq="d"),
    )
    lesson = Lesson.objects.create(
        module=module, order=int(slug[-2:]), slug=slug, title_ru="Урок", title_qq="Sabaq",
        analogy_ru="a", analogy_qq="a", diagram="[x]", theory_ru="t", theory_qq="t",
        code_example_ru="print(1)", code_example_qq="print(1)", code_walkthrough_ru="w", code_walkthrough_qq="w",
        common_mistakes_ru="m", common_mistakes_qq="m",
    )
    for n in range(1, exercises + 1):
        Exercise.objects.create(
            lesson=lesson, difficulty=n, statement_ru="s", statement_qq="s", hint_ru="h", hint_qq="h",
            test_code="assert True", solution_code="x = 1", solution_explanation_ru="e", solution_explanation_qq="e",
        )
    for n in range(1, questions + 1):
        QuizQuestion.objects.create(
            lesson=lesson, number=n, text_ru=f"q{n}", text_qq=f"q{n}",
            option_1_ru="a1", option_1_qq="a1", option_2_ru="a2", option_2_qq="a2",
            option_3_ru="a3", option_3_qq="a3", option_4_ru="a4", option_4_qq="a4",
            correct_option=(n % 4) + 1, explanation_ru="e", explanation_qq="e",
        )
    return lesson


@pytest.fixture
def user():
    return get_user_model().objects.create_user("student", password="x")


def correct_answers(attempt, wrong=0):
    """Ответы по показанным индексам; `wrong` последних вопросов — неверные."""
    answers = {}
    by_id = {q.id: q for q in attempt.lesson.questions.all()}
    for i, qid in enumerate(attempt.layout["questions"]):
        order = attempt.layout["options"][str(qid)]
        right_shown = order.index(by_id[qid].correct_option - 1)
        answers[qid] = right_shown if i < len(attempt.layout["questions"]) - wrong else (right_shown + 1) % 4
    return answers


def test_lesson_completeness_and_publish_guard():
    lesson = make_lesson(exercises=7)
    assert lesson.completeness() == {"exercises": 7, "questions": 10, "complete": False}
    lesson.is_published = True
    with pytest.raises(ValidationError):
        lesson.full_clean()
    Exercise.objects.create(
        lesson=lesson, difficulty=8, statement_ru="s", statement_qq="s", hint_ru="h", hint_qq="h",
        test_code="assert True", solution_code="x = 1", solution_explanation_ru="e", solution_explanation_qq="e",
    )
    lesson.full_clean()


def test_bilingual_and_placeholder_validation():
    lesson = make_lesson()
    lesson.title_qq = ""
    with pytest.raises(ValidationError) as e:
        lesson.full_clean()
    assert "title_qq" in e.value.message_dict
    lesson.title_qq = "TODO later"
    with pytest.raises(ValidationError):
        lesson.full_clean()


def test_exercise_db_constraints():
    lesson = make_lesson()
    with pytest.raises(IntegrityError), transaction.atomic():
        Exercise.objects.create(lesson=lesson, difficulty=1, test_code="x", solution_code="x")
    with pytest.raises(IntegrityError), transaction.atomic():
        Exercise.objects.filter(difficulty=2).update(difficulty=9)
    levels = [e.level for e in lesson.exercises.all()]
    assert levels == ["warmup"] * 2 + ["base"] * 3 + ["applied"] * 2 + ["logic"]


def test_pass_at_threshold(user):
    lesson = make_lesson()
    attempt = QuizAttempt.start(user, lesson)
    assert attempt.attempt_number == 1 and attempt.seed == 0
    attempt.submit(correct_answers(attempt, wrong=10 - PASS_THRESHOLD))
    assert attempt.score == 8 and attempt.passed


def test_fail_below_threshold_and_retake_is_shuffled(user):
    lesson = make_lesson()
    first = QuizAttempt.start(user, lesson)
    assert QuizAttempt.start(user, lesson).pk == first.pk  # незавершённая переиспользуется
    first.submit(correct_answers(first, wrong=3))
    assert first.score == 7 and not first.passed

    second = QuizAttempt.start(user, lesson)
    assert second.pk != first.pk and second.attempt_number == 2 and second.seed != 0
    assert sorted(second.layout["questions"]) == sorted(first.layout["questions"])
    assert second.layout != first.layout  # вопросы и/или варианты перемешаны
    # рендер не раскрывает верный ответ и содержит те же варианты в другом порядке
    shown = second.render("qq")
    assert len(shown) == 10 and all(len(q["options"]) == 4 for q in shown)
    assert all("correct" not in str(q).lower() for q in shown)

    second.submit(correct_answers(second))
    assert second.score == 10 and second.passed
    rows = second.review("ru")
    assert all(r["is_correct"] for r in rows)


def test_layout_is_deterministic_per_seed():
    ids = list(range(1, 11))
    assert QuizAttempt.build_layout(ids, 42) == QuizAttempt.build_layout(ids, 42)
    assert QuizAttempt.build_layout(ids, 42) != QuizAttempt.build_layout(ids, 43)
    assert QuizAttempt.build_layout(ids, 0)["questions"] == ids


def test_unanswered_counts_wrong_and_double_submit_rejected(user):
    lesson = make_lesson()
    attempt = QuizAttempt.start(user, lesson)
    attempt.submit({})
    assert attempt.score == 0 and not attempt.passed
    with pytest.raises(ValidationError):
        attempt.submit({})


def test_cannot_start_quiz_for_incomplete_lesson(user):
    lesson = make_lesson(questions=9)
    with pytest.raises(ValidationError):
        QuizAttempt.start(user, lesson)
