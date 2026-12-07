from django.contrib import admin
from django.utils import timezone

from .models import (
    CommunityMessage,
    CommunityProfile,
    CommunityRoom,
    ContactRequest,
    ForumCategory,
    ForumNotification,
    ForumReply,
    ForumReport,
    ForumTopic,
    PrivateConversation,
    Publication,
    PublicationAttachment,
    PublicationComment,
)


class PublicationAttachmentInline(admin.TabularInline):
    model = PublicationAttachment
    extra = 1


@admin.register(ContactRequest)
class ContactRequestAdmin(admin.ModelAdmin):
    list_display = ("name", "email", "subject", "created_at")
    list_filter = ("created_at",)
    search_fields = ("name", "email", "subject", "message")
    readonly_fields = ("created_at",)


@admin.register(Publication)
class PublicationAdmin(admin.ModelAdmin):
    list_display = ("title", "category", "is_published", "created_at")
    list_filter = ("is_published", "created_at")
    search_fields = ("title", "category", "content")
    inlines = (PublicationAttachmentInline,)


@admin.register(PublicationComment)
class PublicationCommentAdmin(admin.ModelAdmin):
    list_display = ("author_name", "publication", "created_at")
    list_filter = ("created_at",)
    search_fields = ("author_name", "body", "publication__title")
    readonly_fields = ("created_at",)


@admin.register(CommunityProfile)
class CommunityProfileAdmin(admin.ModelAdmin):
    list_display = ("nickname", "user", "created_at")
    search_fields = ("nickname", "user__username")
    readonly_fields = ("created_at",)
    exclude = ("session_key",)


@admin.register(CommunityRoom)
class CommunityRoomAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name", "description", "slug")


@admin.register(PrivateConversation)
class PrivateConversationAdmin(admin.ModelAdmin):
    list_display = ("participant_a", "participant_b", "created_at")
    search_fields = ("participant_a__nickname", "participant_b__nickname")
    readonly_fields = ("created_at",)
    list_select_related = ("participant_a", "participant_b")


@admin.register(CommunityMessage)
class CommunityMessageAdmin(admin.ModelAdmin):
    list_display = ("sender", "destination", "short_message", "created_at")
    list_filter = ("room", "created_at")
    search_fields = ("sender__nickname", "body", "room__name")
    readonly_fields = ("created_at", "voice_file_name")
    exclude = ("voice_message",)
    list_select_related = (
        "sender",
        "room",
        "conversation__participant_a",
        "conversation__participant_b",
    )

    @admin.display(description="destination")
    def destination(self, obj):
        return obj.room or obj.conversation

    @admin.display(description="message")
    def short_message(self, obj):
        return obj.body[:80] or "Message vocal"

    @admin.display(description="fichier vocal")
    def voice_file_name(self, obj):
        return obj.voice_message.name if obj.voice_message else "Aucun"


@admin.register(ForumCategory)
class ForumCategoryAdmin(admin.ModelAdmin):
    list_display = ("name_fr", "name_ar", "slug", "position", "is_active")
    list_editable = ("position", "is_active")
    search_fields = ("name_fr", "name_ar", "description_fr", "description_ar")
    prepopulated_fields = {"slug": ("name_fr",)}


@admin.register(ForumTopic)
class ForumTopicAdmin(admin.ModelAdmin):
    list_display = ("title", "category", "author", "is_hidden", "created_at")
    list_filter = ("category", "is_hidden", "created_at")
    search_fields = ("title", "body", "author__nickname")
    readonly_fields = ("created_at", "updated_at")
    list_select_related = ("category", "author")


@admin.register(ForumReply)
class ForumReplyAdmin(admin.ModelAdmin):
    list_display = (
        "topic",
        "author",
        "is_verified",
        "verified_by",
        "is_hidden",
        "created_at",
    )
    list_filter = ("is_verified", "is_hidden", "created_at")
    search_fields = ("body", "author__nickname", "topic__title")
    readonly_fields = ("created_at", "updated_at", "verified_at")
    list_select_related = ("topic", "author", "verified_by")

    def save_model(self, request, obj, form, change):
        if obj.is_verified:
            obj.verified_by = request.user
            obj.verified_at = timezone.now()
        else:
            obj.verified_by = None
            obj.verified_at = None
        super().save_model(request, obj, form, change)


@admin.register(ForumReport)
class ForumReportAdmin(admin.ModelAdmin):
    list_display = (
        "status",
        "reason",
        "reported_by",
        "topic",
        "reply",
        "created_at",
        "resolved_by",
    )
    list_filter = ("status", "reason", "created_at")
    search_fields = ("details", "reported_by__nickname", "topic__title")
    readonly_fields = (
        "reported_by",
        "topic",
        "reply",
        "reason",
        "details",
        "status",
        "created_at",
        "resolved_at",
        "resolved_by",
    )


@admin.register(ForumNotification)
class ForumNotificationAdmin(admin.ModelAdmin):
    list_display = ("recipient", "reply", "created_at", "read_at")
    list_filter = ("read_at", "created_at")
    search_fields = ("recipient__nickname", "reply__topic__title")
    readonly_fields = ("recipient", "reply", "created_at", "read_at")
