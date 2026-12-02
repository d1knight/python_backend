import json
import logging
import re
import secrets
import urllib.error
import urllib.request
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .models import (
    PasswordResetCode,
    TelegramAuthSession,
    TelegramBotDraft,
    TelegramProfile,
    hash_secret,
)
from .validators import validate_user_password

logger = logging.getLogger(__name__)
USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,30}$")


def telegram_api_call(method: str, payload: dict, timeout: int = 10) -> dict | None:
    """Вызов Telegram Bot API через стандартную библиотеку без лишних зависимостей."""
    token = getattr(settings, "TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        return None
    url = f"https://api.telegram.org/bot{token}/{method}"
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data if data.get("ok") else None
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        logger.warning("Telegram API %s failed: %s", method, exc)
        return None


def send_telegram_message(chat_id: int, text: str) -> bool:
    return telegram_api_call("sendMessage", {"chat_id": chat_id, "text": text}) is not None


def delete_telegram_message(chat_id: int, message_id: int | None) -> bool:
    if not message_id:
        return False
    return telegram_api_call("deleteMessage", {"chat_id": chat_id, "message_id": message_id}) is not None


def _unique_username_for_telegram(tg_id: int, tg_username: str) -> str:
    User = get_user_model()
    cleaned = re.sub(r"[^A-Za-z0-9_.-]", "", tg_username or "")[:30]
    if len(cleaned) >= 3 and not User.objects.filter(username__iexact=cleaned).exists():
        return cleaned
    base = f"tg_{tg_id}"
    candidate = base
    idx = 1
    while User.objects.filter(username__iexact=candidate).exists():
        candidate = f"{base}_{idx}"
        idx += 1
    return candidate


def _upsert_profile_for_user(user, tg_id: int, tg_username: str, first_name: str) -> None:
    TelegramProfile.objects.update_or_create(
        user=user,
        defaults={
            "telegram_id": tg_id,
            "telegram_username": (tg_username or "")[:64],
            "first_name": (first_name or "")[:120],
        },
    )


def issue_password_reset_code(user) -> tuple[str | None, str | None]:
    """Создать 6-значный код сброса пароля (действует 10 мин) и отправить в Telegram."""
    try:
        profile = user.telegram_profile
    except TelegramProfile.DoesNotExist:
        return None, "no_telegram"

    now = timezone.now()
    active = (
        PasswordResetCode.objects.filter(user=user, used_at__isnull=True, expires_at__gt=now)
        .order_by("-created_at")
        .first()
    )
    if active and (now - active.created_at).total_seconds() < 60:
        return None, "cooldown"

    PasswordResetCode.objects.filter(user=user, used_at__isnull=True).update(used_at=now)
    code = f"{secrets.randbelow(900000) + 100000}"
    reset_obj = PasswordResetCode.objects.create(
        user=user,
        code_hash=hash_secret(code),
        expires_at=now + timedelta(minutes=10),
    )

    msg = (
        f"🔐 Сброс пароля / Paroldi tiklew\n\n"
        f"Логин / Login: {user.username}\n"
        f"Код / Kod: {code}\n\n"
        f"Код действует 10 минут. Если вы не запрашивали сброс, просто проигнорируйте сообщение.\n"
        f"Kod 10 minut dawamında ámel etedi."
    )
    if not send_telegram_message(profile.telegram_id, msg):
        reset_obj.used_at = timezone.now()
        reset_obj.save(update_fields=["used_at"])
        return None, "send_failed"
    return code, None


def _handle_web_login_token(chat_id: int, tg_id: int, tg_username: str, first_name: str, token: str) -> None:
    User = get_user_model()
    with transaction.atomic():
        session = TelegramAuthSession.objects.select_for_update().filter(
            token=token, purpose=TelegramAuthSession.PURPOSE_LOGIN
        ).first()
        if not session or session.is_expired() or session.consumed_at is not None:
            send_telegram_message(
                chat_id,
                "❌ Ссылка для входа устарела. Вернитесь на сайт и нажмите кнопку ещё раз.\n"
                "Kiriw siltemesi eskirgen. Saytqa qaytıp jáne bir márte basıń.",
            )
            return

        profile = TelegramProfile.objects.select_related("user").filter(telegram_id=tg_id).first()
        if profile:
            user = profile.user
            _upsert_profile_for_user(user, tg_id, tg_username, first_name)
        else:
            username = _unique_username_for_telegram(tg_id, tg_username)
            user = User.objects.create_user(username=username, password=None)
            _upsert_profile_for_user(user, tg_id, tg_username, first_name)

        session.target_user = user
        session.confirmed_at = timezone.now()
        session.save(update_fields=["target_user", "confirmed_at"])

    send_telegram_message(
        chat_id,
        f"✅ Вход подтверждён! Логин: {user.username}\n"
        f"Вернитесь в браузер — страница войдёт автоматически.\n\n"
        f"Kiriw tastıyıqlandı! Brauzerge qaytıń — bet avtomat túrde ashıladı.",
    )


def _handle_link_token(chat_id: int, tg_id: int, tg_username: str, first_name: str, token: str) -> None:
    with transaction.atomic():
        session = TelegramAuthSession.objects.select_for_update().filter(
            token=token, purpose=TelegramAuthSession.PURPOSE_LINK
        ).first()
        if not session or session.is_expired() or session.consumed_at is not None or not session.target_user:
            send_telegram_message(
                chat_id,
                "❌ Ссылка привязки устарела. Откройте профиль на сайте и обновите ссылку.\n"
                "Baylanıstırıw siltemesi eskirgen. Saytta profildi ashıp jańalań.",
            )
            return

        other = TelegramProfile.objects.filter(telegram_id=tg_id).exclude(user=session.target_user).first()
        if other:
            send_telegram_message(
                chat_id,
                f"⚠️ Этот Telegram уже привязан к другому аккаунту ({other.user.username}).\n"
                f"Bul Telegram basqa akkauntqa ({other.user.username}) baylanısqan.",
            )
            return

        _upsert_profile_for_user(session.target_user, tg_id, tg_username, first_name)
        now = timezone.now()
        session.confirmed_at = now
        session.consumed_at = now
        session.save(update_fields=["confirmed_at", "consumed_at"])

    send_telegram_message(
        chat_id,
        f"✅ Telegram успешно привязан к аккаунту {session.target_user.username}!\n"
        f"Теперь вы можете сбрасывать пароль через этого бота (/reset).\n\n"
        f"Telegram {session.target_user.username} akkauntına tabıslı baylanıstırıldı!",
    )


def _handle_draft_step(chat_id: int, msg_id: int | None, tg_id: int, tg_username: str, first_name: str, text: str) -> None:
    User = get_user_model()
    draft = TelegramBotDraft.objects.filter(telegram_id=tg_id).first()
    if not draft:
        send_telegram_message(
            chat_id,
            "Используйте команды:\n/register — регистрация нового аккаунта\n/reset — код сброса пароля",
        )
        return

    if draft.step == TelegramBotDraft.STEP_USERNAME:
        username = text.strip()
        if not USERNAME_RE.match(username):
            send_telegram_message(
                chat_id,
                "❌ Логин должен содержать 3–30 символов: латинские буквы, цифры, `_`, `.` или `-`.\n"
                "Введите логин ещё раз (или /cancel):",
            )
            return
        if User.objects.filter(username__iexact=username).exists():
            send_telegram_message(
                chat_id,
                "❌ Такой логин уже занят. Придумайте другой (или /cancel):\n"
                "Bunday login bánt. Basqa login jazıń (yamasa /cancel):",
            )
            return
        draft.pending_username = username
        draft.step = TelegramBotDraft.STEP_PASSWORD
        draft.save(update_fields=["pending_username", "step", "updated_at"])
        send_telegram_message(
            chat_id,
            f"Логин «{username}» свободен!\n\n"
            f"Теперь введите пароль (сообщение с паролем мы сразу удалим из чата):\n"
            f"• минимум 8 символов\n"
            f"• буквы, цифры и спецсимволы (!@#$%_+-)\n\n"
            f"Endi paroldi jazıń (keminde 8 belgi: háripler, sanlar hám arnawlı belgiler):",
        )
        return

    if draft.step == TelegramBotDraft.STEP_PASSWORD:
        delete_telegram_message(chat_id, msg_id)
        try:
            validate_user_password(text, user=User(username=draft.pending_username))
        except ValidationError as exc:
            send_telegram_message(
                chat_id,
                "❌ Пароль не подходит:\n• " + "\n• ".join(exc.messages) + "\n\nПопробуйте снова (или /cancel):",
            )
            return

        with transaction.atomic():
            if TelegramProfile.objects.filter(telegram_id=tg_id).exists():
                draft.delete()
                send_telegram_message(chat_id, "⚠️ К этому Telegram уже привязан аккаунт.")
                return
            if User.objects.filter(username__iexact=draft.pending_username).exists():
                draft.step = TelegramBotDraft.STEP_USERNAME
                draft.pending_username = ""
                draft.save(update_fields=["step", "pending_username", "updated_at"])
                send_telegram_message(chat_id, "❌ Логин успели занять. Введите другой логин:")
                return
            user = User.objects.create_user(username=draft.pending_username, password=text)
            _upsert_profile_for_user(user, tg_id, tg_username, first_name)
            draft.delete()

        send_telegram_message(
            chat_id,
            f"🎉 Регистрация завершена!\n"
            f"Логин: {user.username}\n"
            f"Теперь вы можете войти на сайт по логину и паролю или кнопкой Telegram.\n\n"
            f"Dizimnen ótiw juwmaqlandı! Endi saytqa kiriwińizge boladı.",
        )


def process_telegram_update(update: dict) -> None:
    """Обработать входящий Update от Telegram Bot API (webhook или polling)."""
    message = update.get("message")
    if not isinstance(message, dict):
        return
    chat = message.get("chat") or {}
    if chat.get("type") != "private":
        return

    sender = message.get("from") or {}
    tg_id = sender.get("id")
    if not tg_id:
        return

    chat_id = chat["id"]
    msg_id = message.get("message_id")
    tg_username = sender.get("username") or ""
    first_name = sender.get("first_name") or ""
    text = (message.get("text") or "").strip()
    if not text:
        return

    if text.startswith("/start"):
        TelegramBotDraft.objects.filter(telegram_id=tg_id).delete()
        parts = text.split(maxsplit=1)
        payload = parts[1].strip() if len(parts) > 1 else ""
        if payload.startswith("w_"):
            _handle_web_login_token(chat_id, tg_id, tg_username, first_name, payload[2:])
            return
        if payload.startswith("l_"):
            _handle_link_token(chat_id, tg_id, tg_username, first_name, payload[2:])
            return
        send_telegram_message(
            chat_id,
            "👋 Добро пожаловать в Python Backend LMS!\n\n"
            "Команды бота:\n"
            "• /register — регистрация аккаунта (логин и пароль)\n"
            "• /reset — получить 6-значный код для сброса пароля\n"
            "• /cancel — отменить текущий шаг\n\n"
            "Python Backend LMS-ke xosh keldińiz!",
        )
        return

    if text.startswith("/cancel"):
        TelegramBotDraft.objects.filter(telegram_id=tg_id).delete()
        send_telegram_message(chat_id, "Отменено. / Bıykar etildi.")
        return

    if text.startswith("/register"):
        existing = TelegramProfile.objects.select_related("user").filter(telegram_id=tg_id).first()
        if existing:
            send_telegram_message(
                chat_id,
                f"ℹ️ Ваш Telegram уже привязан к аккаунту «{existing.user.username}».\n"
                f"Если забыли пароль — используйте /reset.",
            )
            return
        TelegramBotDraft.objects.update_or_create(
            telegram_id=tg_id,
            defaults={"step": TelegramBotDraft.STEP_USERNAME, "pending_username": ""},
        )
        send_telegram_message(
            chat_id,
            "📝 Регистрация аккаунта\n\n"
            "Придумайте логин (3–30 символов: латинские буквы, цифры, `_`, `.`, `-`):\n"
            "Login oylap tabıń (3–30 belgi: latın háripleri, sanlar, `_`, `.`, `-`):",
        )
        return

    if text.startswith("/reset"):
        TelegramBotDraft.objects.filter(telegram_id=tg_id).delete()
        profile = TelegramProfile.objects.select_related("user").filter(telegram_id=tg_id).first()
        if not profile:
            send_telegram_message(
                chat_id,
                "❌ К этому Telegram ещё не привязан ни один аккаунт.\n"
                "Зарегистрируйтесь через /register или привяжите Telegram в профиле на сайте.",
            )
            return
        _, err = issue_password_reset_code(profile.user)
        if err == "cooldown":
            send_telegram_message(chat_id, "⏳ Подождите 1 минуту перед повторным запросом кода.")
        return

    _handle_draft_step(chat_id, msg_id, tg_id, tg_username, first_name, text)
