from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.core.exceptions import ValidationError
from django.utils import timezone

from .models import PasswordResetCode
from .telegram_bot import USERNAME_RE
from .validators import validate_user_password

User = get_user_model()


class RegisterForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username",)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "Логин / Login"
        self.fields["username"].help_text = "3–30 символов: латинские буквы, цифры, _ . -"
        self.fields["password1"].label = "Пароль / Parol"
        self.fields["password1"].help_text = "Минимум 8 символов: буквы, цифры и спецсимволы (!@#$%_+-)"
        self.fields["password2"].label = "Повторите пароль / Paroldi qaytalaw"
        self.fields["password2"].help_text = ""

    def clean_username(self):
        username = (self.cleaned_data.get("username") or "").strip()
        if not USERNAME_RE.match(username):
            raise ValidationError("Логин должен содержать 3–30 символов: латинские буквы, цифры, _, ., -.")
        if User.objects.filter(username__iexact=username).exists():
            raise ValidationError("Пользователь с таким логином уже существует.")
        return username


class TelegramResetRequestForm(forms.Form):
    identifier = forms.CharField(
        label="Логин на сайте или @username в Telegram / Login yamasa Telegram @username",
        max_length=150,
    )


class TelegramResetConfirmForm(forms.Form):
    username = forms.CharField(label="Логин / Login", max_length=150)
    code = forms.CharField(label="Код из Telegram (6 цифр) / Telegram kodı (6 san)", max_length=12)
    new_password1 = forms.CharField(
        label="Новый пароль / Jańa parol",
        widget=forms.PasswordInput,
        help_text="Минимум 8 символов: буквы, цифры и спецсимволы (!@#$%_+-)",
    )
    new_password2 = forms.CharField(
        label="Повторите новый пароль / Jańa paroldi qaytalaw",
        widget=forms.PasswordInput,
    )

    def clean(self):
        cleaned = super().clean()
        username = (cleaned.get("username") or "").strip()
        code = (cleaned.get("code") or "").strip()
        p1 = cleaned.get("new_password1") or ""
        p2 = cleaned.get("new_password2") or ""

        if p1 and p2 and p1 != p2:
            self.add_error("new_password2", "Пароли не совпадают.")
            return cleaned

        user = User.objects.filter(username__iexact=username).first()
        if not user:
            raise ValidationError("Пользователь с таким логином не найден.")

        now = timezone.now()
        reset_obj = (
            PasswordResetCode.objects.filter(user=user, used_at__isnull=True, expires_at__gt=now)
            .order_by("-created_at")
            .first()
        )
        if not reset_obj or not reset_obj.is_active():
            raise ValidationError("Активный код не найден или истёк. Запросите новый код.")

        if not reset_obj.verify_code(code):
            reset_obj.attempts += 1
            if reset_obj.attempts >= PasswordResetCode.MAX_ATTEMPTS:
                reset_obj.used_at = now
                reset_obj.save(update_fields=["attempts", "used_at"])
                raise ValidationError("Превышено число попыток. Запросите новый код в Telegram.")
            reset_obj.save(update_fields=["attempts"])
            raise ValidationError("Неверный код из Telegram.")

        if p1:
            validate_user_password(p1, user=user)

        self.user = user
        self.reset_obj = reset_obj
        return cleaned


class SetOrChangePasswordForm(forms.Form):
    new_password1 = forms.CharField(
        label="Новый пароль / Jańa parol",
        widget=forms.PasswordInput,
        help_text="Минимум 8 символов: буквы, цифры и спецсимволы (!@#$%_+-)",
    )
    new_password2 = forms.CharField(
        label="Повторите пароль / Paroldi qaytalaw",
        widget=forms.PasswordInput,
    )

    def __init__(self, user, *args, **kwargs):
        self.user = user
        self.require_current = user.has_usable_password()
        super().__init__(*args, **kwargs)
        if self.require_current:
            self.fields = {
                "current_password": forms.CharField(
                    label="Текущий пароль / Házirgi parol",
                    widget=forms.PasswordInput,
                ),
                **self.fields,
            }

    def clean(self):
        cleaned = super().clean()
        if self.require_current:
            cur = cleaned.get("current_password") or ""
            if not self.user.check_password(cur):
                self.add_error("current_password", "Неверный текущий пароль.")
                return cleaned
        p1 = cleaned.get("new_password1") or ""
        p2 = cleaned.get("new_password2") or ""
        if p1 and p2 and p1 != p2:
            self.add_error("new_password2", "Пароли не совпадают.")
            return cleaned
        if p1:
            validate_user_password(p1, user=self.user)
        return cleaned

    def save(self):
        self.user.set_password(self.cleaned_data["new_password1"])
        self.user.save(update_fields=["password"])
        return self.user
