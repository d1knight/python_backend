from apps.courses.models import Module


def lang(request):
    value = request.COOKIES.get("lang")
    return {
        "LANG": value if value in ("ru", "qq") else "ru",
        "NAV_MODULES": Module.objects.only("order", "slug", "title_ru", "title_qq", "is_published").order_by("order"),
    }
