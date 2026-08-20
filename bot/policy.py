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
