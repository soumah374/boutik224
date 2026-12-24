"""Contrat OpenAPI de la vitrine : BE-015-a (QA m5)."""

from .test_realizations_contract import SCHEMA


def test_creating_a_shop_documents_the_deleted_account_answer():
    response = SCHEMA["paths"]["/api/v1/shops/"]["post"]["responses"]["401"]
    description = response["description"]
    # La précision s'ajoute au texte commun, qui reste.
    assert "account_deleted" in description and "not_authenticated" in description
