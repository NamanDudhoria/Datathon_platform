from django.contrib import admin

from .models import NotebookPresence, NotebookSession, TeamNotebook

admin.site.register(NotebookSession)
admin.site.register(TeamNotebook)
admin.site.register(NotebookPresence)
