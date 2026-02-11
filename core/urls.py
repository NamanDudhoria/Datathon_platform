from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("health/", views.health, name="health"),
    path("event-ended/", views.event_ended, name="event_ended"),
    path("flags/", views.flags_page, name="flags"),
    path("progress/", views.progress_flags, name="progress_flags"),
    path("datasets/", views.dataset_list, name="dataset_list"),
    path("datasets/download/<str:filename>/", views.dataset_download, name="dataset_download"),
    path("code/", views.code_page, name="code"),
    path("participant/", views.participant_app, name="participant_app"),
    path("resources/", views.resources, name="resources"),
]
