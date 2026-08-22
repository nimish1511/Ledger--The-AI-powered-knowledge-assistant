"""S3-compatible object storage client (works against real AWS S3 or Supabase Storage's S3-compatible endpoint)."""
import uuid
from functools import lru_cache

import boto3
from botocore.client import Config

from app.core.config import settings


class StorageClient:
    def __init__(self):
        self._client = boto3.client(
            "s3",
            endpoint_url=settings.S3_ENDPOINT_URL or None,
            aws_access_key_id=settings.S3_ACCESS_KEY or None,
            aws_secret_access_key=settings.S3_SECRET_KEY or None,
            region_name=settings.S3_REGION,
            config=Config(signature_version="s3v4"),
        )
        self.bucket = settings.S3_BUCKET_NAME

    def upload_bytes(self, data: bytes, key_prefix: str, filename: str, content_type: str) -> str:
        key = f"{key_prefix}/{uuid.uuid4()}-{filename}"
        self._client.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType=content_type)
        return key

    def get_presigned_url(self, key: str, expires_in: int = 3600) -> str:
        return self._client.generate_presigned_url(
            "get_object", Params={"Bucket": self.bucket, "Key": key}, ExpiresIn=expires_in
        )

    def delete(self, key: str) -> None:
        self._client.delete_object(Bucket=self.bucket, Key=key)


@lru_cache
def get_storage_client() -> StorageClient:
    return StorageClient()
