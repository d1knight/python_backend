from django.contrib.auth import views as auth_views
from django.urls import path

from apps.accounts import views as accounts_views

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("healthz/", views.healthz, name="healthz"),
    path("m/<slug:slug>/", views.module_detail, name="module"),
    path("lesson/<slug:slug>/", views.lesson_detail, name="lesson"),
    path("accounts/login/", accounts_views.login_view, name="login"),
    path("accounts/logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("accounts/register/", accounts_views.register_view, name="register"),
    path("accounts/telegram/start/", accounts_views.telegram_login_start, name="telegram_login_start"),
    path("accounts/telegram/wait/<str:token>/", accounts_views.telegram_wait, name="telegram_wait"),
    path("accounts/telegram/connect/", accounts_views.telegram_connect, name="telegram_connect"),
    path("accounts/password-reset/", accounts_views.password_reset_request, name="password_reset_request"),
    path("accounts/password-reset/confirm/", accounts_views.password_reset_confirm, name="password_reset_confirm"),
    path("api/auth/telegram/poll/<str:token>/", accounts_views.telegram_poll, name="telegram_poll"),
    path("api/auth/telegram/link-status/", accounts_views.telegram_link_status, name="telegram_link_status"),
    path("api/telegram/webhook/<str:secret>/", accounts_views.telegram_webhook, name="telegram_webhook"),
    # JSON API для интерактива
    path("api/exercise/<int:exercise_id>/hint/", views.exercise_hint, name="api_hint"),
    path("api/exercise/<int:exercise_id>/solution/", views.exercise_solution, name="api_solution"),
    path("api/exercise/<int:exercise_id>/check/", views.exercise_check, name="api_check"),
    path("api/lesson/<slug:slug>/quiz/start/", views.quiz_start, name="api_quiz_start"),
    path("api/quiz/<int:attempt_id>/answer/", views.quiz_answer, name="api_quiz_answer"),
]
