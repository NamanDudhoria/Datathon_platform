from django.contrib import admin

from .models import FocusEvent, SuspiciousActivity

admin.site.register(FocusEvent)
admin.site.register(SuspiciousActivity)
