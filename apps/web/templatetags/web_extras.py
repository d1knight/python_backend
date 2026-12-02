from django import template
from django.utils.html import format_html

register = template.Library()


@register.simple_tag
def bi(ru, qq):
    """Обе языковые версии рядом; CSS показывает нужную по <html data-lang>."""
    return format_html('<span data-l="ru">{}</span><span data-l="qq">{}</span>', ru, qq)


@register.simple_tag
def tr(obj, name):
    """Поле объекта на обоих языках: {% tr lesson "title" %}."""
    return bi(getattr(obj, f"{name}_ru"), getattr(obj, f"{name}_qq"))


@register.simple_tag
def bihtml(ru_html, qq_html):
    from django.utils.safestring import mark_safe

    return mark_safe(f'<div data-l="ru">{ru_html}</div><div data-l="qq">{qq_html}</div>')
