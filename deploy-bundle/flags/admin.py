from django.contrib import admin

from .models import Flag, FlagProgress, FlagSubmission


@admin.register(Flag)
class FlagAdmin(admin.ModelAdmin):
    list_display = ["code", "name", "event", "order", "is_active"]
    list_filter = ["event", "is_active"]


admin.site.register(FlagProgress)


@admin.register(FlagSubmission)
class FlagSubmissionAdmin(admin.ModelAdmin):
    list_display = ["id", "flag", "user", "team", "status", "score", "evaluated_at", "created_at"]
    list_filter = ["status", "flag", "evaluated_at"]
    search_fields = ["user__email", "user__username", "flag__code"]
    readonly_fields = ["created_at", "evaluated_at"]
    actions = ["approve_selected"]

    @admin.action(description="Approve selected (mark passed)")
    def approve_selected(self, request, queryset):
        from django.utils import timezone
        count = 0
        for submission in queryset.filter(status=FlagSubmission.Status.PENDING):
            submission.status = FlagSubmission.Status.PASSED
            submission.evaluated_at = timezone.now()
            submission.feedback = (submission.feedback or "").strip() or "Approved manually (backend review)."
            submission.save()
            FlagProgress.objects.get_or_create(flag=submission.flag, participant=submission.user)
            count += 1
        self.message_user(request, f"Approved {count} submission(s).")
