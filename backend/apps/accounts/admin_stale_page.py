"""Fiche de compte périmée de l'admin Django (BE-068, BE-067-b).

La fiche renvoie, en champs cachés, les valeurs affichées à son ouverture. Une valeur que
l'administrateur n'a pas modifiée n'est pas écrite : celle de la base est gardée. Une valeur
modifiée alors qu'elle a changé entre-temps fait refuser tout l'enregistrement.

Ces champs cachés ne donnent aucun droit : falsifiés, ils font seulement ignorer ou refuser une
saisie. Les gardes restent dans les services. La comparaison vaut parce que l'admin verrouille le
compte avant de le charger (`UserAdmin.get_object`).
"""

from __future__ import annotations

from typing import Any, cast

from django import forms
from django.core.exceptions import ValidationError
from django.db.models import Field, Model
from django.http import QueryDict
from django.utils.html import format_html, format_html_join
from django.utils.safestring import SafeString

from .models import User

RIGHTS_FIELDS = ("groups", "user_permissions")
TRACKED_FIELDS = ("phone", "full_name", "language", "role", "is_active", *RIGHTS_FIELDS)

_ROLE_CHANGED = (
    "Le rôle de ce compte a changé depuis l'ouverture de la fiche : il est maintenant "
    "« %(value)s ». Rien n'a été enregistré. Rechargez la fiche."
)
_STATE_CHANGED = (
    "L'état de ce compte vient de changer : il est maintenant « %(value)s ». "
    "Rien n'a été enregistré. Rechargez la fiche."
)
_FIELD_GONE = (
    "Ce compte a changé depuis l'ouverture de la fiche : « %(label)s » n'y est plus modifiable. "
    "Rien n'a été enregistré. Rechargez la fiche."
)
_FIELD_CHANGED = (
    "Le champ « %(label)s » de ce compte a changé depuis l'ouverture de la fiche. "
    "Rien n'a été enregistré. Rechargez la fiche."
)


def _key(name: str) -> str:
    return f"displayed_{name}"


def displayed_value(form: forms.ModelForm, name: str) -> str | None:
    """Valeur affichée : celle renvoyée par la fiche, ou celle du compte à son ouverture."""
    if form.is_bound:
        return form.data.get(_key(name))
    return _as_text(_stored(form.instance, name))


def _stored(account: Model, name: str) -> Any:
    value = getattr(account, name)
    return value.all() if name in RIGHTS_FIELDS else value


def _as_text(value: Any) -> str:
    """Forme comparable d'une valeur affichée, envoyée ou en base. Le navigateur retire les retours
    à la ligne d'un champ texte et change ceux d'un champ caché en CRLF, puis le formulaire ôte
    les espaces de bord : aucun de ces écarts n'est une modification."""
    if isinstance(value, bool):
        return "1" if value else "0"
    if value is None or isinstance(value, str):
        return (value or "").replace("\r", "").replace("\n", "").strip()
    return ",".join(sorted(str(each.pk) for each in value))


class ReasonInput(forms.TextInput):
    """Champ du motif, suivi en champs cachés des valeurs affichées."""

    displayed: tuple[tuple[str, str], ...] = ()

    def render(self, name: str, value: Any, attrs: Any = None, renderer: Any = None) -> SafeString:
        visible = super().render(name, value, attrs, renderer)
        hidden = format_html_join("", '<input type="hidden" name="{}" value="{}">', self.displayed)
        return format_html("{}{}", visible, hidden)


def remember_displayed(form: forms.ModelForm, widget: ReasonInput) -> None:
    # Seuls les champs montrés. Après une erreur, leurs valeurs d'origine repartent avec la fiche.
    values = ((_key(name), _shown(form, name)) for name in TRACKED_FIELDS if name in form.fields)
    widget.displayed = tuple((key, value) for key, value in values if value is not None)


def _shown(form: forms.ModelForm, name: str) -> str | None:
    value = displayed_value(form, name)
    # Droits apparus sur la fiche réaffichée : aucun choix n'y est coché, c'est ce qui est montré.
    if value is None and name in RIGHTS_FIELDS and _is_tracked(form):
        return ""
    return value


def _is_tracked(form: forms.ModelForm) -> bool:
    return any(_key(name) in form.data for name in TRACKED_FIELDS)


def keep_untouched_values(form: forms.ModelForm, cleaned: dict[str, Any]) -> None:
    for name in TRACKED_FIELDS:
        if name in cleaned:
            _reconcile(form, cleaned, name)
        elif name not in form.fields and _typed_on_a_field_gone(form, name):
            label = cast("Field", User._meta.get_field(name)).verbose_name
            form.add_error(None, ValidationError(_FIELD_GONE, params={"label": label}))


def _typed_on_a_field_gone(form: forms.ModelForm, name: str) -> bool:
    """Champ montré, retiré de la fiche depuis, et pourtant modifié : la saisie serait perdue."""
    data = cast(QueryDict, form.data)
    displayed = data.get(_key(name))
    if displayed is None:
        return False
    if name == "is_active":  # une case décochée n'est pas envoyée
        posted = _as_text(name in data)
    elif name in RIGHTS_FIELDS:
        posted = ",".join(sorted(data.getlist(name)))
    else:
        posted = _as_text(data.get(name, displayed))
    return posted != _as_text(displayed)


def _reconcile(form: forms.ModelForm, cleaned: dict[str, Any], name: str) -> None:
    displayed = form.data.get(_key(name))
    if displayed is None:
        # Droits absents d'une fiche suivie : elle ne les montrait pas, ils restent en place.
        if name in RIGHTS_FIELDS and _is_tracked(form):
            _keep(form, cleaned, name)
        return
    displayed = _as_text(displayed)
    posted = _as_text(cleaned[name])
    current = _as_text(_stored(form.instance, name))
    if posted == displayed:
        _keep(form, cleaned, name)
    # La case « actif » modifiée est refusée même si un collègue a déjà fait le même geste.
    elif displayed != current and (posted != current or name == "is_active"):
        form.add_error(name, _conflict(form, name))


def _keep(form: forms.ModelForm, cleaned: dict[str, Any], name: str) -> None:
    cleaned[name] = _stored(form.instance, name)
    if name in form.changed_data:
        form.changed_data.remove(name)


def _conflict(form: forms.ModelForm, name: str) -> ValidationError:
    account = form.instance
    if name == "role":
        return ValidationError(_ROLE_CHANGED, params={"value": User.Role(account.role).label})
    if name == "is_active":
        state = "actif" if account.is_active else "suspendu"
        return ValidationError(_STATE_CHANGED, params={"value": state})
    return ValidationError(_FIELD_CHANGED, params={"label": form.fields[name].label})
