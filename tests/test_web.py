import json

import pytest
from django.contrib.auth import get_user_model
from django.test import override_settings

from apps.courses.models import Module
from apps.practice.models import Exercise, ExerciseProgress
from apps.quizzes.models import QuizAttempt
from tests.test_content_models import make_lesson

pytestmark = pytest.mark.django_db


@pytest.fixture
def lesson():
    # модуль 1 уже засеян миграцией; make_lesson использует get_or_create(order=1)
    lesson = make_lesson()
    lesson.is_published = True
    lesson.theory_ru = "Текст\n\n```python\nprint('привет')\n```"
    lesson.theory_qq = "Tekst"
    lesson.save()
    Module.objects.filter(order=1).update(is_published=True)
    return lesson


@pytest.fixture
def logged(client):
    user = get_user_model().objects.create_user("stud", password="pw12345!x")
    client.force_login(user)
    return user


def post_json(client, url, data=None):
    return client.post(url, data=json.dumps(data or {}), content_type="application/json")


def test_eight_modules_seeded():
    assert Module.objects.count() == 8
    assert all(m.title_ru and m.title_qq and m.description_qq for m in Module.objects.all())


def test_home_lists_all_modules_and_progress(client, lesson, logged):
    html = client.get("/").content.decode()
    assert html.count('class="card card--') == 8
    assert "0/1" in html  # уроков пройдено 0 из 1
    attempt = QuizAttempt.start(logged, lesson)
    attempt.submit({q: 0 for q in []})  # завершаем с 0 баллов — не зачёт
    assert "0/1" in client.get("/").content.decode()


def test_language_markup_and_cookie(client, lesson):
    html = client.get("/").content.decode()
    assert 'data-lang="ru"' in html and 'data-set-lang="qq"' in html
    client.cookies["lang"] = "qq"
    assert 'data-lang="qq"' in client.get("/").content.decode()
    page = client.get(f"/lesson/{lesson.slug}/").content.decode()
    assert 'data-l="ru"' in page and 'data-l="qq"' in page  # обе версии в DOM


def test_lesson_page_renders_markdown_and_blocks(client, lesson):
    html = client.get(f"/lesson/{lesson.slug}/").content.decode()
    assert "codehilite" in html  # подсветка кода
    assert 'class="diagram"' in html  # ASCII-схема
    assert "callout--analogy" in html and "callout--warn" in html
    assert html.count('data-tab="') == 8 and html.count('role="tabpanel"') == 8
    assert 'id="quiz"' in html


def test_unpublished_lesson_hidden_for_students(client, lesson):
    lesson.is_published = False
    lesson.save()
    assert client.get(f"/lesson/{lesson.slug}/").status_code == 404


def test_api_requires_login(client, lesson):
    assert post_json(client, f"/api/lesson/{lesson.slug}/quiz/start/").status_code == 401
    ex = lesson.exercises.first()
    assert post_json(client, f"/api/exercise/{ex.id}/hint/").status_code == 401


def test_hint_and_solution(client, lesson, logged):
    ex = lesson.exercises.get(difficulty=1)
    assert post_json(client, f"/api/exercise/{ex.id}/hint/").json()["hint"] == {"ru": "h", "qq": "h"}
    sol = post_json(client, f"/api/exercise/{ex.id}/solution/").json()
    assert "codehilite" in sol["code_html"]
    p = ExerciseProgress.objects.get(user=logged, exercise=ex)
    assert p.hint_viewed and p.solution_viewed and not p.solved


@override_settings(CODE_EXEC_ENABLED=True)
def test_check_marks_solved_only_on_pass(client, lesson, logged):
    ex = lesson.exercises.get(difficulty=1)
    Exercise.objects.filter(pk=ex.pk).update(test_code="assert x == 1")
    bad = post_json(client, f"/api/exercise/{ex.id}/check/", {"code": "x = 2"}).json()
    assert bad["ok"] is False and "AssertionError" in bad["output"] and not bad["solved"]
    good = post_json(client, f"/api/exercise/{ex.id}/check/", {"code": "x = 1"}).json()
    assert good["ok"] is True and good["solved"] is True
    assert ExerciseProgress.objects.get(user=logged, exercise=ex).attempts == 2


@override_settings(CODE_EXEC_ENABLED=True)
def test_check_infinite_loop_times_out(client, lesson, logged, monkeypatch):
    from apps.web import services

    monkeypatch.setattr(services, "TIMEOUT_SECONDS", 1)
    ex = lesson.exercises.get(difficulty=1)
    data = post_json(client, f"/api/exercise/{ex.id}/check/", {"code": "while True: pass"}).json()
    assert data["timeout"] is True and data["ok"] is False


def test_runner_keeps_cyrillic_output_on_failure():
    # -I в раннере игнорирует PYTHONIOENCODING; на Windows вывод шёл в cp1251 и раннер падал
    from apps.web.services import run_exercise

    res = run_exercise('print("привет, Qaraqalpaqstan")', 'assert x == "молоко"', force=True)
    assert res["ok"] is False
    assert "привет, Qaraqalpaqstan" in res["output"] and "молоко" in res["output"]


@override_settings(CODE_EXEC_ENABLED=False)
def test_check_disabled(client, lesson, logged):
    ex = lesson.exercises.get(difficulty=1)
    assert post_json(client, f"/api/exercise/{ex.id}/check/", {"code": "x=1"}).json()["disabled"] is True


def answer_all(client, state, wrong):
    """Отвечает на все вопросы; `wrong` вопросов — неверно. Возвращает последний ответ API."""
    by_id = {q.id: q for q in QuizAttempt.objects.get(pk=state["attempt_id"]).lesson.questions.all()}
    attempt = QuizAttempt.objects.get(pk=state["attempt_id"])
    last = None
    for i, q in enumerate(state["questions"]):
        order = attempt.layout["options"][str(q["id"])]
        right = order.index(by_id[q["id"]].correct_option - 1)
        pick = right if i >= wrong else (right + 1) % 4
        last = post_json(client, f"/api/quiz/{state['attempt_id']}/answer/", {"question_id": q["id"], "option": pick}).json()
        assert last["review"]["is_correct"] == (i >= wrong)
        assert last["review"]["explanation"] == {"ru": "e", "qq": "e"}
    return last


def test_quiz_fail_then_retake_shuffled_then_pass(client, lesson, logged):
    state = post_json(client, f"/api/lesson/{lesson.slug}/quiz/start/").json()
    assert len(state["questions"]) == 10 and state["attempt_number"] == 1
    assert all(len(q["options"]) == 4 and "correct" not in q for q in state["questions"])

    last = answer_all(client, state, wrong=3)
    assert last["finished"] and last["score"] == 7 and last["passed"] is False

    retake = post_json(client, f"/api/lesson/{lesson.slug}/quiz/start/").json()
    assert retake["attempt_number"] == 2 and retake["attempt_id"] != state["attempt_id"]
    first_layout = QuizAttempt.objects.get(pk=state["attempt_id"]).layout
    assert QuizAttempt.objects.get(pk=retake["attempt_id"]).layout != first_layout

    last = answer_all(client, retake, wrong=2)
    assert last["score"] == 8 and last["passed"] is True
    assert "1/1" in client.get("/").content.decode()  # прогресс на главной вырос


def test_quiz_answer_is_locked_and_resumable(client, lesson, logged):
    state = post_json(client, f"/api/lesson/{lesson.slug}/quiz/start/").json()
    q = state["questions"][0]
    url = f"/api/quiz/{state['attempt_id']}/answer/"
    assert post_json(client, url, {"question_id": q["id"], "option": 1}).status_code == 200
    assert post_json(client, url, {"question_id": q["id"], "option": 2}).status_code == 400  # нельзя менять
    assert post_json(client, url, {"question_id": q["id"] + 9999, "option": 0}).status_code == 400
    assert post_json(client, url, {"question_id": state["questions"][1]["id"], "option": 7}).status_code == 400
    resumed = post_json(client, f"/api/lesson/{lesson.slug}/quiz/start/").json()
    assert resumed["attempt_id"] == state["attempt_id"]
    assert "review" in resumed["questions"][0] and "review" not in resumed["questions"][1]


def test_other_users_attempt_not_accessible(client, lesson, logged):
    state = post_json(client, f"/api/lesson/{lesson.slug}/quiz/start/").json()
    other = get_user_model().objects.create_user("other", password="pw12345!x")
    client.force_login(other)
    q = state["questions"][0]
    r = post_json(client, f"/api/quiz/{state['attempt_id']}/answer/", {"question_id": q["id"], "option": 0})
    assert r.status_code == 404
