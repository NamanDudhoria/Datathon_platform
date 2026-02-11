from django.contrib import admin

from .models import Submission, ExecutionTrace

admin.site.register(Submission)
admin.site.register(ExecutionTrace)
