from django.contrib import admin

from documents.models import (
    Correspondent, Document, DocumentEvent, DocumentFile, DocumentRecipient, DocumentType,
    EdoCapability, Hashtag, RegistrationJournal,
)


@admin.register(DocumentType)
class DocumentTypeAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "organization", "is_active", "order")
    list_filter = ("is_active", "organization")


@admin.register(Correspondent)
class CorrespondentAdmin(admin.ModelAdmin):
    list_display = ("name", "organization", "inn", "is_active")
    search_fields = ("name", "inn")


@admin.register(Hashtag)
class HashtagAdmin(admin.ModelAdmin):
    list_display = ("name", "organization", "color")


@admin.register(RegistrationJournal)
class RegistrationJournalAdmin(admin.ModelAdmin):
    list_display = ("organization", "direction", "year", "prefix", "next_number")
    list_filter = ("direction", "year")


@admin.register(EdoCapability)
class EdoCapabilityAdmin(admin.ModelAdmin):
    list_display = ("profile", "is_registrar", "is_head", "is_controller", "can_sign")
    list_filter = ("is_registrar", "is_head", "is_controller", "can_sign")
    autocomplete_fields = ()


class DocumentFileInline(admin.TabularInline):
    model = DocumentFile
    extra = 0
    fields = ("original_name", "role", "version", "size", "sha256", "uploaded_by", "uploaded_at")
    readonly_fields = fields
    can_delete = False


class DocumentRecipientInline(admin.TabularInline):
    model = DocumentRecipient
    extra = 0
    fields = ("profile", "purpose", "sent_by", "sent_at", "first_seen_at", "acknowledged_at")
    readonly_fields = ("sent_at",)


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ("reg_code", "reg_date", "direction", "doc_type", "summary", "status", "execution_status", "organization")
    list_filter = ("direction", "status", "execution_status", "organization")
    search_fields = ("reg_code", "outgoing_number", "summary")
    readonly_fields = ("search_text", "created", "updated")
    inlines = [DocumentFileInline, DocumentRecipientInline]


@admin.register(DocumentEvent)
class DocumentEventAdmin(admin.ModelAdmin):
    list_display = ("document", "kind", "actor", "created")
    list_filter = ("kind",)
