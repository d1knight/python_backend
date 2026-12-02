import json

from django.contrib.auth import login
from django.contrib.auth.forms import UserCreationForm
from django.core.exceptions import ValidationError
from django.db import connection
from django.db.models import Count, Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from apps.courses.models import Lesson, Module
from apps.practice.models import Exercise, ExerciseProgress
from apps.quizzes.models import PASS_THRESHOLD, QuizAttempt

from . import services

LANGS = ("ru", "qq")


# ---------- страницы ----------
def home(request):
    modules = list(
        Module.objects.annotate(
            total=Count("lessons", filter=Q(lessons__is_published=True), distinct=True)
        )
    )
    passed_by_module = {}
    if request.user.is_authenticated:
        rows = (
            QuizAttempt.objects.filter(user=request.user, passed=True, lesson__is_published=True)
            .values("lesson__module_id")
            .order_by()
            .annotate(n=Count("lesson_id", distinct=True))
        )
        passed_by_module = {r["lesson__module_id"]: r["n"] for r in rows}
    for m in modules:
        m.done = passed_by_module.get(m.id, 0)
        m.percent = round(100 * m.done / m.total) if m.total else 0
    total = sum(m.total for m in modules)
    done = sum(m.done for m in modules)
    return render(
        request,
        "web/home.html",
        {"modules": modules, "total": total, "done": done, "percent": round(100 * done / total) if total else 0},
    )


def _visible_lessons(request, module):
    qs = module.lessons.all()
    if not request.user.is_staff:
        qs = qs.filter(is_published=True)
    return qs


def module_detail(request, slug):
    module = get_object_or_404(Module, slug=slug)
    if not module.is_published and not request.user.is_staff:
        raise Http404
    lessons = list(_visible_lessons(request, module))
    passed = set()
    if request.user.is_authenticated:
        passed = set(
            QuizAttempt.objects.filter(user=request.user, passed=True, lesson__in=lessons).values_list("lesson_id", flat=True)
        )
    for lesson in lessons:
        lesson.is_done = lesson.id in passed
    done_count = sum(1 for lesson in lessons if lesson.is_done)
    return render(request, "web/module.html", {"module": module, "lessons": lessons, "done_count": done_count})


def lesson_detail(request, slug):
    lesson = get_object_or_404(Lesson.objects.select_related("module"), slug=slug)
    if not lesson.is_published and not request.user.is_staff:
        raise Http404
    siblings = list(_visible_lessons(request, lesson.module))
    idx = next(i for i, x in enumerate(siblings) if x.pk == lesson.pk)

    progress = {}
    if request.user.is_authenticated:
        progress = {p.exercise_id: p for p in ExerciseProgress.objects.filter(user=request.user, exercise__lesson=lesson)}
    exercises = []
    for ex in lesson.exercises.all():
        p = progress.get(ex.id)
        ex.my_progress = p
        ex.statement_ru_html = services.render_markdown(ex.statement_ru)
        ex.statement_qq_html = services.render_markdown(ex.statement_qq)
        ex.starter = (p.code if p and p.code else ex.starter_code)
        exercises.append(ex)

    best = None
    if request.user.is_authenticated:
        best = QuizAttempt.objects.filter(user=request.user, lesson=lesson, passed=True).exists()

    ctx = {
        "lesson": lesson,
        "theory_ru": services.render_markdown(lesson.theory_ru),
        "theory_qq": services.render_markdown(lesson.theory_qq),
        "analogy_ru": services.render_markdown(lesson.analogy_ru),
        "analogy_qq": services.render_markdown(lesson.analogy_qq),
        "walkthrough_ru": services.render_markdown(lesson.code_walkthrough_ru),
        "walkthrough_qq": services.render_markdown(lesson.code_walkthrough_qq),
        "mistakes_ru": services.render_markdown(lesson.common_mistakes_ru),
        "mistakes_qq": services.render_markdown(lesson.common_mistakes_qq),
        "code_ru": services.highlight_python(lesson.code_example_ru),
        "code_qq": services.highlight_python(lesson.code_example_qq),
        "exercises": exercises,
        "prev_lesson": siblings[idx - 1] if idx > 0 else None,
        "next_lesson": siblings[idx + 1] if idx + 1 < len(siblings) else None,
        "quiz_passed": best,
        "pass_threshold": PASS_THRESHOLD,
    }
    return render(request, "web/lesson.html", ctx)


def register(request):
    form = UserCreationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        login(request, form.save())
        return redirect(request.GET.get("next") or "home")
    return render(request, "registration/register.html", {"form": form})


@never_cache
def healthz(request):
    """Проверка доступности приложения и БД для балансировщика / Nginx."""
    try:
        with connection.cursor() as cur:
            cur.execute("SELECT 1")
            cur.fetchone()
    except Exception:
        return JsonResponse({"status": "error"}, status=503)
    return JsonResponse({"status": "ok"})


# ---------- JSON API ----------
def _json_body(request):
    try:
        data = json.loads(request.body or b"{}")
    except ValueError:
        raise ValidationError("Некорректный JSON.")
    if not isinstance(data, dict):
        raise ValidationError("Ожидался JSON-объект.")
    return data


def api(view):
    """Только для вошедших, ошибки валидации -> JSON 400."""

    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse({"error": "auth"}, status=401)
        try:
            return view(request, *args, **kwargs)
        except ValidationError as e:
            return JsonResponse({"error": "invalid", "message": " ".join(e.messages)}, status=400)

    wrapper.__name__ = view.__name__
    return require_POST(wrapper)


def _exercise_for(request, exercise_id):
    ex = get_object_or_404(Exercise.objects.select_related("lesson"), pk=exercise_id)
    if not ex.lesson.is_published and not request.user.is_staff:
        raise Http404
    progress, _ = ExerciseProgress.objects.get_or_create(user=request.user, exercise=ex)
    return ex, progress


@api
def exercise_hint(request, exercise_id):
    ex, progress = _exercise_for(request, exercise_id)
    if not progress.hint_viewed:
        progress.hint_viewed = True
        progress.save(update_fields=["hint_viewed", "updated_at"])
    return JsonResponse({"hint": {"ru": ex.hint_ru, "qq": ex.hint_qq}})


@api
def exercise_solution(request, exercise_id):
    ex, progress = _exercise_for(request, exercise_id)
    if not progress.solution_viewed:
        progress.solution_viewed = True
        progress.save(update_fields=["solution_viewed", "updated_at"])
    return JsonResponse(
        {
            "code_html": str(services.highlight_python(ex.solution_code)),
            "explanation_html": {
                "ru": str(services.render_markdown(ex.solution_explanation_ru)),
                "qq": str(services.render_markdown(ex.solution_explanation_qq)),
            },
        }
    )


@api
def exercise_check(request, exercise_id):
    ex, progress = _exercise_for(request, exercise_id)
    code = _json_body(request).get("code", "")
    if not isinstance(code, str) or not code.strip():
        raise ValidationError("Введите код.")
    if len(code) > 20000:
        raise ValidationError("Код слишком длинный.")
    result = services.run_exercise(code, ex.test_code)
    if result.get("disabled"):
        return JsonResponse({"ok": False, "disabled": True})
    progress.code = code
    progress.attempts += 1
    if result["ok"]:
        progress.solved = True
    progress.save()
    return JsonResponse({"ok": result["ok"], "output": result.get("output", ""), "timeout": result.get("timeout", False), "solved": progress.solved})


def _serialize_attempt(attempt: QuizAttempt) -> dict:
    """Состояние попытки с текстами на обоих языках (язык переключается на клиенте)."""
    ru, qq = attempt.render("ru"), attempt.render("qq")
    questions = []
    for q_ru, q_qq in zip(ru, qq):
        item = {
            "id": q_ru["id"],
            "text": {"ru": q_ru["text"], "qq": q_qq["text"]},
            "options": [{"ru": a, "qq": b} for a, b in zip(q_ru["options"], q_qq["options"])],
        }
        if str(q_ru["id"]) in attempt.answers:
            item["review"] = attempt.review_one(q_ru["id"])
        questions.append(item)
    return {
        "attempt_id": attempt.pk,
        "attempt_number": attempt.attempt_number,
        "threshold": PASS_THRESHOLD,
        "total": attempt.total,
        "questions": questions,
        "finished": attempt.is_finished,
        "score": attempt.score if attempt.is_finished else None,
        "passed": attempt.passed if attempt.is_finished else None,
    }


@api
def quiz_start(request, slug):
    lesson = get_object_or_404(Lesson, slug=slug)
    if not lesson.is_published and not request.user.is_staff:
        raise Http404
    return JsonResponse(_serialize_attempt(QuizAttempt.start(request.user, lesson)))


@api
def quiz_answer(request, attempt_id):
    attempt = get_object_or_404(QuizAttempt, pk=attempt_id, user=request.user)
    data = _json_body(request)
    review = attempt.answer(data.get("question_id"), data.get("option"))
    return JsonResponse(
        {
            "review": review,
            "finished": attempt.is_finished,
            "score": attempt.score if attempt.is_finished else None,
            "passed": attempt.passed if attempt.is_finished else None,
            "threshold": PASS_THRESHOLD,
            "total": attempt.total,
        }
    )
