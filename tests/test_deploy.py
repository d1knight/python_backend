import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command

from apps.courses.models import Lesson, Module
from apps.quizzes.models import QuizAttempt
from tests.test_content_models import make_lesson

BASE_DIR = Path(__file__).resolve().parent.parent


@pytest.mark.django_db
def test_healthz_endpoint_returns_ok_and_no_cache(client):
    resp = client.get("/healthz/")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}
    cc = resp.headers.get("Cache-Control", "").lower()
    assert "no-cache" in cc or "no-store" in cc


@pytest.mark.django_db
def test_home_counts_multiple_passed_lessons_in_same_module(client):
    user = get_user_model().objects.create_user("grad", password="pw12345!x")
    l1 = make_lesson(slug="m1-l01")
    l2 = make_lesson(slug="m1-l02")
    Lesson.objects.filter(pk__in=[l1.pk, l2.pk]).update(is_published=True)
    Module.objects.filter(order=1).update(is_published=True)

    QuizAttempt.objects.create(user=user, lesson=l1, attempt_number=1, score=9, passed=True)
    QuizAttempt.objects.create(user=user, lesson=l2, attempt_number=1, score=10, passed=True)

    client.force_login(user)
    html = client.get("/").content.decode("utf-8")
    assert "2/2" in html


@pytest.mark.django_db
def test_load_all_lessons_command_loads_and_publishes(tmp_path):
    src = BASE_DIR / "content" / "fixtures" / "module_01"
    dst = tmp_path / "module_01"
    dst.mkdir()
    for name in ("lesson_01.json", "lesson_02.json"):
        shutil.copy2(src / name, dst / name)

    call_command("load_all_lessons", "--fixtures-dir", str(tmp_path), "--publish")
    call_command("load_all_lessons", "--fixtures-dir", str(tmp_path), "--publish")

    assert Lesson.objects.filter(is_published=True).count() == 2
    assert Module.objects.get(order=1).is_published is True


def test_prod_settings_deploy_check_has_zero_warnings():
    env = dict(os.environ)
    env["SECRET_KEY"] = "x" * 60 + "-prod-deploy-check-key-9876543210"
    env["ALLOWED_HOSTS"] = "learn.example.uz"
    env["CSRF_TRUSTED_ORIGINS"] = "https://learn.example.uz"
    proc = subprocess.run(
        [sys.executable, str(BASE_DIR / "manage.py"), "check", "--deploy", "--settings=config.settings.prod"],
        cwd=str(BASE_DIR),
        env=env,
        capture_output=True,
        text=True,
    )
    combined = proc.stdout + proc.stderr
    assert proc.returncode == 0, combined
    assert "System check identified no issues" in combined, combined


def test_deploy_scripts_have_lf_line_endings():
    targets = [BASE_DIR / ".gitattributes"] + sorted(p for p in (BASE_DIR / "deploy").rglob("*") if p.is_file())
    assert targets
    for path in targets:
        assert b"\r" not in path.read_bytes(), f"CRLF detected in {path}"
