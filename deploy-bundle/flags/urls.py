from django.urls import path

from . import views

urlpatterns = [
    path("flags/", views.flag_list),
    path("flags/progress/", views.progress_summary),
    path("flags/<str:code>/submit/", views.flag_submit),
    path("flags/submissions/", views.my_submissions),
    path("flags/submissions/<str:code>/", views.my_submissions),
]
