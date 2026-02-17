"""Unit tests: task_post_diary_to_instagram sends caption and image to Instagram API."""
import uuid
from unittest.mock import MagicMock, patch

# Module under test
from app.tasks import diary_tasks


def test_task_post_diary_to_instagram_sends_text_and_image_to_instagram():
    """task_post_diary_to_instagram builds caption from entry, gets image URL, calls Instagram media and media_publish."""
    entry_id = uuid.uuid4()
    event_title = "A rainy day"
    text_content = "I stayed home and read a book."
    image_url = "https://example.com/entry.png"
    expected_caption = "A rainy day\n\nI stayed home and read a book."
    jpeg_url = "https://storage.example/entry-ig.jpg"
    creation_id = "creation_123"
    ig_user_id = "ig_user_456"
    access_token = "test_token"

    fake_entry = MagicMock()
    fake_entry.id = entry_id
    fake_entry.event_title = event_title
    fake_entry.text_content = text_content
    fake_entry.image_url = image_url

    mock_db = MagicMock()
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = fake_entry
    mock_db.execute.return_value = mock_result
    mock_db.close = MagicMock()

    with (
        patch.object(diary_tasks, "settings") as mock_settings,
        patch(
            "app.tasks.diary_tasks._get_sync_session",
            return_value=mock_db,
        ),
        patch(
            "app.tasks.diary_tasks._ensure_jpeg_url_for_instagram",
            return_value=jpeg_url,
        ),
        patch(
            "app.tasks.diary_tasks._instagram_create_container",
            return_value=creation_id,
        ) as mock_create,
        patch(
            "app.tasks.diary_tasks._instagram_publish",
        ) as mock_publish,
    ):
        mock_settings.INSTAGRAM_ENABLED = True
        mock_settings.INSTAGRAM_USER_ID = ig_user_id
        mock_settings.INSTAGRAM_ACCESS_TOKEN = access_token

        diary_tasks.task_post_diary_to_instagram.apply(args=(str(entry_id),))

    mock_create.assert_called_once_with(
        ig_user_id, access_token, jpeg_url, expected_caption
    )
    mock_publish.assert_called_once_with(ig_user_id, access_token, creation_id)


def test_task_post_diary_to_instagram_makes_instagram_api_requests():
    """task_post_diary_to_instagram performs POST to .../media and .../media_publish."""
    entry_id = uuid.uuid4()
    fake_entry = MagicMock()
    fake_entry.id = entry_id
    fake_entry.event_title = "Title"
    fake_entry.text_content = "Body"
    fake_entry.image_url = "https://example.com/img.png"

    mock_db = MagicMock()
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = fake_entry
    mock_db.execute.return_value = mock_result
    mock_db.close = MagicMock()

    media_requests = []
    publish_requests = []

    class RecordingClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def post(self, url, params=None, **kwargs):
            params = params or {}
            if "/media_publish" in url:
                publish_requests.append((url, params))
                resp = MagicMock()
                resp.raise_for_status = MagicMock()
                return resp
            if "/media" in url and "media_publish" not in url:
                media_requests.append((url, params))
                resp = MagicMock()
                resp.raise_for_status = MagicMock()
                resp.json.return_value = {"id": "creation_xyz"}
                return resp
            raise ValueError(f"Unexpected URL: {url}")

    with (
        patch.object(diary_tasks, "settings") as mock_settings,
        patch(
            "app.tasks.diary_tasks._get_sync_session",
            return_value=mock_db,
        ),
        patch(
            "app.tasks.diary_tasks._ensure_jpeg_url_for_instagram",
            return_value="https://storage/ig.jpg",
        ),
        patch("app.tasks.diary_tasks.httpx.Client", RecordingClient),
    ):
        mock_settings.INSTAGRAM_ENABLED = True
        mock_settings.INSTAGRAM_USER_ID = "ig123"
        mock_settings.INSTAGRAM_ACCESS_TOKEN = "tok"

        diary_tasks.task_post_diary_to_instagram.apply(args=(str(entry_id),))

    assert len(media_requests) == 1
    url_media, params_media = media_requests[0]
    assert "graph.instagram.com" in url_media
    assert "/media" in url_media
    assert "media_publish" not in url_media
    assert "image_url" in params_media
    assert params_media["image_url"] == "https://storage/ig.jpg"
    assert "caption" in params_media
    assert params_media["caption"] == "Title\n\nBody"
    assert "access_token" in params_media

    assert len(publish_requests) == 1
    url_pub, params_pub = publish_requests[0]
    assert "media_publish" in url_pub
    assert params_pub.get("creation_id") == "creation_xyz"
    assert "access_token" in params_pub


def test_task_post_diary_to_instagram_skipped_when_instagram_disabled():
    """task_post_diary_to_instagram does nothing when INSTAGRAM_ENABLED is False."""
    entry_id = uuid.uuid4()
    with (
        patch.object(diary_tasks, "settings") as mock_settings,
        patch(
            "app.tasks.diary_tasks._get_sync_session",
        ) as mock_session,
        patch(
            "app.tasks.diary_tasks._ensure_jpeg_url_for_instagram",
        ) as mock_ensure,
        patch(
            "app.tasks.diary_tasks._instagram_create_container",
        ) as mock_create,
    ):
        mock_settings.INSTAGRAM_ENABLED = False
        mock_settings.INSTAGRAM_USER_ID = "ig"
        mock_settings.INSTAGRAM_ACCESS_TOKEN = "tok"

        diary_tasks.task_post_diary_to_instagram.apply(args=(str(entry_id),))

        mock_session.assert_not_called()
        mock_ensure.assert_not_called()
        mock_create.assert_not_called()
