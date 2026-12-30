"""Verify the selective run without importing its scheduler or any deferred result."""

import hashlib
import itertools
from fractions import Fraction as Q

import verify

M = verify.M
S = verify.S
LIMIT = 20100
DECLARATION = "cf705fe26b774f8340cc139ce3795178888da776"
need = verify.need
same = verify.same


def tasks():
    candidates = [(i, j) for i in range(3, 32, 2) for j in range(i + 2, 32, 2)]

    def draw(ab):
        raw = f"sv-filter-v1|{ab[0]}|{ab[1]}"
        return hashlib.sha256(raw.encode("ascii")).digest()

    return [f"{p[0]:02}-{p[1]:02}" for p in sorted(candidates, key=draw)[22:28]]


def favorable(state):
    """Try every additional job subset. Tiny for a proposed choice, large elsewhere."""
    small = min([Q(1)] + [v for row in state.values() for v in row.values()]) / 10
    large = 10 * max([Q(1)] + [v for row in state.values() for v in row.values()])
    missing = [(m, s) for m in M for s in S if s not in state[m]]
    for n in range(len(missing) + 1):
        for extra in itertools.combinations(missing, n):
            filled = {m: set(state[m]) for m in M}
            for name, seed in extra:
                filled[name].add(seed)
            if any(not s for s in filled.values()):
                continue
            for m in M:
                if len(filled[m]) != 3:
                    continue
                trial = {k: v.copy() for k, v in state.items()}
                for candidate, seed in extra:
                    trial[candidate][seed] = small if m == candidate else large
                if verify.safe(trial, m, LIMIT):
                    return n
    raise ValueError("no completion")


def verify_selective(ledger, reported, graphs):
    need(set(ledger["tasks"]) == set(tasks()), "tasks")
    consumed = set()
    cases = {}
    pivotal = 0
    for task in tasks():
        data = {k: {} for k in M}
        chosen = ledger["tasks"][task]
        for m, s, low, high in chosen["jobs"]:
            need(not any(verify.safe(data, i, LIMIT) for i in M), "late stop")
            ask = verify.decision(data, task, "racing", LIMIT, {}, {})
            need(ask == (m, s) and type(s) is int, "wrong query")
            # With no upper bound, the adversary can delay each row's maximum
            # until its last missing cell. Otherwise, count only live rivals.
            complete = [max(x.values()) for x in data.values() if len(x) == 3]
            worst = sum(
                3 - len(v)
                for v in data.values()
                if not complete
                or 10201 * max(v.values(), default=0) < 10000 * min(complete)
            )
            same([low, high], [favorable(data), worst])
            name = f"{task}-{m}"
            tag = f"{name}-{s}"
            need(tag not in consumed, "duplicate")
            consumed.add(tag)
            raw = reported[tag]
            need(graphs[name]["map_sha256"] == raw["map_sha256"], "wrong mapped design")
            data[m][s] = verify.inspect(raw)
        decision = verify.decision(data, task, "racing", LIMIT, {}, {})
        need(decision in M and verify.safe(data, decision, LIMIT), "incumbent proof")
        left = [[m, s] for m in M for s in S if s not in data[m]]
        expected = {
            "design": decision,
            "period": str(max(data[decision].values())),
            "jobs": chosen["jobs"],
            "unrouted": left,
        }
        same(expected, chosen)
        cases[task] = expected
        for row in data.values():
            for seed in list(row):
                v = row.pop(seed)
                if not verify.safe(data, decision, LIMIT):
                    pivotal += 1
                row[seed] = v
    need(consumed == set(reported), "unrequested reports")
    need(set(graphs) == {f"{t}-{m}" for m in M for t in tasks()}, "mapping coverage")
    info = {
        "protocol": DECLARATION,
        "tolerance_ppm": LIMIT,
        "selective_jobs": len(consumed),
        "deferred_jobs": 72 - len(consumed),
        "tasks": cases,
        "device_measurements": 0,
    }
    for k, name in (
        ("maps", "symmetric.json.z"),
        ("protocol", "live-plan.md"),
        ("selected_reports", "selective.json.z"),
    ):
        info[k + "_sha256"] = verify.sha((verify.HERE / name).read_bytes())
    same(info, ledger)
    print(
        "Independently verified",
        len(consumed),
        "requested jobs,",
        72 - len(consumed),
        "deferred,",
        pivotal,
        "pivotal deletions.",
    )
    return pivotal


def load():
    decision = verify.read("stops.json")
    receipts = verify.read("selective.json.z")
    graphs = verify.read("symmetric.json.z")
    verify_selective(decision, receipts, graphs)
    return decision, receipts, graphs


if __name__ == "__main__":
    load()
