"""Generate only the registered interstitial gap challenge, preserving the two anchors."""

import argparse
import json
from itertools import product
from pathlib import Path

from ..inputs import check, digest
from ..results import dump, write_new
from ..spice import solve, trace
from . import reference, scoring

HERE = Path(__file__).resolve().parent
INDEX = HERE / "interval-plan.json"
DIRECTIONS = ("0001", "1010")
GAPS = range(90, 181)


def render(library, method, word, gap):
    check(type(gap) is int and gap in GAPS and word in DIRECTIONS, "Challenge scope")
    uv, xy = word[:2], word[2:]
    a, b = [int(d) * 90 for d in xy]
    base, signals = reference.surface("ss", method, uv, a, b, library)
    node = "a" if a else "b"
    pattern = f"vin{node} in{node} 0 pwl("
    (line,) = [s for s in base.splitlines() if s.startswith(pattern)]
    check(line.count("2090p") == line.count("2190p") == 1, "Launch template")
    replacement = line.replace("2090p", f"{2000 + gap}p").replace(
        "2190p", f"{2100 + gap}p"
    )
    deck = base.replace(line, replacement)
    check(
        sum(x != y for x, y in zip(base.splitlines(), deck.splitlines(), strict=True))
        == int(gap != 90),
        "More than one input source changed",
    )
    return deck, signals


def trials():
    for method, word, gap in product(("trap", "gear"), DIRECTIONS, GAPS):
        uv = word[:2]
        a, b = [gap * int(x) for x in word[2:]]
        yield reference.spec_id("ss", method, uv, a, b), method, word, gap, a, b


def plan(library):
    previous = scoring.ingest(scoring.RUNS)
    registry = {}
    for key, m, w, g, a, b in trials():
        deck, sigs = render(library, m, w, g)
        registry[key] = digest(deck.encode())
        if g in (90, 180):
            check(registry[key] == previous[key]["deck_sha256"], "Changed anchor")
            direct, observables = reference.surface("ss", m, w[:2], a, b, library)
            check((deck, sigs) == (direct, observables), "Different control waveform")
        else:
            check(key not in previous, "Reused holdout")
    check(len(registry) == len(set(registry.values())) == 364, "Gap membership")
    return {
        "schema": "sv-interior-1",
        "physical": False,
        "measurements": 0,
        "case_count": len(registry),
        "hypotheses": {"any_strict_miss": True, "at_120_ps": True},
        "nominal_loss_limit_fJ": "1/20",
        "weights": {"0001": 1, "1010": 42},
        "controls": [90, 180],
        "gap_ps": [90, 180],
        "step_ps": 1,
        "sources": {
            k: digest((HERE / k).read_bytes())
            for k in (
                "reference.py",
                "reference.jsonl",
                "interval.md",
                "interior.py",
                "limits.json",
            )
        },
        "deck_map": digest(json.dumps(registry, sort_keys=True).encode()),
    }


def run(root, library, anchors_only):
    root.mkdir(exist_ok=True, parents=True)
    for key, method, word, gap, a, b in trials():
        if anchors_only and gap not in (90, 180):
            continue
        deck, signals = render(library, method, word, gap)
        sha = digest(deck.encode())
        p = root / (key + ".json")
        if p.exists():
            old = json.loads(p.read_bytes())
            check(
                old["deck_sha256"] == sha and old["identity"] == key,
                "Different previous gap",
            )
            continue
        log, raw, version = solve(deck, timeout=1800)
        data, trace_id = trace(raw, signals, log)
        charges = reference.evaluate(data, log, "ss", method, word[:2], a, b)
        row = {
            "identity": key,
            "ngspice": version,
            "deck_sha256": sha,
            "data_sha256": trace_id,
            "points": len(data["time"]),
            "readings": charges,
        }
        write_new(p, dump(row))
        print(key, row["points"], flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--prepare", action="store_true")
    p.add_argument("--run", type=Path)
    p.add_argument("--anchors-only", action="store_true")
    args = p.parse_args()
    check(not (args.prepare and args.run), "Seal and run separately")
    lib = reference.prepare("ss")
    expected = plan(lib)
    if args.prepare:
        write_new(INDEX, dump(expected))
    check(INDEX.read_text() == dump(expected), "Changed challenge")
    print(
        "Verified 364 schedule entries with 8 archival endpoints.",
        expected["deck_map"],
        flush=True,
    )
    if args.run:
        run(args.run, lib, args.anchors_only)
