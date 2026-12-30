"""BE-015-a (M2) : les consommateurs RGPD sont enregistrés au démarrage de l'application.

Vérifié dans un processus neuf : le registre du processus de test, que d'autres tests vident ou
remplissent par leurs propres imports, ne prouverait rien, et n'est pas touché.
"""

import json
import subprocess
import sys

from django.conf import settings

_PROBE = """
import json, django
django.setup()
from apps.core.events import handlers_for
print(json.dumps([f"{h.__module__}.{h.__name__}" for h in handlers_for("account.anonymized")]))
"""


def test_the_gdpr_consumers_are_registered_at_startup():
    done = subprocess.run(  # noqa: S603 - interpréteur courant, code constant
        [sys.executable, "-c", _PROBE],
        cwd=settings.BASE_DIR,
        env=None,
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    assert sorted(json.loads(done.stdout.splitlines()[-1])) == [
        "apps.ambassadors.events.on_account_anonymized",
        "apps.core.notifications.handlers.on_account_anonymized",
        "apps.listings.events.on_account_anonymized",
        "apps.loyalty.events.on_account_anonymized",
        "apps.shops.events.on_account_anonymized",
        "apps.trust.events.on_account_anonymized",
    ]
