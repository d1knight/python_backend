import hmac
import json
import secrets

from django.conf import settings
from django.contrib.auth import get_user_model, login, update_session_auth_hash
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .forms import (
    RegisterForm,
    SetOrChangePasswordForm,
    TelegramResetConfirmForm,
    TelegramResetRequestForm,
)
from .models import TelegramAuthSession, TelegramProfile
from .telegram_bot import issue_password_reset_code, process_telegram_update

User = get_user_model()


def _safe_next_url(request, raw_next: str | None, default_name: str = "home") -> str:
    candidate = (raw_next or "").strip()
    if candidate and url_has_allowed_host_and_scheme(candidate, allowed_hosts={request.get_host()}):
        return candidate
    return reverse(default_name)


def _get_browser_secret(request) -> str:
    secret = request.session.get("tg_browser_secret")
    if not secret:
        secret = secrets.token_urlsafe(24)
        request.session["tg_browser_secret"] = secret
    return secret


def _bot_deep_link(payload: str) -> str:
    bot = getattr(settings, "TELEGRAM_BOT_USERNAME", "")
    if not bot:
        return ""
    return f"https://t.me/{bot}?start={payload}"


def login_view(request):
    return auth_views.LoginView.as_view(
        extra_context={"bot_username": getattr(settings, "TELEGRAM_BOT_USERNAME", "")}
    )(request)


def register_view(request):
    if request.user.is_authenticated:
        return redirect("home")
    next_raw = request.POST.get("next") or request.GET.get("next") or ""
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        if next_raw and url_has_allowed_host_and_scheme(next_raw, allowed_hosts={request.get_host()}):
            return redirect(next_raw)
        return redirect(f"{reverse('telegram_connect')}?welcome=1")
    return render(
        request,
        "registration/register.html",
        {
            "form": form,
            "next": next_raw,
            "bot_username": getattr(settings, "TELEGRAM_BOT_USERNAME", ""),
        },
    )


@require_POST
def telegram_login_start(request):
    browser_secret = _get_browser_secret(request)
    request.session["tg_login_next"] = _safe_next_url(request, request.POST.get("next"))
    session = TelegramAuthSession.create_session(
        purpose=TelegramAuthSession.PURPOSE_LOGIN,
        browser_secret=browser_secret,
    )
    return redirect("telegram_wait", token=session.token)


@never_cache
def telegram_wait(request, token: str):
    auth_session = get_object_or_404(
        TelegramAuthSession,
        token=token,
        purpose=TelegramAuthSession.PURPOSE_LOGIN,
    )
    browser_secret = _get_browser_secret(request)
    if not auth_session.matches_browser_secret(browser_secret):
        return HttpResponseForbidden("Сессия не принадлежит этому браузеру.")

    if auth_session.consumed_at and request.user.is_authenticated:
        return redirect(request.session.get("tg_login_next") or "home")

    return render(
        request,
        "registration/telegram_wait.html",
        {
            "auth_session": auth_session,
            "expired": auth_session.is_expired(),
            "bot_username": getattr(settings, "TELEGRAM_BOT_USERNAME", ""),
            "deep_link": _bot_deep_link(f"w_{auth_session.token}"),
        },
    )


@never_cache
def telegram_poll(request, token: str):
    auth_session = TelegramAuthSession.objects.filter(
        token=token, purpose=TelegramAuthSession.PURPOSE_LOGIN
    ).first()
    browser_secret = request.session.get("tg_browser_secret", "")
    if not auth_session or not auth_session.matches_browser_secret(browser_secret):
        return JsonResponse({"status": "forbidden"}, status=403)
    if auth_session.is_expired():
        return JsonResponse({"status": "expired"})

    with transaction.atomic():
        locked = TelegramAuthSession.objects.select_for_update().get(pk=auth_session.pk)
        if locked.consumed_at is not None:
            if request.user.is_authenticated:
                return JsonResponse({"status": "authenticated", "redirect": request.session.get("tg_login_next") or "/"})
            return JsonResponse({"status": "expired"})
        if locked.confirmed_at and locked.target_user:
            locked.consumed_at = timezone.now()
            locked.save(update_fields=["consumed_at"])
            next_url = _safe_next_url(request, request.session.pop("tg_login_next", "/"))
            login(request, locked.target_user)
            return JsonResponse({"status": "authenticated", "redirect": next_url})

    return JsonResponse({"status": "pending"})


@login_required
@never_cache
def telegram_connect(request):
    profile = TelegramProfile.objects.filter(user=request.user).first()
    pw_form = SetOrChangePasswordForm(request.user)
    status_msg = ""
    error_msg = ""

    if request.method == "POST":
        action = request.POST.get("action")
        if action == "unlink" and profile:
            if not request.user.has_usable_password():
                error_msg = "Сначала задайте пароль, чтобы не потерять доступ к аккаунту."
            else:
                profile.delete()
                profile = None
                status_msg = "Telegram отвязан."
        elif action == "password":
            pw_form = SetOrChangePasswordForm(request.user, request.POST)
            if pw_form.is_valid():
                pw_form.save()
                update_session_auth_hash(request, request.user)
                status_msg = "Пароль обновлён."
                pw_form = SetOrChangePasswordForm(request.user)

    link_deep_link = ""
    if not profile and getattr(settings, "TELEGRAM_BOT_USERNAME", ""):
        browser_secret = _get_browser_secret(request)
        now = timezone.now()
        link_session = (
            TelegramAuthSession.objects.filter(
                purpose=TelegramAuthSession.PURPOSE_LINK,
                target_user=request.user,
                consumed_at__isnull=True,
                expires_at__gt=now,
            )
            .order_by("-created_at")
            .first()
        )
        if not link_session or not link_session.matches_browser_secret(browser_secret):
            link_session = TelegramAuthSession.create_session(
                purpose=TelegramAuthSession.PURPOSE_LINK,
                browser_secret=browser_secret,
                target_user=request.user,
            )
        link_deep_link = _bot_deep_link(f"l_{link_session.token}")

    return render(
        request,
        "registration/telegram_connect.html",
        {
            "profile": profile,
            "welcome": request.GET.get("welcome") == "1",
            "bot_username": getattr(settings, "TELEGRAM_BOT_USERNAME", ""),
            "link_deep_link": link_deep_link,
            "pw_form": pw_form,
            "status_msg": status_msg,
            "error_msg": error_msg,
        },
    )


@login_required
@never_cache
def telegram_link_status(request):
    return JsonResponse({"linked": TelegramProfile.objects.filter(user=request.user).exists()})


def password_reset_request(request):
    form = TelegramResetRequestForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        ident = form.cleaned_data["identifier"].strip()
        user = User.objects.filter(username__iexact=ident).first()
        if not user:
            tg_handle = ident.lstrip("@")
            prof = TelegramProfile.objects.select_related("user").filter(telegram_username__iexact=tg_handle).first()
            user = prof.user if prof else None

        if not user:
            form.add_error("identifier", "Аккаунт с таким логином или Telegram не найден.")
        else:
            _, err = issue_password_reset_code(user)
            if err == "no_telegram":
                form.add_error(
                    "identifier",
                    "К этому аккаунту не привязан Telegram. Восстановление доступно только через привязанный Telegram.",
                )
            elif err == "cooldown":
                form.add_error(None, "Код уже отправлялся. Подождите 1 минуту перед повторной отправкой.")
            elif err == "send_failed":
                form.add_error(None, "Не удалось отправить сообщение в Telegram. Откройте бота и нажмите Start.")
            else:
                request.session["reset_username"] = user.username
                return redirect("password_reset_confirm")

    return render(
        request,
        "registration/password_reset_request.html",
        {"form": form, "bot_username": getattr(settings, "TELEGRAM_BOT_USERNAME", "")},
    )


def password_reset_confirm(request):
    initial = {"username": request.session.get("reset_username", "")}
    form = TelegramResetConfirmForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            form.reset_obj.used_at = timezone.now()
            form.reset_obj.save(update_fields=["used_at"])
            form.user.set_password(form.cleaned_data["new_password1"])
            form.user.save(update_fields=["password"])
        request.session.pop("reset_username", None)
        return redirect(f"{reverse('login')}?reset=1")
    return render(
        request,
        "registration/password_reset_confirm.html",
        {"form": form, "bot_username": getattr(settings, "TELEGRAM_BOT_USERNAME", "")},
    )


@csrf_exempt
@require_POST
def telegram_webhook(request, secret: str):
    expected = getattr(settings, "TELEGRAM_WEBHOOK_SECRET", "")
    if not expected or not hmac.compare_digest(secret, expected):
        return HttpResponseForbidden("Forbidden")
    try:
        payload = json.loads(request.body or b"{}")
    except ValueError:
        return JsonResponse({"error": "invalid json"}, status=400)
    if not isinstance(payload, dict):
        return JsonResponse({"error": "invalid payload"}, status=400)
    process_telegram_update(payload)
    return JsonResponse({"ok": True})
