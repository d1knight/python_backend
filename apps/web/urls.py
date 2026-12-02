from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("healthz/", views.healthz, name="healthz"),
    path("m/<slug:slug>/", views.module_detail, name="module"),
    path("lesson/<slug:slug>/", views.lesson_detail, name="lesson"),
    path("accounts/login/", auth_views.LoginView.as_view(), name="login"),
    path("accounts/logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("accounts/register/", views.register, name="register"),
    # JSON API для интерактива
    path("api/exercise/<int:exercise_id>/hint/", views.exercise_hint, name="api_hint"),
    path("api/exercise/<int:exercise_id>/solution/", views.exercise_solution, name="api_solution"),
    path("api/exercise/<int:exercise_id>/check/", views.exercise_check, name="api_check"),
    path("api/lesson/<slug:slug>/quiz/start/", views.quiz_start, name="api_quiz_start"),
    path("api/quiz/<int:attempt_id>/answer/", views.quiz_answer, name="api_quiz_answer"),
]
