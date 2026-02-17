"""S3/MinIO client for book file storage."""
import io
import uuid
from typing import BinaryIO

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from app.core.config import get_settings

settings = get_settings()

_s3 = None


def _get_s3():
    global _s3
    if _s3 is None:
        _s3 = boto3.client(
            "s3",
            endpoint_url=settings.S3_ENDPOINT_URL,
            aws_access_key_id=settings.S3_ACCESS_KEY,
            aws_secret_access_key=settings.S3_SECRET_KEY,
            region_name=settings.S3_REGION,
            config=Config(signature_version="s3v4"),
        )
    return _s3


def ensure_bucket() -> None:
    """Create bucket if it does not exist."""
    client = _get_s3()
    try:
        client.head_bucket(Bucket=settings.S3_BUCKET)
    except ClientError as e:
        if e.response["Error"]["Code"] == "404":
            client.create_bucket(Bucket=settings.S3_BUCKET)
        else:
            raise


def upload_book_file(
    user_id: int, book_id: uuid.UUID, file_data: BinaryIO, content_type: str = "application/epub+zip"
) -> str:
    """Upload book file to S3. Key: {user_id}/{book_id}.epub. Returns key."""
    key = f"{user_id}/{book_id}.epub"
    client = _get_s3()
    ensure_bucket()
    file_data.seek(0)
    client.upload_fileobj(
        file_data,
        settings.S3_BUCKET,
        key,
        ExtraArgs={"ContentType": content_type},
    )
    return key


def get_file_url(user_id: int, book_id: uuid.UUID) -> str:
    """Return S3 key for a book (for storage in DB)."""
    return f"{user_id}/{book_id}.epub"


def delete_book_file(user_id: int, book_id: uuid.UUID) -> None:
    """Delete book file from S3."""
    key = f"{user_id}/{book_id}.epub"
    client = _get_s3()
    try:
        client.delete_object(Bucket=settings.S3_BUCKET, Key=key)
    except ClientError:
        pass


def download_book_file(user_id: int, book_id: uuid.UUID) -> bytes:
    """Download book file from S3. Returns file bytes."""
    key = f"{user_id}/{book_id}.epub"
    client = _get_s3()
    buffer = io.BytesIO()
    client.download_fileobj(settings.S3_BUCKET, key, buffer)
    return buffer.getvalue()


class S3Client:
    """Thin wrapper for S3 operations."""

    upload_book_file = staticmethod(upload_book_file)
    get_file_url = staticmethod(get_file_url)
    delete_book_file = staticmethod(delete_book_file)
    download_book_file = staticmethod(download_book_file)
    ensure_bucket = staticmethod(ensure_bucket)


s3_client = S3Client()
