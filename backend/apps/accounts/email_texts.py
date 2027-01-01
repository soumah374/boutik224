"""Messages en français du parcours e-mail (BE-014-a) : courts, en texte brut, sans lien."""

from __future__ import annotations

from django.conf import settings

_NEVER_SHARE = "Ne le partagez avec personne."
_NOT_YOU = "Si ce n'est pas vous, contactez l'équipe."

ADDED, CHANGED, REMOVED = "added", "changed", "removed"
_CHANGE_PHRASES = {
    ADDED: "une adresse e-mail a été ajoutée à votre compte.",
    CHANGED: "l'adresse e-mail de votre compte a été modifiée.",
    REMOVED: "l'adresse e-mail de votre compte a été retirée.",
}


def validity_label(ttl_seconds: int) -> str:
    minutes = max(1, -(-ttl_seconds // 60))
    return f"{minutes} minute" + ("s" if minutes > 1 else "")


def _validity() -> str:
    return validity_label(int(settings.OTP_TTL_SECONDS))


def code_email(code: str, opening: str) -> tuple[str, str]:
    text = f"{opening} {code}.\n\nIl expire dans {_validity()}. {_NEVER_SHARE}\n"
    return "Boutik224 : votre code", text


def login_email(code: str) -> tuple[str, str]:
    return code_email(code, "Votre code de connexion Boutik224 est")


def verification_email(code: str) -> tuple[str, str]:
    return code_email(code, "Votre code pour lier cette adresse à votre compte Boutik224 est")


def confirmation_email(code: str) -> tuple[str, str]:
    return code_email(
        code, "Votre code pour modifier l'adresse e-mail de votre compte Boutik224 est"
    )


def confirmation_sms(code: str) -> str:
    return (
        f"Boutik224 : votre code pour modifier l'adresse e-mail est {code}. "
        f"Il expire dans {_validity()}. {_NEVER_SHARE}"
    )


def already_linked_email() -> tuple[str, str]:
    return (
        "Boutik224 : adresse déjà utilisée",
        "Quelqu'un a demandé à lier cette adresse à un compte Boutik224. Elle est déjà liée à "
        "un autre compte : aucun changement n'a été fait.\n",
    )


def change_sms(kind: str) -> str:
    return f"Boutik224 : {_CHANGE_PHRASES[kind]} {_NOT_YOU}"


def change_email(kind: str) -> tuple[str, str]:
    phrase = _CHANGE_PHRASES[kind]
    return (
        "Boutik224 : adresse e-mail de votre compte",
        f"{phrase[0].upper()}{phrase[1:]}\n\n{_NOT_YOU}\n",
    )
