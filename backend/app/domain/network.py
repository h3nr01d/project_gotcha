"""Network graph of records linked by a shared bank account or biometric ID (PRO-39; FR-025, BR-008).

Pure and deterministic: the same records give the same graph, ids and order.

- Employees are linked through the value they share. The graph is bipartite: employee
  nodes connect to account nodes and biometric nodes, never to each other.
- Links use the detection rules' own grouping: account = (bank, digits) as in DR-004, and
  biometric IDs normalised with placeholders ignored as in DR-002.
- A link needs two or more employees. Connected groups are numbered 1..N, largest first.
- By default only groups with at least one flagged record are kept, with all their members
  (Q-027, confirmed 2026-12-25). `include_unflagged` keeps every shared group (e.g. pairs DR-004 ignores).
- Accounts appear masked (`******1234`, NFR-003, DEC-030). Biometric values and names are
  never output. Node ids are positional (`acc-1`, `bio-1`), so they carry no value either.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Hashable, List, Optional, Sequence, Tuple

from app.domain.detection import PayrollRecord, account_key, biometric_key
from app.domain.masking import mask_account

FLAGGED = ("REVIEW_REQUIRED", "HIGH_RISK")


@dataclass(frozen=True)
class Member:
    """One analysed record: the detection input plus what the graph shows about it."""

    employee_id: str
    record: PayrollRecord  # full account and biometric ID: read here, never output
    classification: Optional[str]
    fraud_score: Optional[int]
    review_status: str
    rules: Tuple[str, ...] = ()
    bank_name: Optional[str] = None


@dataclass(frozen=True)
class Node:
    id: str
    kind: str  # employee | account | biometric
    component: int
    label: str
    # employee nodes
    employee_id: Optional[str] = None
    row_number: Optional[int] = None
    department: Optional[str] = None
    classification: Optional[str] = None
    fraud_score: Optional[int] = None
    review_status: Optional[str] = None
    rules: Tuple[str, ...] = ()
    # account and biometric nodes
    holders: Optional[int] = None
    bank: Optional[str] = None


@dataclass(frozen=True)
class Edge:
    id: str
    source: str  # employee node id
    target: str  # account or biometric node id
    kind: str  # account | biometric
    component: int


@dataclass(frozen=True)
class Component:
    id: int
    employees: int
    accounts: int
    biometrics: int
    flagged: int
    high_risk: int
    max_score: Optional[int]


@dataclass(frozen=True)
class Graph:
    components: Tuple[Component, ...]
    nodes: Tuple[Node, ...]
    edges: Tuple[Edge, ...]
    total_components: int  # before `limit`


class _UnionFind:
    def __init__(self, n: int) -> None:
        self.parent = list(range(n))

    def find(self, i: int) -> int:
        while self.parent[i] != i:
            self.parent[i] = self.parent[self.parent[i]]
            i = self.parent[i]
        return i

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[max(ra, rb)] = min(ra, rb)


def _shared(members: Sequence[Member], key_of) -> List[List[int]]:
    """Groups of member indexes sharing a key, each sorted by row number; 2+ members only."""
    groups: Dict[Hashable, List[int]] = {}
    for i, m in enumerate(members):
        key = key_of(m)
        if key is not None:
            groups.setdefault(key, []).append(i)
    return [sorted(g, key=lambda i: members[i].record.row_number) for g in groups.values() if len(g) >= 2]


def build_graph(members: Sequence[Member], include_unflagged: bool = False, limit: Optional[int] = None) -> Graph:
    """The linked groups among `members`, largest first, at most `limit` of them."""
    accounts = _shared(members, lambda m: account_key(m.record))
    biometrics = _shared(members, lambda m: biometric_key(m.record.biometric_id))

    uf = _UnionFind(len(members))
    for group in accounts + biometrics:
        for i in group[1:]:
            uf.union(group[0], i)

    linked = sorted({i for g in accounts + biometrics for i in g}, key=lambda i: members[i].record.row_number)
    by_root: Dict[int, List[int]] = {}
    for i in linked:
        by_root.setdefault(uf.find(i), []).append(i)

    groups = [g for g in by_root.values() if include_unflagged or any(members[i].classification in FLAGGED for i in g)]
    # Largest first; ties by the group's first row number, so ids are stable.
    groups.sort(key=lambda g: (-len(g), members[g[0]].record.row_number))
    total = len(groups)
    if limit is not None:
        groups = groups[:limit]

    component_of = {i: n for n, g in enumerate(groups, start=1) for i in g}
    root_component = {uf.find(g[0]): n for n, g in enumerate(groups, start=1)}

    nodes: List[Node] = []
    edges: List[Edge] = []
    for i, c in sorted(component_of.items(), key=lambda kv: (kv[1], members[kv[0]].record.row_number)):
        m = members[i]
        nodes.append(
            Node(
                id=f"emp-{m.employee_id}",
                kind="employee",
                component=c,
                label=m.record.employee_ref,
                employee_id=m.employee_id,
                row_number=m.record.row_number,
                department=m.record.department,
                classification=m.classification,
                fraud_score=m.fraud_score,
                review_status=m.review_status,
                rules=m.rules,
            )
        )

    def add_links(kind: str, prefix: str, shared: List[List[int]], label_of, bank_of) -> None:
        kept = [g for g in shared if uf.find(g[0]) in root_component]
        kept.sort(key=lambda g: (root_component[uf.find(g[0])], members[g[0]].record.row_number))
        for n, group in enumerate(kept, start=1):
            c = root_component[uf.find(group[0])]
            node_id = f"{prefix}-{n}"
            first = members[group[0]]
            nodes.append(
                Node(id=node_id, kind=kind, component=c, label=label_of(first), holders=len(group), bank=bank_of(first))
            )
            for i in group:
                source = f"emp-{members[i].employee_id}"
                edges.append(Edge(id=f"{source}--{node_id}", source=source, target=node_id, kind=kind, component=c))

    add_links(
        "account",
        "acc",
        accounts,
        lambda m: mask_account(m.record.bank_account),
        lambda m: m.bank_name or m.record.bank_code,
    )
    add_links("biometric", "bio", biometrics, lambda m: "Shared biometric ID", lambda m: None)

    link_counts: Dict[Tuple[int, str], int] = {}
    for x in nodes:
        link_counts[(x.component, x.kind)] = link_counts.get((x.component, x.kind), 0) + 1

    components = []
    for n, g in enumerate(groups, start=1):
        scores = [members[i].fraud_score for i in g if members[i].fraud_score is not None]
        components.append(
            Component(
                id=n,
                employees=len(g),
                accounts=link_counts.get((n, "account"), 0),
                biometrics=link_counts.get((n, "biometric"), 0),
                flagged=sum(1 for i in g if members[i].classification in FLAGGED),
                high_risk=sum(1 for i in g if members[i].classification == "HIGH_RISK"),
                max_score=max(scores) if scores else None,
            )
        )

    nodes.sort(key=lambda x: (x.component, {"employee": 0, "account": 1, "biometric": 2}[x.kind], x.row_number or 0))
    edges.sort(key=lambda e: (e.component, e.target, e.source))
    return Graph(components=tuple(components), nodes=tuple(nodes), edges=tuple(edges), total_components=total)
