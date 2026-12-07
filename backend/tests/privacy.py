"""Test helper: find unmasked account numbers (and, optionally, names) in test output.

Reuse it in API, export, audit and log tests (NFR-003, test_plan.md "Privacy"):

    from tests.privacy import assert_no_unmasked_accounts

    assert_no_unmasked_accounts(response.json())
    assert_no_unmasked_accounts(csv_text, names=["Ada Example"])

It accepts strings, bytes, numbers, dicts (keys and values), lists, tuples,
sets and Pydantic models, nested to any depth. CSV and log output are plain
strings; findings in them are reported by line number.

A finding is any run of ten or more digits (a NUBAN is ten; NIN and BVN are
eleven) outside a dashed UUID. Findings are reported with their location and
the masked form only, so a failing test never prints the number it caught.

Known false positives: integers of ten or more digits that are not accounts,
such as epoch timestamps or amounts above ₦999,999,999. Keep such values out
of privacy-checked fixtures.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping

from app.domain.masking import mask_account, mask_accounts_in_text

_UUID = re.compile(r"[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}")
_ACCOUNT_LIKE = re.compile(r"(?<!\d)\d{10,}(?!\d)")


def _scan_text(text: str, where: str, names: list[str], found: list[str]) -> None:
    lines = text.splitlines() or [text]
    for number, line in enumerate(lines, start=1):
        at = f"{where} line {number}" if len(lines) > 1 else where
        for match in _ACCOUNT_LIKE.finditer(_UUID.sub("-", line)):
            found.append(f"{at}: {len(match.group())}-digit number {mask_account(match.group())}")
        lowered = line.casefold()
        for index, name in enumerate(names):
            if name and name.casefold() in lowered:
                found.append(f"{at}: name #{index}")


def _label(key: object) -> str:
    """A dict key as a path segment, masked so the report never repeats a leaked number."""
    text = mask_accounts_in_text(key if isinstance(key, str) else repr(key))
    return text if len(text) <= 40 else text[:37] + "..."


def _walk(value: object, where: str, names: list[str], found: list[str]) -> None:
    if value is None or isinstance(value, bool):
        return
    if hasattr(value, "model_dump"):
        _walk(value.model_dump(), where, names, found)
    elif isinstance(value, bytes) or isinstance(value, bytearray):
        _scan_text(bytes(value).decode("utf-8", errors="replace"), where, names, found)
    elif isinstance(value, str):
        _scan_text(value, where, names, found)
    elif isinstance(value, int) or isinstance(value, float):
        _scan_text(str(value), where, names, found)
    elif isinstance(value, Mapping):
        for key, item in value.items():
            label = _label(key)
            _walk(key, f"{where} key {label}", names, found)
            _walk(item, f"{where}.{label}", names, found)
    elif isinstance(value, Iterable):
        for index, item in enumerate(value):
            _walk(item, f"{where}[{index}]", names, found)
    else:
        _scan_text(repr(value), where, names, found)


def find_unmasked_accounts(value: object, names: Iterable[str] = ()) -> list[str]:
    """Return one line per finding (location and masked form); empty when clean."""
    found: list[str] = []
    _walk(value, "$", list(names), found)
    return found


def assert_no_unmasked_accounts(value: object, names: Iterable[str] = ()) -> None:
    found = find_unmasked_accounts(value, names)
    assert not found, "Unmasked personal data found:\n" + "\n".join(found)
