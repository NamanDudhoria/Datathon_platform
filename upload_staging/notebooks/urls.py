from django.urls import path

from . import views

urlpatterns = [
    path("datasets/<str:filename>/", views.dataset_file),
    path("team/current/", views.current_team),
    path("team/notebook/download/", views.notebook_download),
    path("team/notebook/content/", views.notebook_content),
    path("team/notebook/presence/", views.notebook_presence),
    path("team/7pm-zip/", views.download_7pm_zip),
]
