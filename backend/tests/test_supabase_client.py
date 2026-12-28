"""The Supabase client accepts both key formats (PRO-20, Q-022). Dummy keys; no network."""

import pytest
from supabase import create_client


@pytest.mark.parametrize(
    "key", ["sb_secret_dummy_value_for_tests", "header.payload.signature"], ids=["secret", "legacy"]
)
def test_client_accepts_new_and_legacy_keys(key):
    client = create_client("https://test-project.supabase.co", key)
    assert client.postgrest.session.headers["apikey"] == key
