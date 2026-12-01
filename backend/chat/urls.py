from django.urls import path
from .views import (
    ConversationListCreateView,
    ConversationDetailView,
    MessageByIdView,
    MessageListCreateView,
    MessageSearchView,
    UnreadCountView,
    MessageUpdateDeleteView,
    MessageReactionView,
    MessagePinView,
    MessageForwadedView,
    MessageEditHistoryView,
    MessageBookmarkView,
    BookmarkedMessagesView,
    MessageAttachmentUploadView,
    MessageAttachmentDownloadView,
    LinkPreviewView
)

urlpatterns = [
    path("conversation/", ConversationListCreateView.as_view(), name="conversation-list-create"),
    path("conversations/<int:pk>/", ConversationDetailView.as_view(), name="conversation-detail"),
    path("conversations/<int:conversation_id>/messages/", MessageListCreateView.as_view(), name="message-list-create"),
    path("conversations/<int:conversation_id>/messages/search/", MessageSearchView.as_view(), name="message_search"),
    path("conversations/unread-counts/", UnreadCountView.as_view(), name="unread-counts"),
    path("conversations/<int:conversation_id>/messages/<int:message_id>/", MessageUpdateDeleteView.as_view(), name="message-update-delete"),
    path("conversations/<int:conversation_id>/messages/<int:message_id>/reactions/", MessageReactionView.as_view(), name="message-reactions"),
    path("conversations/<int:conversation_id>/messages/<int:message_id>/pin/", MessagePinView.as_view(), name="message-pin"),
    path("conversations/<int:conversation_id>/messages/<int:message_id>/forward/", MessageForwadedView.as_view(), name="message-forward"),
    path("conversations/<int:conversation_id>/messages/<int:message_id>/history/", MessageEditHistoryView.as_view(), name="message-edit-history"),
    path("conversations/<int:conversation_id>/messages/<int:message_id>/retrieve/", MessageByIdView.as_view(), name="message-by-id"),
    path("messages/<int:message_id>/bookmark/", MessageBookmarkView.as_view(), name="message-bookmark"),
    path("messages/<int:message_id>/attachments/", MessageAttachmentUploadView.as_view(), name="message-attachments"),
    path("attachments/<int:attachment_id>/download/", MessageAttachmentDownloadView.as_view(), name="message-attachment-download"),
    path("bookmarks/", BookmarkedMessagesView.as_view(), name="bookmarked-messages"),
    path("link-preview/", LinkPreviewView.as_view(), name="link-preview"),
]