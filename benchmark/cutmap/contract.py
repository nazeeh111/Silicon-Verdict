"""Reproduce a compiler-dependent tie with no native arithmetic assumptions."""

import argparse
import json
import tempfile
from fractions import Fraction as Q
from pathlib import Path

from . import fixed as f
from . import infer, issue, truth
from .fixed import check, sha

DIFF = "k89x105"
REMOTE = "e1da4cf1dc7f55ed82801b4428bfab96c0ad9430"
ID = "50523444284"
BUILD = "22e37e3c038de0cd875476040d17479c82414e62"
KEY = "audit/cutmap/records/reissue.json"
MANIFEST = "fc2c4ae9751bbf52df5d28c36ddda54dcb92f68d97697917a5c8b1e4c218101d"
DIGEST = "72aae6b0cf983c1cefd7ce131be21e4073b5145d343bed154eeb9ff2bca1fc54"
DOC = f.HERE / "rounding"
REFERENCE = DOC / "linux.json"
WITNESS = DOC / "witness.json"


def failure(data, raw=False, fetch=False):
    payload = REFERENCE.read_bytes()
    check(sha(payload) == DIGEST, "changed Linux data")
    if raw or fetch:
        from manufacturing.records import tree

        s = tree(REMOTE, fetch)
        m = json.loads(s["manifest.json"])
        check(
            sha(s["manifest.json"]) == MANIFEST
            and m["conclusion"] == "failure"
            and m["html_url"]
            == "https://github.com/nazeeh111/Silicon-Verdict/actions/runs/" + ID
            and m["head_sha"] == BUILD
            and m["files"] == {KEY: DIGEST}
            and s[KEY] == payload,
            "failed workflow identity",
        )
    doc = json.loads(payload)
    check(
        doc["ledger"] == f.ISSUED
        and doc["policy"] == f.TRACE
        and doc["library"] == infer.LIB,
        "different inputs",
    )
    changes = []
    check(
        [r["task"] for r in doc["rows"]] == list(data["screen"]),
        "incomplete compiler control",
    )
    panel = {}
    for r in doc["rows"]:
        t = r["task"]
        orig = data["screen"][t]
        check(
            r["graph_equal"] is True and r["source"] == sha(orig["aag"].encode()),
            "front-end drift",
        )
        alt = r.get("new_covers", orig["covers"])
        check(
            (orig["covers"] == alt) == r["identical"] and set(alt) == set(f.AI),
            "unaccounted change",
        )
        for key, w in alt.items():
            if w != orig["covers"][key]:
                changes.append((t, key))
                check(
                    truth.equations(orig["x"], orig["y"], w["rtl"])
                    == (data["truth"][t], w["gates"], w["depth"])
                    and sha(w["rtl"].encode()) == w["source_sha256"],
                    "wrong Linux equation",
                )
                check(
                    all(
                        w[k] == orig["covers"][key][k]
                        for k in ("gates", "depth", "units")
                    ),
                    "different size",
                )
        panel[t] = alt
    check(changes == [(DIFF, "zero")], "different control")
    return panel


def rounded(a, b, c, join):
    a, b, c = Q(a), Q(b), Q(c)
    u = a * b
    return float(c + (u if join else Q(float(u))))


def initialize(g, join):
    # This case uses the all-zero MLP. Its exponential evaluates to one.
    # Compute the exact rational expression and round to binary64 once
    # (fused) or after each of the multiplication and addition (separate).
    start, table, feat = g.arr
    scales = [0.0, 0.0] + [float(Q(1, int(x))) for x in feat[2:, 0]]
    check(all(v == int(v) and v > 0 for v in feat[:, 0]), "non-integral fanout")
    costs = [0.0] * g.n
    picks = [-1] * g.n
    values = {}
    for i in range(3, g.first, 2):
        costs[i] = 2.0
        picks[i] = int(start[i])
    for i in range(g.first, g.n, 2):
        for t in (i, i + 1):
            costs[t] = 1e30
            for k in range(int(start[t]), int(start[t + 1]) - 1):
                row = table[k]
                c = float(row[0])
                trace = []
                for v in row[1:]:
                    v = int(v)
                    old = c
                    c = rounded(costs[v], scales[v], c, join)
                    if v:
                        trace.append(
                            [v, costs[v].hex(), scales[v].hex(), old.hex(), c.hex()]
                        )
                values[k] = {
                    "sum": c.hex(),
                    "terms": trace,
                    "cell": g.tags[k][0],
                    "integer": int(row[0]),
                }
                if c < costs[t]:
                    picks[t] = k
                    costs[t] = c
        for t in (i, i + 1):
            if costs[t] > 2 + costs[t ^ 1]:
                costs[t] = 2 + costs[t ^ 1]
                picks[t] = int(start[t + 1]) - 1
    return picks, costs, values


def witness(data):
    f.WORK.mkdir(exist_ok=True, parents=True)
    tmp = Path(tempfile.mkdtemp(dir=f.WORK, prefix="terms-"))
    _, eng = infer.setup(tmp / "engine")
    graph = tmp / "source.aag"
    graph.write_text(data["screen"][DIFF]["aag"])
    g = eng.Graph(graph)
    a, b = initialize(g, False), initialize(g, True)
    changes = [i for i, (u, v) in enumerate(zip(a[0], b[0], strict=True)) if u != v]
    check(changes, "expected different initialization")
    t = changes[0]
    keys = sorted({a[0][t], b[0][t]})
    d = {
        "ledger": f.ISSUED,
        "task": DIFF,
        "mapper": "zero",
        "first_different_literal": t,
        "changed_initial_picks": changes,
        "alternatives": keys,
        "calculation": {},
    }
    for label, z in zip(("separate", "fused"), (a, b), strict=True):
        d["calculation"][label] = {
            "pick": z[0][t],
            "cost": z[1][t].hex(),
            "values": {str(k): z[2][k] for k in keys},
        }
    validate(d)
    return d


def validate(w):
    check(
        w["task"] == DIFF
        and w["ledger"] == f.ISSUED
        and w["mapper"] == "zero"
        and w["first_different_literal"] == min(w["changed_initial_picks"]),
        "witness source",
    )
    picks = []
    for mode, join in (("separate", False), ("fused", True)):
        d = w["calculation"][mode]
        a = {}
        for k in w["alternatives"]:
            v = d["values"][str(k)]
            c = float(v["integer"])
            for _, x, y, prev, total in v["terms"]:
                check(c.hex() == prev, "broken chain")
                c = rounded(float.fromhex(x), float.fromhex(y), c, join)
                check(c.hex() == total, "wrong rounding")
            check(c.hex() == v["sum"], "wrong sum")
            a[k] = c
        pick = min(a, key=lambda k: (a[k], k))
        check(pick == d["pick"] and a[pick].hex() == d["cost"], "wrong choice")
        picks.append(pick)
    check(
        sorted(picks) == w["alternatives"] and len(set(picks)) == 2,
        "no rounding sensitivity",
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--generate", action="store_true")
    args = cli.parse_args()
    data = issue.read()
    alt = failure(data, args.raw, args.fetch)
    if args.generate:
        w = witness(data)
        if not WITNESS.exists():
            with WITNESS.open("xb") as o:
                o.write(f.clean(w))
        check(WITNESS.read_bytes() == f.clean(w), "different witness")
    sample = json.loads(WITNESS.read_bytes())
    validate(sample)
    print(
        "First changed zero-weight choice",
        sample["first_different_literal"],
        sample["alternatives"],
    )
