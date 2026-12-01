from unittest.mock import patch, MagicMock

from django.test import TestCase
from rest_framework.test import APITestCase, APIClient
from rest_framework import status

from django.contrib.auth import get_user_model

from chat.views import (
    LinkMetadataParser,
    resolve_safe_preview_ip,
    fetch_link_metadata,
    resolve_preview_image_url
)

class LinkMetadataParserTest(TestCase):
    def test_extracts_page_title(self):
        parser = LinkMetadataParser()

        parser.feed("""
<html>
<head>
<title>Example Website</title>
</head>
</html>
""")

        self.assertEqual(parser.title.strip(), "Example Website")

    def test_extracts_open_graph_title(self):
        parser = LinkMetadataParser()

        parser.feed(
            """
<html>
<head>
<title>
Fallback Title
</title>
<meta property="og:title" content="Open Graph Title" />
</head>
</html>
"""
        )

        self.assertEqual(
            parser.title,
            "Open Graph Title"
        )


    def test_extracts_open_graph_description(self):
        parser = LinkMetadataParser()

        parser.feed("""
    <html>
    <head>
    <meta
    property="og:description"
    content="A sample description"
    >
    </head>
    </html>
    """)

        self.assertEqual(
            parser.description,
            "A sample description"
        )

    def test_extracts_open_graph_image(self):
        parser = LinkMetadataParser()

        parser.feed("""
    <html>
    <head>
    <meta property = "og:image"
    content = "https://example.com/image.png" 
    >
    </head>
    </html>
    """)

        self.assertEqual(
            parser.image,
            "https://example.com/image.png"
        )

    def test_extracts_twitter_metadata(self):
        parser = LinkMetadataParser()

        parser.feed(
            """
<html>
<head>
<meta 
name="twitter:title"
content="Twitter Title"
>
<meta name="twitter:description"
content="Twitter Description"
>

<meta
name="twitter:image"
content="https://example.com/twitter.png"
>
</head>
</html>
"""
        )

        self.assertEqual(
            parser.title,
            "Twitter Title"
        )

        self.assertEqual(
            parser.description,
            "Twitter Description"
        )

        self.assertEqual(
            parser.image,
            "https://example.com/twitter.png"
        )

    def test_extracts_standard_description(self):
        parser = LinkMetadataParser()

        parser.feed("""

<html>
<head>
<meta
name="description"
content="Standard HTML description"
>
</head>
</html>
""")
        self.assertEqual(
            parser.description,
            "Standard HTML description"
        )

    def test_open_graph_has_priority_over_twitter(self):
        parser = LinkMetadataParser()

        parser.feed("""
    <html>
    <head>
    <meta
    name="twitter:title"
    content="Twitter Title"
      >
      <meta
      property="og:title"
      content="Open Graph Title"
        >

        <meta
        name="twitter:description"
        content="Twitter Description"
        >

        <meta
        property="og:description"
        content="Open Graph Description"
          >
        
          <meta
          name="twitter:image"
          content="https://example.com/twitter.png"
          >

          <meta property="og:image" content="https://example.com/og.png">
    </head>
    </html>
""")
        self.assertEqual(
            parser.title,
            "Open Graph Title"
        )

        self.assertEqual(
            parser.description,
            "Open Graph Description"
        )

        self.assertEqual(
            parser.image,
            "https://example.com/og.png"
        )

    def test_twitter_metadata_has_priority_over_html_fallbacks(self):
        parser = LinkMetadataParser()

        parser.feed("""
<html>
<head>
<title> HTML Title </title>
<meta name="description" content="HTML Description" >
<meta name="twitter:title" content="Twitter Title">

<meta name="twitter:description" content="Twitter Description">
</head>
</html>
""")

        self.assertEqual(
            parser.title,
            "Twitter Title"
        )

        self.assertEqual(
            parser.description,
            "Twitter Description"
        )

    def test_handles_uppercase_htnl_tags_and_attributes(self):
        parser = LinkMetadataParser()

        parser.feed("""
<HTML>
<HEAD>
<META PROPERTY="OG:TITLE"
CONTENT="Uppercase Metadata"
 >
 <META PROPERTY = "OG:DESCRIPTION"
 CONTENT="Uppercase Description"
 >
</HEAD>
</HTML>
""")
        self.assertEqual(
            parser.title,
            "Uppercase Metadata"
        )

        self.assertEqual(
            parser.description,
            "Uppercase Description"
        )

    def test_first_valid_open_graph_metadata_wins(self):
        parser = LinkMetadataParser()

        parser.feed("""
<html>
<head>
<meta property="og:title" content="First Title" >
<meta property="og:title" content="Second Title" >
<meta property="og:image" content="https://example.com/first.png" >
<meta property="og:image" content="https://example.com/second.png">
</head>
</html>
""")
        self.assertEqual(parser.title, "First Title")
        self.assertEqual(parser.image, "https://example.com/first.png")

    def test_decodes_html_entities(self):
        parser = LinkMetadataParser()

        parser.feed("""
<html>
<head>
<title>Tom &amp; Jerry</title>
<meta property="og:description" content="Fish &amp; Chips">
</head>
</html>
""")
        self.assertEqual(parser.title, "Tom & Jerry")

        self.assertEqual(
            parser.description,
            "Fish & Chips"
        )

    def test_ignores_empty_metadata_values(self):
        parser = LinkMetadataParser()

        parser.feed("""
<html>
<head>
<meta property="og:title" content="">
<meta name="twitter:title" content="Twitter Title">
<meta property="og:description" content="Useful Description">
</head>
</html>

"""
        )

        self.assertEqual(
            parser.title,
            "Twitter Title"
        )

        self.assertEqual(
            parser.description,
            "Useful Description"
        )

class LinkPreviewSecurityTests(TestCase):
    def test_rejects_non_http_schemes(self):
        self.assertIsNone(
            resolve_safe_preview_ip("file:///etc/passwd")
        )

    def test_rejects_localhost(self):
        with patch(
            "chat.views.socket.getaddrinfo",
            return_value = [
                (
                    2,
                    1,
                    6,
                    "",
                    ("127.0.0.1", 80)
                )
            ]
        ):
            self.assertIsNone(
                resolve_safe_preview_ip("http://localhost/")
            )

class LinkPreviewEndpointTest(TestCase):

    def setUp(self):
        self.client = APIClient()
        User = get_user_model()

        self.user = User.objects.create_user(
            username="previewtester",
            password="StrongTestPassword123!"
        )

        self.client.force_authenticate(user=self.user)

    @patch("chat.views.fetch_link_metadata")
    @patch("chat.views.resolve_safe_preview_ip")

    def test_fetches_metadata_for_safe_url(
        self,
        mock_resolve_ip,
        mock_fetch_metadata
    ):
        mock_resolve_ip.return_value = "93.184.216.34"
        mock_fetch_metadata.return_value = {
            "title": "Example Page",
            "description": "Example description",
            "image": None
        }

        response = self.client.post(
            "/api/link-preview/",
            {"url": "https://example.com"},
            format="json"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["title"], "Example Page")
        mock_resolve_ip.assert_called_once()

        mock_fetch_metadata.assert_called_once_with(
            "https://example.com",
            "93.184.216.34"
        )

    @patch("chat.views.fetch_link_metadata")
    @patch("chat.views.resolve_safe_preview_ip")

    def test_rejects_unsafe_url(
        self,
        mock_resolve_ip,
        mock_fetch_metadata
    ):
        mock_resolve_ip.return_value = None

        response = self.client.post(
            "/api/link-preview/",
            {"url": "http://localhost"},
            format="json"
        )

        self.assertEqual(response.status_code, 400)

        mock_fetch_metadata.assert_not_called()

    def test_rejects_missing_url(self):
        response = self.client.post(
            "/api/link-preview/",
            {},
            format="json"
        )

        self.assertEqual(response.status_code, 400)

class LinkPreviewResponseSecurityTest(TestCase):
    def setUp(self):
        self.url = "https://example.com"
        self.validated_ip = "93.184.216.34"

    @patch("chat.views.PinnedHTTPSConnection")
    def test_rejects_non_html_content_type(self, mock_connection_class):
        mock_connection = mock_connection_class.return_value
        mock_response = MagicMock()
        mock_response.status = 200
        mock_response.getheader.return_value = "application/json"
        mock_connection.getresponse.return_value = mock_response

        with self.assertRaises(ValueError):
            fetch_link_metadata(
                self.url,
                self.validated_ip
            )

            mock_connection.close.assert_called_once()

    @patch("chat.views.PinnedHTTPSConnection")
    def test_rejects_oversized_content_length(self, mock_connection_class):
        mock_connection = mock_connection_class.return_value
        mock_response = MagicMock()
        mock_response.status = 200
        mock_response.getheader.side_effect = [
            "text/html",
            "1000001"
        ]

        mock_connection.getresponse.return_value = mock_response

        with self.assertRaises(ValueError):
            fetch_link_metadata(
                self.url,
                self.validated_ip
            )

        mock_connection.close.assert_called()

    @patch("chat.views.PinnedHTTPSConnection")
    def test_rejects_oversized_body(self, mock_connection_class):
        mock_connection = mock_connection_class.return_value
        mock_response = MagicMock()
        mock_response.status = 200
        mock_response.getheader.side_effect = [
            "text/html",
            None
        ]

        mock_response.read.return_value = b"A" * 1_000_001

        mock_connection.getresponse.return_value = mock_response

        with self.assertRaises(ValueError):
            fetch_link_metadata(
                self.url,
                self.validated_ip
            )

        mock_connection.close.assert_called()

class LinkPreviewImageURLTests(TestCase):
    def setUp(self):
        self.page_url = "https://example.com/articles/page"

    def test_accepts_absolute_image_url(self):
        result = resolve_preview_image_url(
            self.page_url,
            "https://cdn.example.com/image.png"
        )

        self.assertEqual(
            result,
            "https://cdn.example.com/image.png"
        )

    def test_resolves_relative_image_url(self):
        result = resolve_preview_image_url(
            self.page_url,
            "../images/preview.png"
        )

        self.assertEqual(
            result,
            "https://example.com/images/preview.png"
        )

    def test_resolves_protocal_related_image_url(self):
        result = resolve_preview_image_url(
            self.page_url,
            "//cdn.example.com/image.png"
        )

        self.assertEqual(
            result,
            "https://cdn.example.com/image.png"
        )

    def test_rejects_javascript_image_url(self):
        result = resolve_preview_image_url(
            self.page_url,
            "javascript:alert(1)"
        )

        self.assertIsNone(result)

    def  test_rejects_file_image_url(self):
        result = resolve_preview_image_url(
            self.page_url,
            "file:///etc/passwd"
        )

        self.assertIsNone(result)

    def test_rejects_image_url_with_credentials(self):
        result = resolve_preview_image_url(
            self.page_url,
            "https://user:password@example.com/image.png"
        )

        self.assertIsNone(result)

    def test_rejects_non_standard_port(self):
        result = resolve_preview_image_url(
            self.page_url,
            "https://example.com:8080/image.png"
        )

        self.assertIsNone(result)

    def test_returns_none_for_empty_image(self):
        result = resolve_preview_image_url(
            self.page_url,
            ""
        )

        self.assertIsNone(result)
        