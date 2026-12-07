"""Account masking and the privacy scan helper (PRO-24, NFR-003, DEC-011).

All account numbers here are synthetic: they start with 99, like the sample
generator's reserved range, or are obvious sequences.
"""

from __future__ import annotations

import random
import uuid

import pytest
from pydantic import BaseModel

from app.domain.masking import MASK, mask_account, mask_accounts_in_text
from tests.privacy import assert_no_unmasked_accounts, find_unmasked_accounts

# --- mask_account ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "masked"),
    [
        ("9900001234", "******1234"),  # NUBAN, 10 digits
        ("0012345678", "******5678"),  # leading zeros kept as text
        ("  9900001234  ", "******1234"),  # surrounding whitespace
        ("9900 001 234", "******1234"),  # spaces between groups
        ("9900-001-234", "******1234"),  # dashes between groups
        ("99000012345678", "******5678"),  # longer than a NUBAN
        ("12345678", "******5678"),  # 8 digits: the shortest that shows a tail
        ("1234567", MASK),  # 7 digits: fully masked
        ("1234", MASK),  # short: showing 4 would show everything
        ("1", MASK),
        ("abcd", MASK),  # no digits at all
        ("ACC9900001234", "******1234"),  # letters ignored
        (9900001234, "******1234"),  # int
        (1234, MASK),
    ],
)
def test_mask_account(raw, masked):
    assert mask_account(raw) == masked


@pytest.mark.parametrize("raw", [None, "", " ", "\t\n"])
def test_mask_account_missing_values_become_empty(raw):
    assert mask_account(raw) == ""


@pytest.mark.parametrize("raw", [9900001234.0, b"9900001234", ["9900001234"], {"a": 1}, True, object()])
def test_mask_account_unexpected_types_are_fully_masked(raw):
    # Never str() an unknown type: a float like 9900001234.0 would show a wrong tail.
    assert mask_account(raw) == MASK


@pytest.mark.parametrize("masked", ["******1234", "******", " ******1234 "])
def test_mask_account_is_idempotent(masked):
    assert mask_account(masked) == masked.strip()
    assert mask_account(mask_account(masked)) == mask_account(masked)


def test_mask_account_does_not_trust_lookalike_masks():
    # Fewer stars, or more digits after the stars, is not the masked form.
    assert mask_account("****1234") == MASK
    assert mask_account("******12345678") == "******5678"


def test_mask_account_never_shows_more_than_four_digits():
    rng = random.Random(24)
    for _ in range(2000):
        length = rng.randint(0, 20)
        raw = "".join(rng.choice("0123456789 -") for _ in range(length))
        out = mask_account(raw)
        assert out in ("", MASK) or (out.startswith(MASK) and len(out) == len(MASK) + 4)
        assert sum(ch.isdigit() for ch in out) <= 4


# --- mask_accounts_in_text ------------------------------------------------------------


def test_mask_accounts_in_text_masks_every_long_digit_run():
    text = "Account 9900001234 linked to 5 employees; also 9911112222."
    assert mask_accounts_in_text(text) == "Account ******1234 linked to 5 employees; also ******2222."


def test_mask_accounts_in_text_leaves_short_numbers_and_masks_alone():
    text = "5 records, ₦250000 each, since 2019-01-31, account ******1234"
    assert mask_accounts_in_text(text) == text


def test_mask_accounts_in_text_masks_runs_glued_to_letters():
    assert mask_accounts_in_text("acct:ACC9900001234X") == "acct:ACC******1234X"


def test_mask_accounts_in_text_keeps_uuids_intact():
    ident = "123e4567-e89b-12d3-a456-426614174000"  # last group is 12 digits
    assert mask_accounts_in_text(f"error_id={ident}") == f"error_id={ident}"
    assert mask_accounts_in_text(f"{ident} 9900001234") == f"{ident} ******1234"


def test_mask_accounts_in_text_is_idempotent():
    once = mask_accounts_in_text("from 9900001234 to 99000012345678")
    assert mask_accounts_in_text(once) == once


def test_masked_text_passes_the_privacy_scan():
    rng = random.Random(7)
    for _ in range(200):
        accounts = [f"99{rng.randrange(10**8):08d}" for _ in range(3)]
        text = f"Accounts {accounts[0]}, {accounts[1]} and {accounts[2]} share id {uuid.uuid4()}"
        assert_no_unmasked_accounts(mask_accounts_in_text(text))


# --- tests.privacy helper ---------------------------------------------------------------


class Row(BaseModel):
    employee_id: str
    bank_account: str


def test_scan_finds_accounts_wherever_they_are_nested():
    payload = {
        "items": [
            {"id": str(uuid.uuid4()), "bank_account": "******1234"},
            {"id": str(uuid.uuid4()), "bank_account": "9900001234"},
        ],
        "meta": {"evidence": ("ok", "linked to 9911112222")},
        "9922223333": "key leak",
        "count": 9933334444,
    }
    found = find_unmasked_accounts(payload)
    assert len(found) == 4
    assert any(".items[1].bank_account" in f for f in found)
    assert any(".meta.evidence[1]" in f for f in found)
    assert any(" key " in f for f in found)
    assert any(".count" in f for f in found)


def test_scan_reports_location_and_masked_form_only():
    found = find_unmasked_accounts({"9922223333": "9900001234"})
    report = "\n".join(found)
    assert "9900001234" not in report and "9922223333" not in report
    assert "******1234" in report and "******3333" in report


def test_scan_reads_csv_and_bytes_by_line():
    csv_text = "employee_id,bank_account\nE1,******1234\nE2,9900001234\n"
    assert find_unmasked_accounts(csv_text) == ["$ line 3: 10-digit number ******1234"]
    assert find_unmasked_accounts(csv_text.encode()) == ["$ line 3: 10-digit number ******1234"]


def test_scan_reads_pydantic_models():
    assert find_unmasked_accounts([Row(employee_id="E1", bank_account="9900001234")])
    assert_no_unmasked_accounts([Row(employee_id="E1", bank_account="******1234")])


def test_scan_catches_nin_and_bvn_length_numbers():
    assert find_unmasked_accounts("NIN 99000012345") == ["$: 11-digit number ******2345"]


def test_scan_ignores_uuids_dates_amounts_and_short_numbers():
    clean = {
        "ids": [str(uuid.UUID(int=n)) for n in (0, 10**11, 10**12 - 1)],
        "created_at": "2026-12-07T09:48:42.799Z",
        "salary": 450000,
        "total": 123456789.5,
        "nine_digits": "990000123",
        "flag": True,
        "nothing": None,
    }
    assert find_unmasked_accounts(clean) == []


def test_scan_finds_names_case_insensitively_without_echoing_them():
    found = find_unmasked_accounts({"name": "ADA EXAMPLE"}, names=["Ada Example"])
    assert found == ["$.name: name #0"]


def test_assert_helper_fails_with_a_masked_report():
    with pytest.raises(AssertionError) as info:
        assert_no_unmasked_accounts({"bank_account": "9900001234"})
    assert "******1234" in str(info.value) and "9900001234" not in str(info.value)
