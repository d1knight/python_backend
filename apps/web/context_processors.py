def lang(request):
    value = request.COOKIES.get("lang")
    return {"LANG": value if value in ("ru", "qq") else "ru"}
