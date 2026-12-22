"""Règle de cycle de vie du stockage de développement : `uploads/` purgé après 24 h."""

import re
from pathlib import Path

import yaml
from django.conf import settings


def init_script() -> str:
    compose = yaml.safe_load((Path(settings.BASE_DIR) / "compose.yaml").read_text())
    return "\n".join(compose["services"]["minio-init"]["entrypoint"])


def test_minio_init_expires_uploads_after_one_day():
    script = init_script()
    assert re.search(r"mc ilm rule add\b[^\n]*--prefix uploads/[^\n]*--expire-days 1\b", script)


def test_the_rule_is_idempotent_and_never_targets_public_or_master_objects():
    script = init_script()
    # relancer l'init ne duplique pas la règle : on ne l'ajoute que si elle n'existe pas encore
    assert re.search(r"mc ilm rule ls [^\n]*\| grep -q [^\n]*\|\| mc ilm rule add", script)
    assert script.count("mc ilm rule add") == 1
    assert "--prefix media/" not in script
    assert "--prefix masters/" not in script
