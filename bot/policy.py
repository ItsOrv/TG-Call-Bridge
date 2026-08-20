import re

EMERGENCY_NUMBERS = {
    "110", "112", "115", "125", "911", "999", "000", "119", "100", "911",
}

MAX_CALL_SECONDS = 600
MAX_CALLS_PER_HOUR = 6
MAX_CONCURRENT_CALLS = 1

_DIGITS = re.compile(r"[^\d+]")


class PolicyError(Exception):
    pass


def normalize_number(raw: str) -> str:
    number = _DIGITS.sub("", raw.strip())
    if number.startswith("00"):
        number = "+" + number[2:]
    if not number:
        raise PolicyError("empty number")
    if not re.fullmatch(r"\+?\d{3,15}", number):
        raise PolicyError("number doesn't look like a phone number")
    return number


def is_emergency(number: str) -> bool:
    bare = number.lstrip("+")
    return bare in EMERGENCY_NUMBERS


def check_destination(raw: str) -> str:
    number = normalize_number(raw)
    if is_emergency(number):
        raise PolicyError("emergency numbers are blocked")
    return number


def check_rate(recent_call_count: int) -> None:
    if recent_call_count >= MAX_CALLS_PER_HOUR:
        raise PolicyError(f"rate limit: max {MAX_CALLS_PER_HOUR} calls per hour")


def check_concurrency(active_call_count: int) -> None:
    if active_call_count >= MAX_CONCURRENT_CALLS:
        raise PolicyError("a call is already in progress on this bridge")
