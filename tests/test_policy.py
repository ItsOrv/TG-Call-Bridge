import pytest

from bot import policy


def test_normalize_strips_separators():
    assert policy.normalize_number("+98 912 123 4567") == "+989121234567"
    assert policy.normalize_number("021-1234-5678") == "02112345678"


def test_normalize_converts_00_prefix():
    assert policy.normalize_number("0098912123456") == "+98912123456"


def test_normalize_rejects_junk():
    with pytest.raises(policy.PolicyError):
        policy.normalize_number("hello")
    with pytest.raises(policy.PolicyError):
        policy.normalize_number("")


def test_emergency_numbers_blocked():
    for number in ("110", "112", "115", "911"):
        with pytest.raises(policy.PolicyError):
            policy.check_destination(number)


def test_normal_number_passes():
    assert policy.check_destination("+98 912 123 4567") == "+989121234567"


def test_rate_limit():
    policy.check_rate(0)
    with pytest.raises(policy.PolicyError):
        policy.check_rate(policy.MAX_CALLS_PER_HOUR)


def test_concurrency_limit():
    policy.check_concurrency(0)
    with pytest.raises(policy.PolicyError):
        policy.check_concurrency(1)
