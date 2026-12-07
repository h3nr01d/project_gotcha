"""Bank account masking (NFR-003, DEC-011).

Full account numbers are read only inside the payout executor. Everything else
(API responses, flag evidence, exports, the network graph, logs and audit rows)
shows the masked form ``******1234``.

Rules:

- Only the last four digits are ever shown, and only when the value has at
  least eight digits, so that the hidden part is always longer than the
  visible part. Shorter values are masked completely: ``******``.
- Separators are ignored: ``0123 456 789`` and ``0123-456-789`` mask the same
  way as ``0123456789``.
- Masking is idempotent: an already-masked value comes back unchanged.
- Missing, empty and whitespace values become ``""`` (nothing to show).
- Anything that is not a string or an int (floats, bytes, objects) is masked
  completely and never converted to text: fail closed.

Pure module: no I/O, no settings.
"""

from __future__ import annotations

import re

MASK = "******"
VISIBLE_DIGITS = 4
# Below this many digits nothing is shown: revealing four of, say, six digits
# would give most of the number away.
MIN_DIGITS_FOR_TAIL = 8

_ALREADY_MASKED = re.compile(r"^\*{6}(?:\d{4})?$")
_NON_DIGIT = re.compile(r"\D")
# Dashed UUIDs (row ids, error ids) can contain long digit runs; they are not
# account numbers and must survive text masking intact.
_UUID = r"[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}"
_TEXT_TOKEN = re.compile(rf"(?P<uuid>{_UUID})|(?P<digits>\d{{{MIN_DIGITS_FOR_TAIL},}})")


def mask_account(value: object) -> str:
    """Return the masked form of one account number, e.g. ``******1234``."""
    if value is None:
        return ""
    if isinstance(value, bool) or not (isinstance(value, str) or isinstance(value, int)):
        return MASK
    text = str(value).strip()
    if not text:
        return ""
    if _ALREADY_MASKED.match(text):
        return text
    digits = _NON_DIGIT.sub("", text)
    if len(digits) < MIN_DIGITS_FOR_TAIL:
        return MASK
    return MASK + digits[-VISIBLE_DIGITS:]


def mask_accounts_in_text(text: str) -> str:
    """Mask every run of eight or more digits in free text, keeping UUIDs intact.

    For flag evidence, error details and log lines that may quote an account
    number. Same threshold as the frontend's ``maskAccountsInText``.
    """

    def replace(match: re.Match) -> str:
        if match.group("uuid"):
            return match.group("uuid")
        return MASK + match.group("digits")[-VISIBLE_DIGITS:]

    return _TEXT_TOKEN.sub(replace, text)
