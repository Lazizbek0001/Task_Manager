from django.contrib import admin

from .models import OneFaceLink


@admin.register(OneFaceLink)
class OneFaceLinkAdmin(admin.ModelAdmin):
    list_display = ("user", "sub", "linked_at")
    search_fields = ("user__username", "sub")
