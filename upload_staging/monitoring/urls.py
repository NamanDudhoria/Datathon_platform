from django.urls import path

from . import views

urlpatterns = [
    path("focus/", views.focus_event, name="focus_event"),
]
