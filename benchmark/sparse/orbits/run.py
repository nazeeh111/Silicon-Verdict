"""The model sees the two truth columns, never prices or a reference circuit."""

from itertools import product

from .. import infer
from ..program import BUILD, EXPERTS, LOCK, MODES, SETTINGS, canonical, exact, need, sha
from . import frame, witness

SHAPES = tuple(
    (method, form, 12) for method, form in product(MODES, ("uniform", "weighted"))
) + (("sparse", "original", 12), ("sparse", "original", 24), ("sparse", "opposite", 12))
LIMIT = 10


def rows(form):
    if form == "original":
        return list(range(8))
    need(form in ("weighted", "uniform", "opposite"), "table shape")
    multiplicity = {"uniform": (2, 2), "weighted": (3, 1), "opposite": (1, 3)}[form]
    return [row for row in range(8) for _ in range(multiplicity[row & 1])]


def task(spec, outputs, form):
    table = rows(form)
    full = (1 << len(table)) - 1

    def expand(f):
        return sum(((f >> r) & 1) << i for i, r in enumerate(table))

    signals = tuple(map(expand, frame.AXES))
    a, b = map(expand, outputs)
    result = spec.Problem(signals, spec.parts(a, b, full), full)
    need(result.exact(), "ambiguous truth table")
    return result


def sweep(spec, solver, model, method, form, beam):
    if method != "contract":
        model.visits.clear()
    cases = frame.checked()["cases"]
    records = []
    for start in range(0, len(cases), 8):
        batch = cases[start : start + 8]
        jobs = [task(spec, x["outputs"], form) for x in batch]
        solutions, calls = solver.reduce_batch(
            jobs, [LIMIT] * len(jobs), model, limit=LIMIT, **{**SETTINGS, "beam": beam}
        )
        for x, p, programs, num in zip(batch, jobs, solutions, calls, strict=True):
            records.append(
                {
                    "class": x["class"],
                    "calls": num,
                    "programs": [infer.encode(sol.verify(p)) for sol in programs],
                }
            )
    visits = (
        {} if method == "contract" else {str(k): v for k, v in model.visits.items()}
    )
    print(
        method,
        form,
        beam,
        sum(bool(r["programs"]) for r in records),
        sum(r["calls"] for r in records),
        flush=True,
    )
    return {
        "method": method,
        "form": form,
        "beam": beam,
        "visits": visits,
        "results": records,
    }


def validate(doc):
    need(
        doc["schema"] == "sv-orbits-1"
        and doc["plan"] == frame.PIN
        and doc["frame"] == sha(frame.FRAME)
        and doc["model"] == sha(LOCK),
        "source or table",
    )
    need(
        canonical(doc["settings"]) == canonical(SETTINGS) and doc["limit"] == LIMIT,
        "hyperparameters",
    )
    frame_cases = frame.checked()["cases"]
    out = {}
    for setting, run in zip(SHAPES, doc["runs"], strict=True):
        method, form, beam = setting
        need(
            [method, form, beam] == [run[k] for k in ("method", "form", "beam")],
            "method order",
        )
        count = 0
        best = []
        for case, record in zip(frame_cases, run["results"], strict=True):
            need(record["class"] == case["class"], "task order")
            calls = record["calls"]
            need(exact(calls, 1 + LIMIT * beam), "calls")
            count += calls
            programs = record["programs"]
            charges = [
                witness.check(case["outputs"], candidate) for candidate in programs
            ]
            need(
                len(set(map(canonical, programs))) == len(programs)
                and sorted(charges) == charges,
                "program order or duplicate",
            )
            best.append(charges[0] if charges else None)
        visits = run["visits"]
        need(
            all(k in EXPERTS and type(v) is int and v > 0 for k, v in visits.items())
            and sum(visits.values()) == (count if method in ("sparse", "shift") else 0),
            "expert count",
        )
        out[setting] = best, count
    return out


def generate(spec, solver, models, env):
    groups = [sweep(spec, solver, models[m], m, f, b) for m, f, b in SHAPES]
    doc = {
        "schema": "sv-orbits-1",
        "plan": frame.PIN,
        "frame": sha(frame.FRAME),
        "model": sha(LOCK),
        "limit": LIMIT,
        "settings": SETTINGS,
        "runs": groups,
    }
    validate(doc)
    root = BUILD / "records"
    root.mkdir(exist_ok=False)
    for name, payload in (("environment", env), ("trial", doc)):
        with (root / (name + ".json")).open("xb") as stream:
            stream.write(canonical(payload))
    print("validated", len(groups) * len(frame.checked()["cases"]), "cases")
