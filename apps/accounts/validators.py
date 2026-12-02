from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError


class ComplexPasswordValidator:
    """Пароль >= 8 символов, обязательно с буквами, цифрами и спецсимволами."""

    def validate(self, password: str, user=None) -> None:
        errors = []
        if len(password) < 8:
            errors.append("не менее 8 символов")
        if not any(ch.isalpha() for ch in password):
            errors.append("хотя бы одну букву")
        if not any(ch.isdigit() for ch in password):
            errors.append("хотя бы одну цифру")
        if not any(not ch.isalnum() and not ch.isspace() for ch in password):
            errors.append("хотя бы один спецсимвол (!@#$%_+- и т.п.)")
        if errors:
            raise ValidationError(
                "Пароль должен содержать: " + ", ".join(errors) + ".",
                code="password_not_complex",
            )

    def get_help_text(self) -> str:
        return "Минимум 8 символов: обязательно буквы, цифры и спецсимволы (!@#$%_+-)."


def validate_user_password(password: str, user=None) -> None:
    """Проверить пароль всеми валидаторами Django из AUTH_PASSWORD_VALIDATORS."""
    validate_password(password, user=user)
