import hashlib
import hmac
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone


def hash_secret(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class TelegramProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="telegram_profile",
        verbose_name="Пользователь",
    )
    telegram_id = models.BigIntegerField("Telegram ID", unique=True, db_index=True)
    telegram_username = models.CharField("Telegram @username", max_length=64, blank=True, default="")
    first_name = models.CharField("Имя в Telegram", max_length=120, blank=True, default="")
    linked_at = models.DateTimeField("Привязан", auto_now_add=True)

    class Meta:
        verbose_name = "Telegram-профиль"
        verbose_name_plural = "Telegram-профили"

    def __str__(self) -> str:
        handle = f"@{self.telegram_username}" if self.telegram_username else str(self.telegram_id)
        return f"{self.user.username} ({handle})"


class TelegramAuthSession(models.Model):
    """Одноразовая сессия подтверждения входа или привязки через Telegram-бота."""

    PURPOSE_LOGIN = "login"
    PURPOSE_LINK = "link"
    PURPOSES = ((PURPOSE_LOGIN, "Login / Register"), (PURPOSE_LINK, "Link"))

    token = models.CharField(max_length=48, unique=True, db_index=True)
    purpose = models.CharField(max_length=16, choices=PURPOSES)
    target_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="+",
    )
    browser_key_hash = models.CharField(max_length=64)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    consumed_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def is_expired(self) -> bool:
        return timezone.now() >= self.expires_at

    def matches_browser_secret(self, raw_secret: str) -> bool:
        if not raw_secret or not self.browser_key_hash:
            return False
        return hmac.compare_digest(self.browser_key_hash, hash_secret(raw_secret))

    @classmethod
    def create_session(cls, purpose: str, browser_secret: str, target_user=None, ttl_minutes: int = 10):
        return cls.objects.create(
            token=secrets.token_urlsafe(24),
            purpose=purpose,
            target_user=target_user,
            browser_key_hash=hash_secret(browser_secret),
            expires_at=timezone.now() + timedelta(minutes=ttl_minutes),
        )


class PasswordResetCode(models.Model):
    """Одноразовый 6-значный код восстановления пароля, отправляемый только в Telegram."""

    MAX_ATTEMPTS = 5

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="telegram_reset_codes",
    )
    code_hash = models.CharField(max_length=64)
    attempts = models.PositiveSmallIntegerField(default=0)
    used_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def is_active(self) -> bool:
        return self.used_at is None and self.attempts < self.MAX_ATTEMPTS and timezone.now() < self.expires_at

    def verify_code(self, raw_code: str) -> bool:
        return hmac.compare_digest(self.code_hash, hash_secret(raw_code.strip()))


class TelegramBotDraft(models.Model):
    """Состояние пошаговой регистрации внутри Telegram-бота (/register)."""

    STEP_USERNAME = "await_username"
    STEP_PASSWORD = "await_password"

    telegram_id = models.BigIntegerField(unique=True)
    step = models.CharField(max_length=24)
    pending_username = models.CharField(max_length=150, blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)
