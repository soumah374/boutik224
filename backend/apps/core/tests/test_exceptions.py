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
