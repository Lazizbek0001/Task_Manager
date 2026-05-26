from django.contrib import admin
from .models import Branch, Organization
# Register your models here.

admin.site.register(Organization)
admin.site.register(Branch)
