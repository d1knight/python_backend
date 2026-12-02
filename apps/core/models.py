from django.core.exceptions import ValidationError
from django.db import models

FORBIDDEN_MARKERS = ("TODO", "по аналогии", "заполнить позже", "fill later")


class BilingualModel(models.Model):
    """Базовый класс для контента с полями `<name>_ru` / `<name>_qq`.

    Правило SPEC.md: у всего контента есть оба перевода и нет заглушек.
    Подклассы перечисляют базовые имена в `bilingual_fields`.
    """

    bilingual_fields: tuple[str, ...] = ()

    class Meta:
        abstract = True

    def tr(self, name: str, lang: str = "ru") -> str:
        """Значение поля на языке `lang` ('ru' | 'qq'); при пустом — русское."""
        return getattr(self, f"{name}_{lang}", "") or getattr(self, f"{name}_ru", "")

    def clean(self):
        super().clean()
        errors = {}
        for name in self.bilingual_fields:
            for lang in ("ru", "qq"):
                field = f"{name}_{lang}"
                value = (getattr(self, field, "") or "").strip()
                if not value:
                    errors[field] = "Обязательно заполнить (RU и QQ)."
                elif any(m.lower() in value.lower() for m in FORBIDDEN_MARKERS):
                    errors[field] = "Запрещены заглушки (TODO, «по аналогии», «заполнить позже»)."
        if errors:
            raise ValidationError(errors)
