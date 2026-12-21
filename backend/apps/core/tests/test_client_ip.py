"""Adresse IP du client : X-Forwarded-For n'est cru que derrière des proxies de confiance."""

import pytest
from django.test import RequestFactory

from apps.core.client_ip import get_client_ip, ip_bucket


def _request(remote="10.0.0.9", xff=None):
    extra = {"REMOTE_ADDR": remote}
    if xff is not None:
        extra["HTTP_X_FORWARDED_FOR"] = xff
    return RequestFactory().get("/", **extra)


def test_without_trusted_proxy_remote_addr_is_used_and_header_ignored(settings):
    settings.TRUSTED_PROXY_COUNT = 0
    assert get_client_ip(_request(xff="1.2.3.4")) == "10.0.0.9"


def test_default_setting_is_zero_trusted_proxies(settings):
    assert settings.TRUSTED_PROXY_COUNT == 0


def test_one_trusted_proxy_takes_last_entry(settings):
    settings.TRUSTED_PROXY_COUNT = 1
    assert get_client_ip(_request(xff="1.2.3.4")) == "1.2.3.4"


def test_one_trusted_proxy_ignores_client_supplied_prefix(settings):
    settings.TRUSTED_PROXY_COUNT = 1
    assert get_client_ip(_request(xff="9.9.9.9, 1.2.3.4")) == "1.2.3.4"


def test_two_trusted_proxies_take_second_from_right(settings):
    settings.TRUSTED_PROXY_COUNT = 2
    assert get_client_ip(_request(xff="9.9.9.9, 1.2.3.4, 10.1.1.1")) == "1.2.3.4"


@pytest.mark.parametrize("xff", [None, "", "1.2.3.4"])
def test_fewer_entries_than_proxies_falls_back_to_remote_addr(settings, xff):
    settings.TRUSTED_PROXY_COUNT = 2
    assert get_client_ip(_request(xff=xff)) == "10.0.0.9"


@pytest.mark.parametrize("xff", ["pas-une-ip", "1.2.3.4, <script>", "999.1.1.1"])
def test_invalid_entry_falls_back_to_remote_addr(settings, xff):
    settings.TRUSTED_PROXY_COUNT = 1
    assert get_client_ip(_request(xff=xff)) == "10.0.0.9"


def test_ipv6_is_normalized(settings):
    settings.TRUSTED_PROXY_COUNT = 1
    assert get_client_ip(_request(xff="2001:0DB8:0:0:0:0:0:1")) == "2001:db8::1"


def test_ipv4_mapped_ipv6_is_unwrapped():
    assert get_client_ip(_request(remote="::ffff:1.2.3.4")) == "1.2.3.4"


def test_ipv4_bucket_is_the_address():
    assert ip_bucket("1.2.3.4") == "1.2.3.4"


def test_ipv6_bucket_is_the_slash_64_prefix():
    assert ip_bucket("2001:db8:1:2:aaaa:bbbb:cccc:dddd") == "2001:db8:1:2::/64"
    assert ip_bucket("2001:db8:1:2::1") == ip_bucket("2001:db8:1:2:ffff::2")
    assert ip_bucket("2001:db8:1:3::1") != ip_bucket("2001:db8:1:2::1")


def test_unparseable_address_is_used_as_is_for_bucket():
    assert ip_bucket("inconnue") == "inconnue"
