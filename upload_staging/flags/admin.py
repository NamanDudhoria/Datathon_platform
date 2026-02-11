from django.contrib import admin

from .models import Flag, FlagProgress, FlagSubmission

@admin.register(Flag)
class FlagAdmin(admin.ModelAdmin):
    list_display = ["code", "name", "event", "order", "is_active"]
    list_filter = ["event", "is_active"]

admin.site.register(FlagProgress)
admin.site.register(FlagSubmission)
