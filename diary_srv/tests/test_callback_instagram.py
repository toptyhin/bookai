"""Tests: on image_done callback, task_post_diary_to_instagram.delay is enqueued."""
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


def test_image_done_callback_enqueues_instagram_task(
    client, internal_api_headers, mock_get_db
):
    """POST /internal/callback with image_done calls task_post_diary_to_instagram.delay(entry_id)."""
    entry_id = uuid.uuid4()
    diary_id = uuid.uuid4()
    image_url = "https://example.com/img.png"

    fake_entry = MagicMock()
    fake_entry.id = entry_id
    fake_entry.diary_id = diary_id

    fake_diary = MagicMock()
    fake_diary.status = "completed"
    fake_diary.entries = []

    with (
        patch(
            "app.api.endpoints.internal.diary_entry_repository.get_by_id",
            new_callable=AsyncMock,
            return_value=fake_entry,
        ),
        patch(
            "app.api.endpoints.internal.diary_entry_repository.set_image",
            new_callable=AsyncMock,
            return_value=fake_entry,
        ),
        patch(
            "app.api.endpoints.internal.diary_repository.get_by_id",
            new_callable=AsyncMock,
            return_value=fake_diary,
        ),
        patch(
            "app.api.endpoints.internal.task_post_diary_to_instagram"
        ) as mock_task,
    ):
        mock_task.delay = MagicMock()

        response = client.post(
            "/internal/callback",
            json={
                "event_type": "image_done",
                "entry_id": str(entry_id),
                "image_url": image_url,
            },
            headers=internal_api_headers,
        )

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    mock_task.delay.assert_called_once_with(str(entry_id))
