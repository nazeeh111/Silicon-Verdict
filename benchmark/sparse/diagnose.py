"""Registered row-multiplicity and beam interventions on the exact three-bit sum."""

from collections import Counter
from itertools import product

from . import infer
from .program import (
    BUILD,
    EXPERTS,
    HERE,
    LOCK,
    MODES,
    SETTINGS,
    bits,
    canonical,
    check_program,
    exact,
    need,
    sha,
)

PLAN = HERE / "diagnosis.md"
EXPERIMENTS = (
    (("plain", 0, 12),)
    + tuple(
        (form, k, 12) for k in range(4) for form in ("repeat", "weighted", "sorted")
    )
    + tuple(("beam", 0, b) for b in (1, 4, 8, 16, 24, 32))
)


def indices(form, k):
    """Enumerate the map from expanded assignments onto the eight input rows."""
    if form in ("plain", "beam", "repeat"):
        return list(range(8)) * (1 << k)
    order = []
    for word in range(8 << k):
        i = word
        out = 0
        for term in range(3):
            v = (i & 3) == 3 if term < k else (i & 1)
            out += v << term
            i >>= 1 + (term < k)
        order.append(out)
    return sorted(order) if form == "sorted" else order


def counts(form, k):
    repeat = form in ("plain", "beam", "repeat")
    return [
        (1 << k) if repeat else 3 ** (k - (i & ((1 << k) - 1)).bit_count())
        for i in range(8)
    ]


def problem(spec, form, k, mask):
    if form in ("plain", "beam"):
        return infer.task(spec, 0, mask)
    full, v = spec.axes(3 + k)
    if form == "repeat":
        inputs = v[:3]
    else:
        inputs = tuple([v[2 * j] & v[2 * j + 1] for j in range(k)] + list(v[2 * k :]))
        if form == "sorted":
            order = [r for r, n in enumerate(counts(form, k)) for _ in range(n)]
            inputs = tuple(
                sum(((r >> j) & 1) << i for i, r in enumerate(order)) for j in range(3)
            )
    a, b, c = [x ^ (full if mask & (1 << j) else 0) for j, x in enumerate(inputs)]
    return spec.Problem(
        inputs, spec.parts(a ^ b ^ c, (a & b) | (a & c) | (b & c), full), full
    )


def check_table(problem, form, k, mask):
    need(
        len(problem.inputs) == 3 and problem.mask == (1 << (8 << k)) - 1, "live signals"
    )
    for i, r in enumerate(indices(form, k)):
        seen = sum(((v >> i) & 1) << j for j, v in enumerate(problem.inputs))
        answers = [j for j, v in enumerate(problem.allowed) if (v >> i) & 1]
        need(seen == r and answers == [bits(0, mask, r)], "column or target mismatch")


def trial(spec, shrink, model, method, form, k, beam):
    tasks = [problem(spec, form, k, m) for m in range(8)]
    for m, p in enumerate(tasks):
        check_table(p, form, k, m)
    if method != "contract":
        model.visits.clear()
    programs, cost = shrink.reduce_batch(
        tasks, [7] * 8, model, limit=7, **{**SETTINGS, "beam": beam}
    )
    visits = (
        {} if method == "contract" else {str(a): b for a, b in model.visits.items()}
    )
    cases = [
        [infer.encode(s.verify(tasks[m])) for s in batch]
        for m, batch in enumerate(programs)
    ]
    print(form, k, beam, method, sum(map(bool, cases)), sum(cost), len(visits))
    return {
        "form": form,
        "k": k,
        "beam": beam,
        "method": method,
        "visits": visits,
        "calls": cost,
        "programs": cases,
        "counts": counts(form, k),
    }


def replay(doc):
    need(
        doc["plan"] == sha(PLAN)
        and doc["pinned"] == sha(LOCK)
        and doc["schema"] == "sv-row-test-1",
        "wrong registration or release",
    )
    need(canonical(doc["settings"]) == canonical(SETTINGS), "settings")
    groups = doc["groups"]
    need(len(groups) == len(MODES) * len(EXPERIMENTS), "row trial count")
    original = {}
    results = {}
    for item, ((form, k, beam), name) in zip(
        groups, product(EXPERIMENTS, MODES), strict=True
    ):
        need(
            [form, k, beam, name] == [item[t] for t in ("form", "k", "beam", "method")],
            "trial order",
        )
        rows = Counter(indices(form, k))
        need(
            min(item["counts"]) > 0
            and item["counts"] == [rows[i] for i in range(8)] == counts(form, k),
            "changed relation",
        )
        z = item["programs"]
        cost = item["calls"]
        visits = item["visits"]
        need(
            len(z) == len(cost) == 8
            and all(exact(v, 7 * beam + 1) and v > 0 for v in cost),
            "tasks or budget",
        )
        need(
            all(a in EXPERTS and type(b) is int and b > 0 for a, b in visits.items())
            and sum(visits.values())
            == (sum(cost) if name in ("sparse", "shift") else 0),
            "routing counts",
        )
        for m, proposals in enumerate(z):
            charges = [check_program(0, m, sol) for sol in proposals]
            need(
                sorted(charges) == charges
                and len({canonical(s) for s in proposals}) == len(proposals),
                "order or repeated program",
            )
        if form == "plain":
            original[name] = item
        elif k == 0 and beam == 12:
            need(
                canonical({**item, "form": "plain"}) == canonical(original[name]),
                "same-job identity",
            )
        results[form, k, beam, name] = item
    return results


def generate(spec, shrink, models, env):
    groups = [
        trial(spec, shrink, models[name], name, *detail)
        for detail, name in product(EXPERIMENTS, MODES)
    ]
    record = {
        "schema": "sv-row-test-1",
        "plan": sha(PLAN),
        "pinned": sha(LOCK),
        "settings": SETTINGS,
        "groups": groups,
    }
    replay(record)
    target = BUILD / "records"
    target.mkdir(exist_ok=False)
    for label, item in [("row-trials", record), ("environment", env)]:
        with (target / (label + ".json")).open("xb") as f:
            f.write(canonical(item))
    print("Checked all", len(groups) * 8, "conditions")
