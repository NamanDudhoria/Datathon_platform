"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.0/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.shortcuts import redirect
from django.urls import include, path

from accounts.views import signup_success, team_signup

def redirect_login(request):
    """Redirect /login/ to /accounts/login/ (preserves query string)."""
    qs = request.META.get("QUERY_STRING", "")
    return redirect("/accounts/login/" + ("?" + qs if qs else ""), permanent=False)

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("core.urls")),
    path("login/", redirect_login),
    path("accounts/signup/", team_signup, name="signup"),
    path("accounts/signup/success/", signup_success, name="signup_success"),
    path("accounts/", include("django.contrib.auth.urls")),
    path("api/monitoring/", include("monitoring.urls")),
    path("api/", include("notebooks.urls")),
    path("api/", include("flags.urls")),
]
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
