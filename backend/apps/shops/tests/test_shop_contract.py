"""Contrat OpenAPI de la vitrine : BE-015-a (QA m5)."""

from .test_realizations_contract import SCHEMA


def test_creating_a_shop_documents_the_deleted_account_answer():
    response = SCHEMA["paths"]["/api/v1/shops/"]["post"]["responses"]["401"]
    examples = response["content"]["application/json"]["examples"].values()
    codes = {example["value"]["code"] for example in examples}
    # Les réponses d'authentification communes restent documentées.
    assert codes == {"account_deleted", "not_authenticated", "invalid_token"}
