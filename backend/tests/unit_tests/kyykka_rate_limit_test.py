import subprocess
import sys
from unittest.mock import patch

import pytest
from starlette.requests import Request

from bracket.config import Config
from bracket.kyykka.rate_limit import get_client_ip
from bracket.kyykka.team_access import generate_pin


def make_request(peer: str, forwarded_for: str | None = None) -> Request:
    headers = [] if forwarded_for is None else [(b"x-forwarded-for", forwarded_for.encode())]
    return Request({"type": "http", "headers": headers, "client": (peer, 1234)})


def test_registration_disabled_by_default() -> None:
    config = Config(jwt_secret="test")
    assert config.allow_user_registration is False
    assert config.allow_demo_user_registration is False


def test_client_ip_without_proxy_ignores_forwarded_header() -> None:
    with patch("bracket.kyykka.rate_limit.config.trusted_proxy_hops", 0):
        assert get_client_ip(make_request("10.0.0.5", "1.2.3.4")) == "10.0.0.5"


@pytest.mark.parametrize(
    ("forwarded_for", "expected"),
    [
        ("203.0.113.7", "203.0.113.7"),
        # Client-supplied entries left of the proxy's entry cannot spoof the address.
        ("1.1.1.1, 203.0.113.7", "203.0.113.7"),
        (" 1.1.1.1 ,203.0.113.7 ", "203.0.113.7"),
    ],
)
def test_client_ip_behind_one_proxy(forwarded_for: str, expected: str) -> None:
    with patch("bracket.kyykka.rate_limit.config.trusted_proxy_hops", 1):
        assert get_client_ip(make_request("10.0.0.5", forwarded_for)) == expected


def test_client_ip_behind_proxy_without_header_falls_back_to_peer() -> None:
    with patch("bracket.kyykka.rate_limit.config.trusted_proxy_hops", 1):
        assert get_client_ip(make_request("10.0.0.5")) == "10.0.0.5"


def test_kyykka_tables_registered_by_bracket_schema() -> None:
    """Importing bracket.schema must register Kyykkä tables for `metadata.create_all`."""
    code = (
        "from bracket.schema import metadata; "
        "assert 'kyykka_rate_limit_events' in metadata.tables, sorted(metadata.tables)"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr


def test_generate_pin_format_and_avoids_taken() -> None:
    with patch("bracket.kyykka.team_access.secrets.randbelow", side_effect=[42, 42, 7]):
        assert generate_pin({"000042"}) == "000007"
    pin = generate_pin(set())
    assert len(pin) == 6
    assert pin.isdigit()
