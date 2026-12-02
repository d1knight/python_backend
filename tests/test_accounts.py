import json
import re

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import override_settings

from apps.accounts.models import PasswordResetCode, TelegramAuthSession, TelegramProfile
from apps.accounts.telegram_bot import process_telegram_update
from apps.accounts.validators import ComplexPasswordValidator

pytestmark = pytest.mark.django_db
User = get_user_model()


def _tg_msg(tg_id: int, text: str, username: str = "tester", message_id: int = 10) -> dict:
    return {
        "update_id": message_id,
        "message": {
            "message_id": message_id,
            "chat": {"id": tg_id, "type": "private"},
            "from": {"id": tg_id, "username": username, "first_name": "Test"},
            "text": text,
        },
    }


@pytest.mark.parametrize(
    "bad_pw",
    [
        "Ab1!xyz",       # 7 символов (< 8)
        "Abcdefgh!",     # без цифр
        "12345678!",     # без букв
        "Abcdefg1",      # без спецсимволов
        "Abcdef1 ",      # пробел не считается спецсимволом
    ],
)
def test_complex_password_validator_rejects_weak(bad_pw):
    v = ComplexPasswordValidator()
    with pytest.raises(ValidationError):
        v.validate(bad_pw)


def test_complex_password_validator_accepts_strong():
    ComplexPasswordValidator().validate("Python2026!")


def test_web_registration_enforces_complexity_and_redirects_to_telegram(client):
    bad = client.post(
        "/accounts/register/",
        {"username": "AliUser", "password1": "SimplePass1", "password2": "SimplePass1"},
    )
    assert bad.status_code == 200
    assert not User.objects.filter(username="AliUser").exists()

    good = client.post(
        "/accounts/register/",
        {"username": "AliUser", "password1": "StrongPass1!", "password2": "StrongPass1!"},
    )
    assert good.status_code == 302
    assert good.url == "/accounts/telegram/connect/?welcome=1"
    user = User.objects.get(username="AliUser")
    assert user.is_authenticated

    # Case-insensitive duplicate username blocked
    client.logout()
    dup = client.post(
        "/accounts/register/",
        {"username": "aliuser", "password1": "Another9#", "password2": "Another9#"},
    )
    assert dup.status_code == 200
    assert User.objects.filter(username__iexact="aliuser").count() == 1


def test_telegram_bot_register_wizard_and_web_login(client, monkeypatch):
    sent = []
    deleted = []
    monkeypatch.setattr("apps.accounts.telegram_bot.send_telegram_message", lambda cid, txt: sent.append((cid, txt)) or True)
    monkeypatch.setattr("apps.accounts.telegram_bot.delete_telegram_message", lambda cid, mid: deleted.append((cid, mid)) or True)

    process_telegram_update(_tg_msg(555001, "/register", username="nurlan_tg", message_id=1))
    process_telegram_update(_tg_msg(555001, "nurlan_dev", username="nurlan_tg", message_id=2))
    # Слабый пароль отклоняется, сообщение удаляется
    process_telegram_update(_tg_msg(555001, "weakpass1", username="nurlan_tg", message_id=3))
    assert (555001, 3) in deleted
    assert not User.objects.filter(username="nurlan_dev").exists()

    # Сильный пароль создаёт аккаунт
    process_telegram_update(_tg_msg(555001, "Nurlan99!", username="nurlan_tg", message_id=4))
    assert (555001, 4) in deleted
    user = User.objects.get(username="nurlan_dev")
    assert user.telegram_profile.telegram_id == 555001

    resp = client.post("/accounts/login/", {"username": "nurlan_dev", "password": "Nurlan99!"})
    assert resp.status_code == 302
    assert int(client.session["_auth_user_id"]) == user.pk


@override_settings(TELEGRAM_BOT_USERNAME="test_lms_bot")
def test_telegram_one_click_web_login_and_session_binding(client, monkeypatch):
    monkeypatch.setattr("apps.accounts.telegram_bot.send_telegram_message", lambda cid, txt: True)

    start = client.post("/accounts/telegram/start/", {"next": "/m/python-base/"})
    assert start.status_code == 302
    token = start.url.rstrip("/").split("/")[-1]

    wait_html = client.get(start.url).content.decode("utf-8")
    assert f"https://t.me/test_lms_bot?start=w_{token}" in wait_html

    # До подтверждения статус pending
    assert client.get(f"/api/auth/telegram/poll/{token}/").json()["status"] == "pending"

    # Чужая браузерная сессия не может опрашивать этот токен
    other_client = type(client)()
    assert other_client.get(f"/api/auth/telegram/poll/{token}/").status_code == 403

    # Бот подтверждает /start w_<token>
    process_telegram_update(_tg_msg(777002, f"/start w_{token}", username="dana_dev", message_id=10))
    poll = client.get(f"/api/auth/telegram/poll/{token}/").json()
    assert poll == {"status": "authenticated", "redirect": "/m/python-base/"}

    prof = TelegramProfile.objects.get(telegram_id=777002)
    assert int(client.session["_auth_user_id"]) == prof.user_id


@override_settings(TELEGRAM_BOT_USERNAME="test_lms_bot")
def test_telegram_link_and_password_reset_flow(client, monkeypatch):
    sent = []
    monkeypatch.setattr("apps.accounts.telegram_bot.send_telegram_message", lambda cid, txt: sent.append((cid, txt)) or True)

    # 1. Создаём пользователя без Telegram
    user = User.objects.create_user(username="timur_user", password="OldPass1!")
    # Сброс без привязанного Telegram невозможен
    no_tg = client.post("/accounts/password-reset/", {"identifier": "timur_user"})
    assert no_tg.status_code == 200
    assert not PasswordResetCode.objects.filter(user=user).exists()

    # 2. Привязываем Telegram через страницу профиля -> /start l_<token>
    client.force_login(user)
    client.get("/accounts/telegram/connect/")
    link_session = TelegramAuthSession.objects.get(target_user=user, purpose=TelegramAuthSession.PURPOSE_LINK)
    process_telegram_update(_tg_msg(888003, f"/start l_{link_session.token}", username="timur_tg", message_id=20))
    assert TelegramProfile.objects.filter(user=user, telegram_id=888003).exists()
    client.logout()

    # 3. Запрашиваем сброс пароля по @telegram_username -> код приходит в Telegram
    req = client.post("/accounts/password-reset/", {"identifier": "@timur_tg"})
    assert req.status_code == 302 and req.url == "/accounts/password-reset/confirm/"
    otp_match = re.search(r"\b(\d{6})\b", sent[-1][1])
    assert otp_match is not None
    otp_code = otp_match.group(1)

    # Неверный код отклоняется
    bad_code = client.post(
        "/accounts/password-reset/confirm/",
        {
            "username": "timur_user",
            "code": "000000",
            "new_password1": "NewStrong9#",
            "new_password2": "NewStrong9#",
        },
    )
    assert bad_code.status_code == 200

    # Слабый новый пароль отклоняется даже с верным кодом
    weak_pw = client.post(
        "/accounts/password-reset/confirm/",
        {
            "username": "timur_user",
            "code": otp_code,
            "new_password1": "onlyletters",
            "new_password2": "onlyletters",
        },
    )
    assert weak_pw.status_code == 200

    # Верный код + сложный пароль -> успех
    ok = client.post(
        "/accounts/password-reset/confirm/",
        {
            "username": "timur_user",
            "code": otp_code,
            "new_password1": "NewStrong9#",
            "new_password2": "NewStrong9#",
        },
    )
    assert ok.status_code == 302 and ok.url == "/accounts/login/?reset=1"

    user.refresh_from_db()
    assert user.check_password("NewStrong9#")


@override_settings(TELEGRAM_WEBHOOK_SECRET="top-secret-123")
def test_telegram_webhook_secret_verification(client, monkeypatch):
    calls = []
    monkeypatch.setattr("apps.accounts.views.process_telegram_update", lambda payload: calls.append(payload))

    bad = client.post(
        "/api/telegram/webhook/wrong-secret/",
        data=json.dumps({"update_id": 1}),
        content_type="application/json",
    )
    assert bad.status_code == 403
    assert calls == []

    good = client.post(
        "/api/telegram/webhook/top-secret-123/",
        data=json.dumps({"update_id": 2}),
        content_type="application/json",
    )
    assert good.status_code == 200
    assert calls == [{"update_id": 2}]
