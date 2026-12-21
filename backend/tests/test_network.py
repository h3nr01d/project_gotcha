"""Network graph (PRO-39; FR-025, BR-008, NFR-003).

The pure builder on hand-made records, then the endpoint on the committed sample: its
account groups must be exactly the groups DR-004 found, with nothing hardcoded.
Synthetic data only.
"""

from __future__ import annotations

import time
from collections import Counter

import pytest
from fastapi.testclient import TestClient

from app import main
from app.api import common
from app.db.repository import InMemoryRepository
from app.deps import current_user, limiter
from app.domain.detection import PayrollRecord, account_key
from app.domain.network import Member, build_graph
from tests import test_api as api_t
from tests.privacy import assert_no_unmasked_accounts


def member(n: int, account: str = None, bank: str = "TEST-001", bio: str = None, cls: str = "HIGH_RISK", score=80):
    account = account or f"{9000000000 + n}"
    return Member(
        employee_id=f"id-{n}",
        record=PayrollRecord(
            employee_ref=f"EMP-{n:03d}",
            row_number=n,
            department="Example Department",
            bank_account=account,
            bank_code=bank,
            biometric_id=bio,
        ),
        classification=cls,
        fraud_score=score,
        review_status="OPEN",
        rules=("SHARED_ACCOUNT",) if cls != "VERIFIED" else (),
        bank_name="Example Bank",
    )


# --- Builder -----------------------------------------------------------------------------------


def test_no_links_no_graph():
    g = build_graph([member(1), member(2), member(3)])
    assert g.components == () and g.nodes == () and g.edges == () and g.total_components == 0


def test_shared_account_is_one_component_with_masked_label():
    g = build_graph([member(1, "0123456789"), member(2, "0123456789"), member(3)])
    assert [c.employees for c in g.components] == [2]
    acc = [n for n in g.nodes if n.kind == "account"]
    assert len(acc) == 1
    assert acc[0].label == "******6789" and acc[0].holders == 2 and acc[0].bank == "Example Bank"
    assert acc[0].id == "acc-1"
    assert [(e.source, e.target, e.kind) for e in g.edges] == [
        ("emp-id-1", "acc-1", "account"),
        ("emp-id-2", "acc-1", "account"),
    ]


def test_same_number_at_two_banks_is_not_a_link():
    g = build_graph([member(1, "0123456789", bank="A"), member(2, "0123456789", bank="B")])
    assert g.components == ()


def test_shared_biometric_links_and_never_shows_the_value():
    g = build_graph([member(1, bio="BIO-777"), member(2, bio=" bio-777 ")])
    bio = [n for n in g.nodes if n.kind == "biometric"]
    assert len(bio) == 1 and bio[0].label == "Shared biometric ID" and bio[0].holders == 2
    assert "777" not in repr(g)


@pytest.mark.parametrize("placeholder", ["", "0", "N/A", "null", "-"])
def test_biometric_placeholders_do_not_link(placeholder):
    assert build_graph([member(1, bio=placeholder), member(2, bio=placeholder)]).components == ()


def test_account_and_biometric_links_join_into_one_component():
    # 1-2 share an account, 2-3 share a biometric ID: one group of three.
    g = build_graph([member(1, "1111111111"), member(2, "1111111111", bio="B1"), member(3, bio="B1"), member(4)])
    assert len(g.components) == 1
    c = g.components[0]
    assert (c.employees, c.accounts, c.biometrics) == (3, 1, 1)
    assert {n.component for n in g.nodes} == {1}


def test_unflagged_groups_are_hidden_by_default():
    ms = [
        member(1, "1111111111", cls="VERIFIED"),
        member(2, "1111111111", cls="VERIFIED"),
        member(3, "2222222222", cls="VERIFIED"),
        member(4, "2222222222", cls="REVIEW_REQUIRED"),
    ]
    g = build_graph(ms)
    assert [c.employees for c in g.components] == [2]
    assert {n.label for n in g.nodes if n.kind == "employee"} == {"EMP-003", "EMP-004"}  # verified member kept
    assert g.components[0].flagged == 1 and g.components[0].high_risk == 0
    assert build_graph(ms, include_unflagged=True).total_components == 2


def test_components_largest_first_then_by_row_and_limited():
    ms = [member(1, "1111111111"), member(2, "1111111111")]
    ms += [member(n, "2222222222") for n in (3, 4, 5)]
    ms += [member(6, "3333333333"), member(7, "3333333333")]
    g = build_graph(ms)
    assert [(c.id, c.employees) for c in g.components] == [(1, 3), (2, 2), (3, 2)]
    assert [n.label for n in g.nodes if n.component == 2 and n.kind == "employee"] == ["EMP-001", "EMP-002"]
    limited = build_graph(ms, limit=1)
    assert limited.total_components == 3 and len(limited.components) == 1
    assert {n.component for n in limited.nodes} == {1} and {e.component for e in limited.edges} == {1}


def test_component_summary():
    ms = [member(1, "1111111111", score=90), member(2, "1111111111", cls="VERIFIED", score=None)]
    c = build_graph(ms).components[0]
    assert (c.flagged, c.high_risk, c.max_score) == (1, 1, 90)


def test_deterministic_and_order_independent():
    ms = [member(n, f"{1000000000 + n % 7}", bio=f"B{n % 11}") for n in range(1, 200)]
    a = build_graph(ms)
    b = build_graph(list(reversed(ms)))
    assert a == b


def test_every_edge_joins_an_employee_to_a_link_node_in_the_same_component():
    ms = [member(n, f"{1000000000 + n % 13}", bio=f"B{n % 17}") for n in range(1, 300)]
    g = build_graph(ms, include_unflagged=True)
    by_id = {n.id: n for n in g.nodes}
    assert len(by_id) == len(g.nodes)
    for e in g.edges:
        assert by_id[e.source].kind == "employee" and by_id[e.target].kind == e.kind
        assert by_id[e.source].component == by_id[e.target].component == e.component


def test_fifty_thousand_records_quickly():
    ms = [member(n, f"{1000000000 + n // 3}", cls="HIGH_RISK" if n % 9 == 0 else "VERIFIED") for n in range(50_000)]
    start = time.perf_counter()
    g = build_graph(ms, limit=200)
    assert time.perf_counter() - start < 5
    assert len(g.components) == 200


# --- Endpoint ----------------------------------------------------------------------------------


@pytest.fixture
def repo():
    return InMemoryRepository(clock=api_t.Clock(), banks=api_t.BANKS)


@pytest.fixture
def client(repo):
    main.app.dependency_overrides[common.get_repository] = lambda: repo
    main.app.dependency_overrides[current_user] = api_t.fake_user
    limiter.reset()
    yield TestClient(main.app, raise_server_exceptions=False)
    main.app.dependency_overrides.clear()
    limiter.reset()


@pytest.fixture
def upload_id(client):
    r = api_t.post_upload(client)
    assert r.status_code == 202, r.json()
    return r.json()["id"]


def get_network(client, upload_id, user="auditor-1", **params):
    return client.get(f"/api/uploads/{upload_id}/network", headers=api_t.as_(user), params=params)


def test_sample_graph_matches_the_shared_account_rule(client, repo, upload_id):
    """FR-025 acceptance: the graph shows the sample's real shared-account groups."""
    r = get_network(client, upload_id, include_unflagged="true", limit=200)
    assert r.status_code == 200, r.json()
    body = r.json()
    stored = repo._state.employees[upload_id]
    holders = Counter(account_key(e.row.to_record()) for e in stored)
    shared = {k for k, n in holders.items() if k is not None and n >= 2}
    big = {k for k in shared if holders[k] >= 5}
    assert big, "sample should contain DR-004 groups"

    accounts = [n for n in body["nodes"] if n["kind"] == "account"]
    assert sorted(n["holders"] for n in accounts) == sorted(holders[k] for k in shared)
    # Every DR-004 record appears as an employee node.
    dr004 = {e.id for e in stored if "SHARED_ACCOUNT" in e.rules}
    shown = {n["employee_id"] for n in body["nodes"] if n["kind"] == "employee"}
    assert dr004 <= shown


def test_nodes_link_to_real_cases(client, repo, upload_id):
    body = get_network(client, upload_id).json()
    ids = {e.id for e in repo._state.employees[upload_id]}
    employees = [n for n in body["nodes"] if n["kind"] == "employee"]
    assert employees and all(n["employee_id"] in ids for n in employees)
    for n in employees:
        detail = client.get(f"/api/employees/{n['employee_id']}", headers=api_t.as_("auditor-1")).json()
        assert detail["employee_ref"] == n["label"] and detail["classification"] == n["classification"]


def test_default_hides_unflagged_groups(client, upload_id):
    default = get_network(client, upload_id, limit=200).json()
    everything = get_network(client, upload_id, include_unflagged="true", limit=200).json()
    assert default["include_unflagged"] is False
    assert default["total_components"] <= everything["total_components"]
    assert all(c["flagged"] >= 1 for c in default["components"])


def test_no_full_accounts_biometric_values_or_names(client, repo, upload_id):
    r = get_network(client, upload_id, include_unflagged="true", limit=200)
    assert_no_unmasked_accounts(r.json(), names=api_t.SAMPLE_NAMES)
    text = r.text
    for e in repo._state.employees[upload_id]:
        if e.row.biometric_id and len(e.row.biometric_id) > 3:
            assert e.row.biometric_id not in text
    assert all("name" not in n for n in r.json()["nodes"])


def test_limit(client, upload_id):
    body = get_network(client, upload_id, include_unflagged="true", limit=1).json()
    assert len(body["components"]) == 1 and {n["component"] for n in body["nodes"]} == {1}
    for bad in (0, 201, "x"):
        assert get_network(client, upload_id, limit=bad).status_code == 422


@pytest.mark.parametrize("user", ["auditor-1", "approver-1", "admin-1"])
def test_read_roles(client, upload_id, user):
    assert get_network(client, upload_id, user=user).status_code == 200


def test_needs_a_role_and_a_token(client, upload_id):
    assert get_network(client, upload_id, user="nobody-1").status_code == 403
    assert get_network(client, upload_id, user=None).status_code == 401


def test_unknown_and_malformed_ids(client):
    r = get_network(client, "00000000-0000-4000-8000-000000000000")
    assert r.status_code == 404 and "error_id" in r.json()
    assert get_network(client, "nope").status_code == 422


def test_409_before_analysis(client, repo):
    upload = repo.create_upload("p.csv", api_t.date(2026, 11, 1), [], frozenset())
    r = get_network(client, upload.id)
    assert r.status_code == 409
    assert r.json()["detail"] == "Network is not available: upload is queued"
