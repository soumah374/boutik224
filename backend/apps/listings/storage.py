"""Stockage d'objets derrière une petite interface (`ObjectStorage`).

Le reste du code n'importe jamais boto3 : changer de fournisseur S3 (AWS, Scaleway, MinIO...) ne
demande que des réglages ; changer de technologie demande une nouvelle implémentation de
l'interface et `MEDIA_STORAGE_BACKEND` (chemin importable).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Protocol

import boto3
from botocore.client import BaseClient
from botocore.config import Config
from botocore.exceptions import ClientError
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.utils.module_loading import import_string


class ObjectNotFoundError(Exception):
    pass


class ObjectTooLargeError(Exception):
    pass


class InvalidPrefixError(ValueError):
    """Préfixe de suppression refusé : seuls les préfixes propres à un média sont acceptés."""


class ObjectDeletionError(Exception):
    """Des objets n'ont pas pu être supprimés (liste `Errors` de `delete_objects`)."""

    def __init__(self, failures: tuple[tuple[str, str], ...] = ()) -> None:
        super().__init__(f"Suppression incomplète : {len(failures)} objet(s) non supprimé(s).")
        self.failures = failures


@dataclass(frozen=True)
class ObjectInfo:
    size: int
    content_type: str


@dataclass(frozen=True)
class PresignedPost:
    url: str
    fields: dict[str, str]


class ObjectStorage(Protocol):
    def presign_post(
        self, key: str, *, content_type: str, max_bytes: int, expires_in: int
    ) -> PresignedPost: ...

    def head(self, key: str) -> ObjectInfo | None: ...

    def get(self, key: str, *, max_bytes: int) -> bytes: ...

    def get_head(self, key: str, *, length: int) -> bytes: ...

    def put(self, key: str, data: bytes, *, content_type: str) -> None: ...

    def delete(self, key: str) -> None: ...

    def delete_prefix(self, prefix: str) -> None: ...

    def public_url(self, key: str) -> str: ...


_UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
# Seuls préfixes acceptés (construits par models.media_prefix / master_prefix).
_DELETABLE_PREFIX = re.compile(rf"media/{_UUID}/|masters/{_UUID}")
_NOT_FOUND_CODES = {"404", "NoSuchKey", "NotFound"}


def _is_not_found(error: ClientError) -> bool:
    return str(error.response.get("Error", {}).get("Code")) in _NOT_FOUND_CODES


class S3ObjectStorage:
    """Implémentation boto3. Deux clients : interne (appels serveur) et public (signature)."""

    def __init__(self) -> None:
        missing = [
            name
            for name in ("S3_BUCKET", "S3_REGION", "S3_ACCESS_KEY_ID", "S3_SECRET_ACCESS_KEY")
            if not getattr(settings, name)
        ]
        if missing:
            raise ImproperlyConfigured(f"Configuration S3 incomplète : {', '.join(missing)}.")
        self.bucket = settings.S3_BUCKET
        self._client = self._make_client(settings.S3_ENDPOINT_URL or None)
        public = settings.S3_PUBLIC_ENDPOINT_URL or settings.S3_ENDPOINT_URL or None
        self._signer = (
            self._client
            if public == (settings.S3_ENDPOINT_URL or None)
            else (self._make_client(public))
        )

    @staticmethod
    def _make_client(endpoint: str | None) -> BaseClient:
        return boto3.client(
            "s3",
            endpoint_url=endpoint,
            region_name=settings.S3_REGION,
            aws_access_key_id=settings.S3_ACCESS_KEY_ID,
            aws_secret_access_key=settings.S3_SECRET_ACCESS_KEY,
            config=Config(
                signature_version="s3v4",
                s3={"addressing_style": settings.S3_ADDRESSING_STYLE},
                connect_timeout=3,
                read_timeout=10,
                retries={"max_attempts": 3, "mode": "standard"},
            ),
        )

    def presign_post(
        self, key: str, *, content_type: str, max_bytes: int, expires_in: int
    ) -> PresignedPost:
        signed: dict[str, Any] = self._signer.generate_presigned_post(
            self.bucket,
            key,
            Fields={"Content-Type": content_type},
            Conditions=[
                {"Content-Type": content_type},
                ["content-length-range", 1, max_bytes],
            ],
            ExpiresIn=expires_in,
        )
        return PresignedPost(url=signed["url"], fields=dict(signed["fields"]))

    def head(self, key: str) -> ObjectInfo | None:
        try:
            meta = self._client.head_object(Bucket=self.bucket, Key=key)
        except ClientError as error:
            if _is_not_found(error):
                return None
            raise
        return ObjectInfo(size=int(meta["ContentLength"]), content_type=meta.get("ContentType", ""))

    def get(self, key: str, *, max_bytes: int) -> bytes:
        try:
            body = self._client.get_object(Bucket=self.bucket, Key=key)["Body"]
        except ClientError as error:
            if _is_not_found(error):
                raise ObjectNotFoundError(key) from error
            raise
        data: bytes = body.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise ObjectTooLargeError(key)
        return data

    def get_head(self, key: str, *, length: int) -> bytes:
        try:
            response = self._client.get_object(
                Bucket=self.bucket, Key=key, Range=f"bytes=0-{length - 1}"
            )
        except ClientError as error:
            if _is_not_found(error):
                raise ObjectNotFoundError(key) from error
            raise
        data: bytes = response["Body"].read(length)
        return data

    def put(self, key: str, data: bytes, *, content_type: str) -> None:
        self._client.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType=content_type)

    def delete(self, key: str) -> None:
        self._client.delete_object(Bucket=self.bucket, Key=key)

    def delete_prefix(self, prefix: str) -> None:
        """Supprime les objets d'un média (rejouable). Préfixes acceptés : `media/<uuid>/` et
        `masters/<uuid>` exacts, sinon `InvalidPrefixError` (jamais de suppression large).

        Toutes les pages sont traitées ; si `delete_objects` signale des échecs par objet, une
        `ObjectDeletionError` (clés et codes, sans message du fournisseur) est levée à la fin.
        """
        if not _DELETABLE_PREFIX.fullmatch(prefix):
            raise InvalidPrefixError("Préfixe de suppression refusé.")
        failures: list[tuple[str, str]] = []
        paginator = self._client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=self.bucket, Prefix=prefix):
            objects = [{"Key": item["Key"]} for item in page.get("Contents", [])]
            if not objects:
                continue
            response = self._client.delete_objects(
                Bucket=self.bucket, Delete={"Objects": objects, "Quiet": True}
            )
            failures += [
                (str(error.get("Key", "")), str(error.get("Code", "Unknown")))
                for error in response.get("Errors", [])
            ]
        if failures:
            raise ObjectDeletionError(tuple(failures))

    def public_url(self, key: str) -> str:
        return f"{str(settings.MEDIA_PUBLIC_BASE_URL).rstrip('/')}/{key}"


@lru_cache(maxsize=1)
def get_storage() -> ObjectStorage:
    backend = getattr(settings, "MEDIA_STORAGE_BACKEND", "apps.listings.storage.S3ObjectStorage")
    storage: ObjectStorage = import_string(backend)()
    return storage
