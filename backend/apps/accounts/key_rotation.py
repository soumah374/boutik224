"""Rotation des clés de chiffrement et des empreintes (BE-010-a).

Opérations d'exploitation, appelées par les commandes `rotate_encryption_keys` et
`rebuild_phone_hashes` :

- `rotate_encrypted_fields` : rechiffre avec la clé PRINCIPALE de `FIELD_ENCRYPTION_KEYS` toutes
  les colonnes chiffrées (champs marqués `encrypted_at_rest`) ;
- `rebuild_phone_hashes` : recalcule `User.phone_hash` avec la `BLIND_INDEX_KEY` courante.

Principes : lecture par lots par clé primaire croissante (jamais la table entière en mémoire),
une transaction par lot (lignes verrouillées `FOR UPDATE`), écriture en SQL direct (ni `save()`
ni signaux : `phone_verified_at` et les autres colonnes ne bougent pas), idempotence (une ligne
déjà à jour n'est pas réécrite), `dry_run` sans aucune écriture. Les comptes rendus ne contiennent
que des compteurs et des identifiants internes : jamais de numéro, de jeton ni de clé.
"""

from __future__ import annotations

import hashlib
import hmac
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from django.apps import apps
from django.db import IntegrityError, connection, transaction

from apps.core import crypto

from .email_address import EmailAddressError, email_lookup_key
from .models import User

DEFAULT_BATCH_SIZE = 500


@dataclass
class Report:
    label: str
    scanned: int = 0
    done: int = 0  # lignes réécrites (ou à réécrire en simulation)
    up_to_date: int = 0
    unreadable_ids: list[int] = field(default_factory=list)
    collision_ids: list[int] = field(default_factory=list)
    unexpected: int = 0


def _col(model_field: Any) -> str:
    return str(model_field.column)


def _quote(name: str) -> str:
    return connection.ops.quote_name(name)


def _for_each_batch(
    table: str,
    pk_column: str,
    columns: list[str],
    where: str,
    batch_size: int,
    lock: bool,
    handler: Callable[[Any, list[tuple[Any, ...]]], None],
) -> None:
    """Appelle `handler(cursor, rows)` pour chaque lot, dans une transaction par lot."""
    selected = ", ".join(_quote(c) for c in [pk_column, *columns])
    sql = (
        f"SELECT {selected} FROM {_quote(table)} "  # noqa: S608  # nosec B608
        f"WHERE {_quote(pk_column)} > %s AND {where} "
        f"ORDER BY {_quote(pk_column)} LIMIT %s" + (" FOR UPDATE" if lock else "")
    )
    last = 0
    while True:
        with transaction.atomic(), connection.cursor() as cursor:
            cursor.execute(sql, [last, batch_size])
            rows = cursor.fetchall()
            if not rows:
                return
            handler(cursor, rows)
        last = rows[-1][0]


# ------------------------------------------------------------------ rotation du chiffrement
def encrypted_columns() -> list[tuple[Any, Any]]:
    """(modèle, champ) de tous les champs chiffrés au repos."""
    return [
        (model, f)
        for model in apps.get_models()
        for f in model._meta.concrete_fields
        if getattr(f, "encrypted_at_rest", False)
    ]


def rotate_encrypted_fields(*, dry_run: bool, batch_size: int = DEFAULT_BATCH_SIZE) -> list[Report]:
    reports = []
    for model, model_field in encrypted_columns():
        meta = model._meta
        pk_column, column = _col(meta.pk), _col(model_field)
        table = meta.db_table
        report = Report(label=f"{meta.label}.{model_field.name}")

        def handler(
            cursor: Any,
            rows: list[tuple[Any, ...]],
            *,
            report: Report = report,
            table: str = table,
            pk_column: str = pk_column,
            column: str = column,
        ) -> None:
            for pk, token in rows:
                report.scanned += 1
                if crypto.is_encrypted_with_primary_key(token):
                    report.up_to_date += 1
                    continue
                try:
                    fresh = crypto.reencrypt(token)
                except crypto.DecryptionError:
                    report.unreadable_ids.append(pk)
                    continue
                report.done += 1
                if not dry_run:
                    cursor.execute(
                        f"UPDATE {_quote(table)} SET {_quote(column)} = %s "  # noqa: S608  # nosec B608
                        f"WHERE {_quote(pk_column)} = %s",
                        [fresh, pk],
                    )

        _for_each_batch(
            table,
            pk_column,
            [column],
            f"{_quote(column)} IS NOT NULL",
            batch_size,
            lock=not dry_run,
            handler=handler,
        )
        reports.append(report)
    return reports


# ------------------------------------------------------------------ recalcul des empreintes
def _hmac(key: str, value: str) -> str:
    return hmac.new(key.encode(), value.encode(), hashlib.sha256).hexdigest()


def rebuild_phone_hashes(
    *, dry_run: bool, batch_size: int = DEFAULT_BATCH_SIZE, old_key: str | None = None
) -> Report:
    """Recalcule `phone_hash` avec la clé courante.

    La clé précédente (`old_key`, facultative) ne sert qu'à signaler les empreintes qui ne
    correspondent ni à l'ancienne ni à la nouvelle clé (`unexpected`) : ces lignes sont tout de
    même recalculées depuis le numéro déchiffré. Une collision d'unicité laisse la ligne intacte
    et est signalée (identifiant seul) ; le reste du lot continue.
    """
    meta = User._meta
    table, pk_column = meta.db_table, _col(meta.pk)
    hash_col = _col(meta.get_field("phone_hash"))
    phone_col = _col(meta.get_field("phone"))
    report = Report(label=f"{meta.label}.phone_hash")

    def expected_hash(pk: int, token: str | None) -> tuple[str, str | None] | None:
        """(nouvelle empreinte, ancienne empreinte attendue) ; None si le numéro est illisible."""
        if token is None:  # compte anonymisé : empreinte dérivée de l'identifiant interne
            plain = f"anonymized:{pk}"
        else:
            try:
                plain = crypto.decrypt(token)
            except crypto.DecryptionError:
                return None
        return crypto.blind_index(plain), (_hmac(old_key, plain) if old_key else None)

    def handler(cursor: Any, rows: list[tuple[Any, ...]]) -> None:
        for pk, token, stored in rows:
            report.scanned += 1
            computed = expected_hash(pk, token)
            if computed is None:
                report.unreadable_ids.append(pk)
                continue
            new_hash, old_hash = computed
            if stored == new_hash:
                report.up_to_date += 1
                continue
            if old_key and stored != old_hash:
                report.unexpected += 1
            _write_hash(cursor, pk, new_hash)

    def _write_hash(cursor: Any, pk: int, new_hash: str) -> None:
        if dry_run:
            cursor.execute(
                f"SELECT 1 FROM {_quote(table)} "  # noqa: S608  # nosec B608
                f"WHERE {_quote(hash_col)} = %s AND {_quote(pk_column)} <> %s",
                [new_hash, pk],
            )
            if cursor.fetchone():
                report.collision_ids.append(pk)
            else:
                report.done += 1
            return
        try:
            with transaction.atomic():
                cursor.execute(
                    f"UPDATE {_quote(table)} SET {_quote(hash_col)} = %s "  # noqa: S608  # nosec B608
                    f"WHERE {_quote(pk_column)} = %s",
                    [new_hash, pk],
                )
        except IntegrityError:
            report.collision_ids.append(pk)
        else:
            report.done += 1

    _for_each_batch(
        table,
        pk_column,
        [phone_col, hash_col],
        "TRUE",
        batch_size,
        lock=not dry_run,
        handler=handler,
    )
    return report


def rebuild_email_hashes(*, dry_run: bool, batch_size: int = DEFAULT_BATCH_SIZE) -> Report:
    """Recalcule `email_hash` (BE-014-a). Mêmes garanties que pour les numéros."""
    meta = User._meta
    table, pk_column = meta.db_table, _col(meta.pk)
    hash_col = _col(meta.get_field("email_hash"))
    email_col = _col(meta.get_field("email"))
    report = Report(label=f"{meta.label}.email_hash")

    def handler(cursor: Any, rows: list[tuple[Any, ...]]) -> None:
        for pk, token, stored in rows:
            report.scanned += 1
            try:
                new_hash = crypto.blind_index(email_lookup_key(crypto.decrypt(token)))
            except (crypto.DecryptionError, EmailAddressError):
                report.unreadable_ids.append(pk)
                continue
            if stored == new_hash:
                report.up_to_date += 1
                continue
            cursor.execute(
                f"SELECT 1 FROM {_quote(table)} "  # noqa: S608  # nosec B608
                f"WHERE {_quote(hash_col)} = %s AND {_quote(pk_column)} <> %s",
                [new_hash, pk],
            )
            if cursor.fetchone():
                report.collision_ids.append(pk)
                continue
            if not dry_run:
                try:
                    with transaction.atomic():
                        cursor.execute(
                            f"UPDATE {_quote(table)} SET {_quote(hash_col)} = %s "  # noqa: S608  # nosec B608
                            f"WHERE {_quote(pk_column)} = %s",
                            [new_hash, pk],
                        )
                except IntegrityError:
                    report.collision_ids.append(pk)
                    continue
            report.done += 1

    _for_each_batch(
        table,
        pk_column,
        [email_col, hash_col],
        f"{_quote(email_col)} IS NOT NULL",
        batch_size,
        lock=not dry_run,
        handler=handler,
    )
    return report
