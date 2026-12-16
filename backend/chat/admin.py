from django.contrib import admin
from .models import (Conversation, Message, MessageRead, ScheduledMessage, MessageReport, Story
)

# Register your models here.
@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):

    list_display = [
        "id",
        "name",
        "created_at",
        "updated_at"
    ]

    search_fields = ["name"]
    filter_horizontal = ("participants",)

@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = [
        "id",
        "conversation",
        "sender",
        "created_at"
    ]

    search_fields = ["content"]

    list_filter = ["created_at"]



@admin.register(MessageReport)
class MessageReportAdmin(admin.ModelAdmin):

    list_display = [
        "id",
        "message",
        "reporter",
        "reason",
        "status",
        "created_at",
        "reviewed_by"
    ]

    list_filter = [
        "status",
        "reason",
        "created_at"
    ]

    search_fields = [
        "message__content",
        "reporter__username",
        "review_note"
    ]

    readonly_fields = [
        "message",
        "reporter",
        "reason",
        "explanation",
        "created_at"
    ]

    ordering = ["-created_at"]


admin.site.register(MessageRead)

admin.site.register(ScheduledMessage)

admin.site.register(Story)

