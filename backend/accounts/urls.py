from django.urls import path
from .views import (AdminBootstrapView, CurrentUserView, UserPresenceView,
                     UserPresenceSettingsView, UserBlockListCreateView, UserUnblockView,
                       UserSearchView, RegisterView)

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
    path(
        "blocks/",
        UserBlockListCreateView.as_view(),
        name="user-blocks"
    ),
    path(
        "blocks/<int:user_id>/",
        UserUnblockView.as_view(),
        name="user-unblock",
    ),
    path(
        "users/",
        UserSearchView.as_view(),
        name="user-search"
    ),
    path("register/",
         RegisterView.as_view(),
         name="register"
        )
]