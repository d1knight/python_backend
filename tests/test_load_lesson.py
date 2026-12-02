import json
from pathlib import Path

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.courses.models import Lesson
from apps.practice.models import Exercise
from apps.quizzes.models import QuizQuestion

FIXTURE_DIR = Path(__file__).resolve().parent.parent / "content" / "fixtures" / "module_01"
FIXTURE = FIXTURE_DIR / "lesson_01.json"
ALL_FIXTURES = sorted(FIXTURE_DIR.glob("lesson_*.json"))
pytestmark = pytest.mark.django_db


def test_pilot_lesson_loads_and_is_idempotent():
    call_command("load_lesson", str(FIXTURE), "--publish")
    call_command("load_lesson", str(FIXTURE), "--publish")  # повторная загрузка не плодит дубликаты
    lesson = Lesson.objects.get(slug="m1-l01")
    assert lesson.is_published and lesson.module.is_published
    assert Exercise.objects.filter(lesson=lesson).count() == 8
    assert QuizQuestion.objects.filter(lesson=lesson).count() == 10
    assert sorted(lesson.exercises.values_list("difficulty", flat=True)) == list(range(1, 9))
    for q in lesson.questions.all():
        assert 1 <= q.correct_option <= 4 and len(set(q.options("ru"))) == 4 and len(set(q.options("qq"))) == 4


def test_pilot_lesson_renders_on_site(client):
    call_command("load_lesson", str(FIXTURE), "--publish")
    page = client.get("/lesson/m1-l01/")
    assert page.status_code == 200
    html = page.content.decode()
    assert "Qáte at" in html and "Типичные ошибки" in html and html.count('role="tabpanel"') == 8


def test_loader_rejects_incomplete_fixture(tmp_path):
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    data["exercises"].pop()
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(CommandError, match="ровно 8"):
        call_command("load_lesson", str(bad))
    assert not Lesson.objects.filter(slug="m1-l01").exists()


def test_loader_rejects_broken_solution(tmp_path):
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    data["exercises"][0]["solution_code"] = "language = 'Java'"
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(CommandError, match="не проходит"):
        call_command("load_lesson", str(bad))


def test_loader_rejects_missing_translation(tmp_path):
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    data["lesson"]["theory_qq"] = ""
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(CommandError, match="Ошибка валидации"):
        call_command("load_lesson", str(bad), "--no-verify")
    assert not Lesson.objects.filter(slug="m1-l01").exists()


@pytest.mark.parametrize("path", ALL_FIXTURES, ids=lambda p: p.stem)
def test_every_module1_fixture_is_complete_and_verified(path):
    """Каждая фикстура: 8 задач + 10 вопросов, решения проходят тесты, оба языка, нет заглушек."""
    call_command("load_lesson", str(path), "--publish")  # включает запуск решений
    data = json.loads(path.read_text(encoding="utf-8"))
    lesson = Lesson.objects.get(slug=data["lesson"]["slug"])
    assert lesson.completeness()["complete"] and lesson.is_published
    assert lesson.diagram_format == "svg" and "<svg" in lesson.diagram
    for q in lesson.questions.all():
        assert q.explanation_ru and q.explanation_qq
    for e in lesson.exercises.all():
        assert e.hint_ru and e.hint_qq and e.solution_code.strip()


def test_runner_exposes_printed_output():
    from apps.web.services import run_exercise

    checks = r'assert output == "hi\n"'
    ok = run_exercise('print("hi")', checks, force=True)
    bad = run_exercise('print("bye")', checks, force=True)
    assert ok["ok"] and not bad["ok"] and "AssertionError" in bad["output"]


def test_runner_feeds_stdin_and_runs_every_case():
    from apps.web.services import run_exercise

    checks = (
        "# stdin: 7\n" + r'assert output == "8\n"' + "\n"
        "#---\n"
        "# stdin: 41\n" + r'assert output == "42\n"' + "\n"
    )
    good = run_exercise("print(int(input()) + 1)", checks, force=True)
    hardcoded = run_exercise("input()\nprint(8)", checks, force=True)  # «вписать ответ» не проходит
    assert good["ok"], good["output"]
    assert not hardcoded["ok"] and "case 2" in hardcoded["output"]
