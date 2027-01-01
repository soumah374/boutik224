"""Contrôles de démarrage de la production (BE-001-a).

Fonctions pures, sans dépendance à Django hors `ImproperlyConfigured`, appelées par `prod.py`.
Les messages d'erreur ne citent JAMAIS une valeur secrète, seulement le NOM du réglage.
"""

import ipaddress
import re
from collections.abc import Mapping, Sequence
from datetime import date
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey
from cryptography.hazmat.primitives.serialization import load_pem_private_key
from django.core.exceptions import ImproperlyConfigured

from apps.accounts.email_address import EmailAddressError, normalize_email

MIN_SECRET_KEY_LENGTH = 50  # recommandation de Django (check --deploy, security.W009)
MIN_KEY_LENGTH = 32
MIN_DISTINCT_CHARS = 10
MAX_TRUSTED_PROXY_COUNT = 5
EMAIL_SECURITY_MODES = ("starttls", "tls")  # jamais en clair
# Suffixes de noms jamais routés sur Internet.
LOCAL_SUFFIXES = (
    ".localhost",
    ".localdomain",
    ".local",
    ".internal",
    ".lan",
    ".home.arpa",
    ".corp",
)
NAT64 = ipaddress.ip_network("64:ff9b::/96")  # porte une adresse IPv4, locale comprise

# Une clé qui contient l'un de ces marqueurs est une clé de développement, de test ou un
# gabarit : refusée en production (comparaison insensible à la casse).
FORBIDDEN_MARKERS = (
    "dev-only",
    "test-only",
    "insecure",
    "change-me",
    "changeme",
    "placeholder",
    "not-for-production",
)

# Clés Fernet publiées dans le dépôt (valeurs par défaut de compose.yaml, clés de test.py) : sans
# marqueur reconnaissable, donc listées. Un test relit compose.yaml et test.py pour que cette
# liste ne puisse pas diverger des clés réellement publiées.
PUBLISHED_KEYS = frozenset(
    {
        "7gGZNJuZZpnEMOeFLIeWLi3p6KqoZ7pwkP4aij7aKfw=",
        "gxrjb9tbgwqnNhy8kCfmxc9STGsi84WN-0eg3bPWwBw=",
        "_BMkkraqkeVeVP3U1b4l2qjJwX5ZWaadcj_ti5VJbKM=",
    }
)

# Clés de signature / de hachage : (réglage, longueur minimale).
_SINGLE_KEYS = (
    ("DJANGO_SECRET_KEY", MIN_SECRET_KEY_LENGTH),
    ("BLIND_INDEX_KEY", MIN_KEY_LENGTH),
    ("OTP_HASH_KEY", MIN_KEY_LENGTH),
    ("JWT_SIGNING_KEY", MIN_KEY_LENGTH),
    ("SHOP_QR_SIGNING_KEY", MIN_KEY_LENGTH),
)
ENCRYPTION_KEYS_NAME = "FIELD_ENCRYPTION_KEYS"


def _check_one(name: str, value: str, min_length: int) -> None:
    if len(value) < min_length:
        raise ImproperlyConfigured(f"{name} doit contenir au moins {min_length} caractères.")
    if len(set(value)) < MIN_DISTINCT_CHARS:
        raise ImproperlyConfigured(
            f"{name} est trop répétitive (au moins {MIN_DISTINCT_CHARS} caractères différents)."
        )
    if value in PUBLISHED_KEYS or any(marker in value.lower() for marker in FORBIDDEN_MARKERS):
        raise ImproperlyConfigured(
            f"{name} est une clé de développement, de test ou un gabarit : "
            "générer une clé aléatoire propre à la production."
        )


def validate_production_keys(secret_key: str, others: Mapping[str, str], fernet: Sequence[str]):
    """Longueur, entropie, provenance (pas de clé de dev/test) et unicité de toutes les clés."""
    values = {"DJANGO_SECRET_KEY": secret_key, **others}
    labelled: list[tuple[str, str]] = []
    for name, min_length in _SINGLE_KEYS:
        _check_one(name, values[name], min_length)
        labelled.append((name, values[name]))
    for entry in fernet:
        _check_one(ENCRYPTION_KEYS_NAME, entry, MIN_KEY_LENGTH)
        labelled.append((ENCRYPTION_KEYS_NAME, entry))
    seen: dict[str, str] = {}
    for name, value in labelled:
        if value in seen:
            first = seen[value]
            raise ImproperlyConfigured(
                f"Les clés doivent être toutes distinctes : {first} et {name} ont la même valeur."
            )
        seen[value] = name


def validate_trusted_proxy_count(raw: str) -> int:
    """Nombre de reverse-proxies de confiance : entier explicite de 0 à MAX (0 = assumé)."""
    try:
        count = int(raw.strip())
    except ValueError:
        raise ImproperlyConfigured("TRUSTED_PROXY_COUNT doit être un entier.") from None
    if not 0 <= count <= MAX_TRUSTED_PROXY_COUNT:
        raise ImproperlyConfigured(
            f"TRUSTED_PROXY_COUNT doit être compris entre 0 et {MAX_TRUSTED_PROXY_COUNT} "
            "(nombre réel de reverse-proxies devant l'API)."
        )
    return count


def validate_int_range(name: str, raw: str, minimum: int, maximum: int) -> int:
    """Réglage entier borné. Utilisé par tous les environnements."""
    try:
        value = int(raw.strip())
    except ValueError:
        raise ImproperlyConfigured(f"{name} doit être un entier.") from None
    if not minimum <= value <= maximum:
        raise ImproperlyConfigured(f"{name} doit être compris entre {minimum} et {maximum}.")
    return value


_LEGAL_VERSION = re.compile(r"(\d{4}-\d\d-\d\d)(?:\.([1-9]\d?))?")


def legal_version_key(version: str) -> tuple[date, int]:
    """Ordre des versions d'un texte (BE-075) : `AAAA-MM-JJ`, puis correction `.1` à `.99`."""
    match = _LEGAL_VERSION.fullmatch(version)
    if match is None:
        raise ValueError(version)
    return date.fromisoformat(match[1]), int(match[2] or 0)


def validate_legal_versions(versions: Mapping[str, str]) -> None:
    """Versions publiées des textes, indexées par le nom du réglage. Vide : non publié. Les
    conditions et la politique de confidentialité sont publiées ensemble, avec pour chacune la
    version courante et la dernière qui exige un nouvel accord."""
    for name, value in versions.items():
        if not value:
            continue
        try:
            legal_version_key(value)
        except ValueError:
            raise ImproperlyConfigured(
                f"{name} doit être une date AAAA-MM-JJ, suivie au besoin de .1 à .99."
            ) from None
    documents = ("LEGAL_TERMS", "LEGAL_PRIVACY")
    pairs = [(f"{prefix}_VERSION", f"{prefix}_REQUIRED_VERSION") for prefix in documents]
    names = [name for pair in pairs for name in pair]
    if not any(versions[name] for name in names):
        return
    if missing := [name for name in names if not versions[name]]:
        raise ImproperlyConfigured(
            f"Textes publiés partiellement, renseigner : {', '.join(missing)}."
        )
    for current, required in pairs:
        if legal_version_key(versions[required]) > legal_version_key(versions[current]):
            raise ImproperlyConfigured(f"{required} ne peut pas être postérieure à {current}.")


PRICED_SMS_PROVIDERS = frozenset({"aggregator", "operator"})
FREE_SMS_PROVIDERS = frozenset({"dev_file", "memory"})  # développement et tests : rien à payer
MAX_SMS_UNIT_PRICE_GNF = 1_000_000


def parse_sms_prices(raw: str) -> dict[str, Decimal]:
    """Prix unitaire des SMS, « fournisseur:prix » séparés par des virgules (BE-066). Sans prix,
    le coût d'un fournisseur est inconnu ; une valeur fausse arrête le démarrage."""
    prices: dict[str, Decimal] = {}
    for item in raw.split(",") if raw.strip() else []:
        name, _, value = (part.strip() for part in item.partition(":"))
        if name not in PRICED_SMS_PROVIDERS:
            raise ImproperlyConfigured(
                "SMS_UNIT_PRICES_GNF : fournisseur inconnu ou gratuit ; valeurs acceptées : "
                f"{', '.join(sorted(PRICED_SMS_PROVIDERS))}."
            )
        try:
            price = Decimal(value)
        except InvalidOperation:
            price = Decimal(0)
        if not (price.is_finite() and 0 < price <= MAX_SMS_UNIT_PRICE_GNF):
            raise ImproperlyConfigured(
                f"SMS_UNIT_PRICES_GNF : le prix de {name} doit être un nombre positif, "
                f"d'au plus {MAX_SMS_UNIT_PRICE_GNF}."
            )
        if name in prices:
            raise ImproperlyConfigured(f"SMS_UNIT_PRICES_GNF : {name} est donné deux fois.")
        prices[name] = price
    return prices


def validate_allowed_hosts(hosts: Sequence[str]) -> None:
    cleaned = [host.strip() for host in hosts if host.strip()]
    if not cleaned or "*" in cleaned:
        raise ImproperlyConfigured(
            "DJANGO_ALLOWED_HOSTS doit lister les noms d'hôte exacts (jamais « * »)."
        )


def validate_payment_provider(prefix: str, values: Mapping[str, str]) -> None:
    """Opérateur de paiement : absent (tout vide) ou complet et sûr, jamais partiel. `values` est
    indexé par le suffixe du réglage (BASE_URL, CLIENT_ID...)."""
    if not any(values.values()):
        return
    missing = [f"{prefix}_{name}" for name, value in values.items() if not value]
    if missing:
        raise ImproperlyConfigured(
            f"Configuration {prefix} incomplète, renseigner : {', '.join(missing)}."
        )
    if not values["BASE_URL"].startswith("https://"):
        raise ImproperlyConfigured(f"{prefix}_BASE_URL doit commencer par https://.")
    if "COUNTRY" in values and not re.fullmatch(r"[a-z]{2,10}", values["COUNTRY"]):
        raise ImproperlyConfigured(f"{prefix}_COUNTRY doit être en lettres minuscules.")


def validate_real_money(
    prefix: str,
    *,
    country: str,
    currency: str,
    sandbox: bool,
    country_setting: str = "COUNTRY",
    test_country: str = "dev",
) -> None:
    """Des identifiants de test valideraient de vraies commandes sans argent reçu."""
    if sandbox:
        return
    for name, is_test in (
        (country_setting, country == test_country),
        ("CURRENCY", currency != "GNF"),
    ):
        if is_test:
            raise ImproperlyConfigured(
                f"{prefix}_{name} désigne le bac à sable : refusé sans {prefix}_SANDBOX=true."
            )


def validate_networks(name: str, networks: Sequence[str]) -> None:
    for network in networks:
        try:
            ipaddress.ip_network(network, strict=False)
        except ValueError:
            raise ImproperlyConfigured(f"{name} contient une adresse illisible.") from None


def validate_return_url(name: str, url: str) -> None:
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.netloc or parts.query or parts.fragment:
        raise ImproperlyConfigured(f"{name} doit être une URL https sans paramètres.")


EMAIL_SETTINGS = (
    "EMAIL_PROVIDER",
    "EMAIL_SMTP_HOST",
    "EMAIL_SMTP_PORT",
    "EMAIL_SMTP_USERNAME",
    "EMAIL_SMTP_PASSWORD",
    "EMAIL_FROM",
)


def is_public_host(host: str) -> bool:
    """Vrai pour un nom pleinement qualifié ou une adresse IP routable sur Internet. Aucune
    résolution DNS : un nom public qui pointe vers une adresse locale n'est pas détecté."""
    name = host.strip().lower().rstrip(".").removeprefix("[").removesuffix("]")
    try:
        address = ipaddress.ip_address(name)
    except ValueError:
        # Un dernier élément numérique est une écriture abrégée d'adresse (127.1, 0x7f.0.0.1).
        last = name.rsplit(".", 1)[-1]
        numeric = last.isdigit() or last.startswith("0x")
        return "." in name and not numeric and not name.endswith(LOCAL_SUFFIXES)
    mapped = getattr(address, "ipv4_mapped", None)
    effective = mapped or address
    return effective.is_global and not effective.is_multicast and effective not in NAT64


def validate_email(values: Mapping[str, str], security: str) -> None:
    """E-mails (BE-014-a) : canal éteint (tout vide), ou SMTP complet et chiffré. `values` est
    indexé par le nom du réglage."""
    if not any(values[name].strip() for name in EMAIL_SETTINGS):
        return
    if missing := [name for name in EMAIL_SETTINGS if not values[name].strip()]:
        raise ImproperlyConfigured(
            f"Configuration e-mail partielle : renseigner {', '.join(missing)} "
            "(ou retirer toutes les variables EMAIL_)."
        )
    if values["EMAIL_PROVIDER"] != "smtp":
        raise ImproperlyConfigured("EMAIL_PROVIDER doit valoir smtp en production.")
    if security not in EMAIL_SECURITY_MODES:
        raise ImproperlyConfigured("EMAIL_SMTP_SECURITY doit valoir starttls ou tls.")
    validate_int_range("EMAIL_SMTP_PORT", values["EMAIL_SMTP_PORT"], 1, 65_535)
    if not is_public_host(values["EMAIL_SMTP_HOST"]):
        raise ImproperlyConfigured(
            "EMAIL_SMTP_HOST désigne un serveur local ou non routable : refusé."
        )
    password = values["EMAIL_SMTP_PASSWORD"].lower()
    if any(marker in password for marker in FORBIDDEN_MARKERS):
        raise ImproperlyConfigured("EMAIL_SMTP_PASSWORD est un mot de passe de développement.")
    try:
        sender = normalize_email(values["EMAIL_FROM"])
    except EmailAddressError:
        sender = ""
    if sender.lower() != values["EMAIL_FROM"].lower():
        raise ImproperlyConfigured("EMAIL_FROM doit être une adresse seule, sans nom ni espace.")


def validate_fcm(project_id: str, client_email: str, private_key: str) -> None:
    """Push : configuration complète ou absente ; une clé privée lisible."""
    values = {
        "FCM_PROJECT_ID": project_id,
        "FCM_CLIENT_EMAIL": client_email,
        "FCM_PRIVATE_KEY": private_key,
    }
    missing = [name for name, value in values.items() if not value.strip()]
    if len(missing) == len(values):
        return
    if missing:
        raise ImproperlyConfigured(
            f"Configuration push partielle : renseigner {', '.join(missing)} "
            "(ou retirer toutes les variables FCM_)."
        )
    try:
        key = load_pem_private_key(private_key.replace("\\n", "\n").encode(), password=None)
    except (ValueError, TypeError):
        raise ImproperlyConfigured("FCM_PRIVATE_KEY : clé privée PEM illisible.") from None
    if not isinstance(key, RSAPrivateKey):
        raise ImproperlyConfigured("FCM_PRIVATE_KEY : une clé RSA est attendue (RS256).")
