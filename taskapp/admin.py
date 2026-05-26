from django.contrib import admin
from .models import Task, TaskAssignment, TaskAttachment, TaskComment
# Register your models here.

admin.site.register(Task)
admin.site.register(TaskAssignment)
admin.site.register(TaskAssignment)
admin.site.register(TaskComment)

