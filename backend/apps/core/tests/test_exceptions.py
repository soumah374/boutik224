import pytest
from django.http import Http404
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotAuthenticated, PermissionDenied
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.test import APIRequestFactory

from apps.core.exceptions import DomainError


class FakeRuleError(DomainError):
    code = "fake_rule"
    message = "Règle métier violée."
    status_code = 409


def _call(exc: Exception):
    @api_view(["GET"])
    @permission_classes([AllowAny])
    def view(request):
        raise exc
        return Response()  # pragma: no cover

    return view(APIRequestFactory().get("/x"))


def test_domain_error_uses_unique_format():
    response = _call(FakeRuleError(details={"field": "x"}))
    assert response.status_code == 409
    assert response.data == {
        "code": "fake_rule",
        "message": "Règle métier violée.",
        "details": {"field": "x"},
    }


def test_domain_error_defaults_to_empty_details_and_custom_message():
    response = _call(FakeRuleError("Autre message"))
    assert response.data["message"] == "Autre message"
    assert response.data["details"] == {}


def test_domain_error_is_an_exception_with_default_status_400():
    assert DomainError.status_code == 400
    assert issubclass(DomainError, Exception)


def test_validation_error_is_normalised():
    response = _call(serializers.ValidationError({"phone": ["Invalide."]}))
    assert response.status_code == 400
    assert response.data["code"] == "validation_error"
    assert response.data["details"] == {"phone": ["Invalide."]}
    assert set(response.data) == {"code", "message", "details"}


def test_list_validation_error_is_wrapped_in_details():
    response = _call(serializers.ValidationError(["oops"]))
    assert response.data["details"] == {"non_field_errors": ["oops"]}


@pytest.mark.parametrize(
    ("exc", "status", "code"),
    [
        (NotAuthenticated(), 401, "not_authenticated"),
        (PermissionDenied(), 403, "permission_denied"),
        (Http404(), 404, "not_found"),
    ],
)
def test_standard_errors_are_normalised(exc, status, code):
    response = _call(exc)
    assert response.status_code == status
    assert response.data["code"] == code
    assert set(response.data) == {"code", "message", "details"}
    assert isinstance(response.data["message"], str)


def test_rate_limited_error_sets_retry_after_header_and_unique_format():
    from apps.core.exceptions import RateLimitedError

    response = _call(RateLimitedError(retry_after=42))
    assert response.status_code == 429
    assert response.headers.get("Retry-After") == "42"
    assert response.data["code"] == "rate_limited"
    assert response.data["details"] == {"retry_after": 42}
    assert set(response.data) == {"code", "message", "details"}


def test_domain_error_headers_are_forwarded():
    class WithHeader(FakeRuleError):
        headers = {"X-Test": "1"}

    assert _call(WithHeader()).headers.get("X-Test") == "1"


# --- BE-003-a : 429 unique, détails imbriqués, parse_error en français ---------------------


def test_native_throttled_uses_the_single_rate_limited_code_and_retry_after():
    from rest_framework.exceptions import Throttled

    response = _call(Throttled(wait=30))
    assert response.status_code == 429
    assert response.data["code"] == "rate_limited"
    assert response.headers.get("Retry-After") == "30"
    assert response.data["details"] == {"retry_after": 30}
    assert set(response.data) == {"code", "message", "details"}


def test_native_throttled_without_wait_has_no_retry_after():
    from rest_framework.exceptions import Throttled

    response = _call(Throttled())
    assert response.data["code"] == "rate_limited"
    assert "Retry-After" not in response.headers
    assert response.data["details"] == {}


def test_nested_serializer_errors_keep_their_structure_in_details():
    class Inner(serializers.Serializer):
        name = serializers.CharField()

    class Outer(serializers.Serializer):
        shop = Inner()
        items = Inner(many=True)

    serializer = Outer(data={"shop": {}, "items": [{"name": "ok"}, {}]})
    assert not serializer.is_valid()
    response = _call(serializers.ValidationError(serializer.errors))
    assert response.data["code"] == "validation_error"
    assert response.data["details"]["shop"] == {"name": ["Ce champ est obligatoire."]}
    # many=True : les erreurs sont indexées par position (seuls les éléments invalides figurent).
    assert response.data["details"]["items"] == {1: {"name": ["Ce champ est obligatoire."]}}


def test_api_exception_with_dict_detail_goes_to_details_not_to_message():
    from rest_framework.exceptions import APIException

    response = _call(APIException({"field": "boom"}))
    assert response.status_code == 500
    assert isinstance(response.data["message"], str)
    assert "{" not in response.data["message"]
    assert response.data["details"] == {"field": "boom"}


def test_parse_error_message_is_french_and_hides_parser_details():
    from rest_framework.exceptions import ParseError

    response = _call(ParseError("JSON parse error - Expecting property name: line 1 column 2"))
    assert response.status_code == 400
    assert response.data["code"] == "parse_error"
    assert response.data["message"] == "Corps de requête illisible."
    assert "JSON" not in response.data["message"]
    assert response.data["details"] == {}


def test_domain_error_headers_are_not_shared_between_classes():
    from apps.core.exceptions import RateLimitedError

    assert DomainError.headers == {}
    RateLimitedError(retry_after=5)
    assert DomainError.headers == {}
    assert RateLimitedError(retry_after=9).headers == {"Retry-After": "9"}


def test_django_permission_denied_is_normalised_to_403():
    from django.core.exceptions import PermissionDenied as DjangoPermissionDenied

    response = _call(DjangoPermissionDenied())
    assert response.status_code == 403
    assert response.data["code"] == "permission_denied"


def test_unexpected_exception_is_left_to_the_json_500_handler():
    from apps.core.exceptions import api_exception_handler

    assert api_exception_handler(RuntimeError("x"), {}) is None
