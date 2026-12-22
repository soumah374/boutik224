import boto3
import pytest
from moto import mock_aws

from apps.listings import storage


@pytest.fixture
def s3(settings):
    """S3 simulé par moto (aucun accès réseau) avec le bucket de test créé."""
    with mock_aws():
        client = boto3.client(
            "s3",
            region_name=settings.S3_REGION,
            aws_access_key_id=settings.S3_ACCESS_KEY_ID,
            aws_secret_access_key=settings.S3_SECRET_ACCESS_KEY,
        )
        client.create_bucket(
            Bucket=settings.S3_BUCKET,
            CreateBucketConfiguration={"LocationConstraint": settings.S3_REGION},
        )
        storage.get_storage.cache_clear()
        yield client
    storage.get_storage.cache_clear()
