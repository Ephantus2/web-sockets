from django.contrib import admin
from .models import UserPresence, UserBlock

# Register your models here.

@admin.register(UserPresence)
class UserPresenceAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "last_seen",
        "online_visibility",
        "last_seen_visibility",
        "updated_at"
    )

    search_fields = (
        "user__username",
        "user__email",
    )

    list_filter = (
        "online_visibility",
        "last_seen_visibility",
    )

    readonly_fields = (
        "last_seen",
        "updated_at"
    )

admin.site.register(UserBlock)