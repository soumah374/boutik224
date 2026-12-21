"""Étape 2/3 : username (téléphone saisi comme identifiant) -> téléphone chiffré + empreinte.

Tout ou rien : si un username n'est pas un mobile guinéen valide, ou si deux usernames
désignent le même numéro, la migration s'arrête AVANT toute écriture avec un message
explicite (sans écho des valeurs) ; corriger les comptes puis relancer. Aucune perte de données.
Retour arrière : le numéro E.164 redevient le username.
"""

from django.db import migrations

from apps.accounts.phone import PhoneNumberError, normalize_phone
from apps.core.crypto import blind_index


def usernames_to_phones(apps, schema_editor):
    User = apps.get_model("accounts", "User")
    db = schema_editor.connection.alias
    planned: dict[int, str] = {}
    invalid = 0
    for pk, username in User.objects.using(db).values_list("pk", "username"):
        try:
            planned[pk] = normalize_phone(username)
        except PhoneNumberError:
            invalid += 1
    if invalid:
        raise RuntimeError(
            f"{invalid} compte(s) ont un username qui n'est pas un mobile guinéen valide : "
            "corriger ou supprimer ces comptes avant de migrer (aucune donnée modifiée)."
        )
    if len(set(planned.values())) != len(planned):
        raise RuntimeError(
            "Plusieurs comptes désignent le même numéro une fois normalisé : "
            "fusionner ou supprimer les doublons avant de migrer (aucune donnée modifiée)."
        )
    for pk, phone in planned.items():
        User.objects.using(db).filter(pk=pk).update(phone=phone, phone_hash=blind_index(phone))


def phones_to_usernames(apps, schema_editor):
    User = apps.get_model("accounts", "User")
    db = schema_editor.connection.alias
    for pk, phone in list(User.objects.using(db).values_list("pk", "phone")):
        if phone:
            User.objects.using(db).filter(pk=pk).update(username=phone)


class Migration(migrations.Migration):
    dependencies = [("accounts", "0002_phone_identity_fields")]

    operations = [migrations.RunPython(usernames_to_phones, phones_to_usernames)]
