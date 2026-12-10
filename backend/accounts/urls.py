from django.urls import path
from .views import AdminBootstrapView, CurrentUserView, UserPresenceView, UserPresenceSettingsView

urlpatterns = [
    path(
        "bootstrap-admin/",
        AdminBootstrapView.as_view(),
        name="bootstrap-admin"
    ),
    path(
        "me/",
        CurrentUserView.as_view(),
        name="current-user"
    ),
    path(
        "presence/",
        UserPresenceView.as_view(),
        name="user-presence"
    ),
    path(
        "presence/settings/",
        UserPresenceSettingsView.as_view(),
        name="user-presence-settings"
    ),
]