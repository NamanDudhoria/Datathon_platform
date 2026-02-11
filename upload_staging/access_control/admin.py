from django.contrib import admin

from .models import IPRange, AccessLog, SessionLog

admin.site.register(IPRange)
admin.site.register(AccessLog)
admin.site.register(SessionLog)
