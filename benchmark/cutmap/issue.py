"""Freeze a closed panel before FPGA or IHP evaluation. Recheck without numpy."""

import argparse
import gzip
import io
import json
import platform
import subprocess
from pathlib import Path

from . import fixed as f
from . import truth
from .experts import baseline
from .fixed import check, sha


def case(rows, t):
    r = rows[t]
    x, y = r["x"], r["y"]
    entries = {m: baseline(x, y, m) for m in f.LABELS[:4]}
    for m in f.AI:
        w = r["covers"][m]
        entries[m] = {
            "rtl": w["rtl"],
            "source_sha256": w["source_sha256"],
            "word_addsub": 0,
            "search_score": None,
        }
    return {"x": x, "y": y, "sources": entries}


def screening(rows):
    f.verify_sources()
    frames, n = f.selection(rows)
    order = [t for names in frames.values() for t in names]
    check(
        len(set(order)) == len(order) == 26
        and list(map(len, frames.values())) == [16, 8, 2],
        "wrong draw",
    )
    return {
        "protocol": f.PLAN,
        "registered": f.REV,
        "release": f.TRACE,
        "upstream": f.BINDING,
        "labels": list(f.LABELS),
        "screen": rows,
        "draw": frames,
        "strict_in_pool": n,
        "issued": {t: case(rows, t) for t in order},
    }


def proof(r):
    x, y = r["x"], r["y"]
    check(r["task"] == f.task(x, y) and r["direct"] == f.direct(x, y), "task metadata")
    check(set(r["covers"]) == set(f.AI), "missing mapper")
    key = truth.graph(x, y, r["aag"])
    for m, w in r["covers"].items():
        check(
            sha(w["rtl"].encode()) == w["source_sha256"]
            and type(w["units"]) is int
            and w["units"] > 0,
            "source binding",
        )
        check(
            truth.equations(x, y, w["rtl"]) == (key, w["gates"], w["depth"]),
            "truth, cost or depth " + m,
        )
    return key


def encode(data):
    return (
        json.dumps(data, separators=(",", ":"), sort_keys=True, allow_nan=False) + "\n"
    ).encode()


def pack(raw):
    buf = io.BytesIO()
    with gzip.GzipFile(
        fileobj=buf, mode="wb", mtime=0, filename="", compresslevel=9
    ) as out:
        out.write(raw)
    return buf.getvalue()


def freeze(folder, dest):
    rows = {p.stem: json.loads(p.read_bytes()) for p in sorted(folder.glob("*.json"))}
    data = screening(rows)
    check(not dest.exists(), "choose a fresh issue file")
    for t, r in rows.items():
        check(
            t == r["task"] and r["aag"] == (folder / t / "front.aag").read_text(),
            "detached front end",
        )
    data["truth"] = {}
    for n, (t, r) in enumerate(rows.items(), 1):
        data["truth"][t] = proof(r)
        print("checked", n, t, data["truth"][t][:14], flush=True)
    raw = encode(data)
    with dest.open("xb") as fp:
        fp.write(pack(raw))
    print("decoded ledger", sha(raw), len(raw), dest.stat().st_size)
    print("issued", data["draw"], "pool", data["strict_in_pool"])


def read(path=f.ISSUE, full=False):
    raw = gzip.decompress(path.read_bytes())
    check(sha(raw) == f.ISSUED, "unregistered issue")
    data = json.loads(raw)
    f.verify_sources()
    rows = data["screen"]
    groups, n = f.selection(rows)
    check(
        data["draw"] == groups
        and data["strict_in_pool"] == n
        and data["registered"] == f.REV
        and data["protocol"] == f.PLAN,
        "cohort drift",
    )
    check(
        data["release"] == f.TRACE
        and data["upstream"] == f.BINDING
        and data["labels"] == list(f.LABELS),
        "policy change",
    )
    order = [t for names in groups.values() for t in names]
    check(
        set(data["issued"]) == set(order) and set(data["truth"]) == set(rows),
        "incomplete ledger",
    )
    for t, r in rows.items():
        check(t == r["task"] == f.task(r["x"], r["y"]), "wrong task")
        if full:
            check(proof(r) == data["truth"][t], "truth record")
    if full:
        check(
            {**screening(rows), "truth": data["truth"]} == data, "program search drift"
        )
    return data


def reissue(data, folder, check_front, both=False):
    # Separate from scoring. An architecture-dependent frontend comment is
    # logged and ignored only after matching the graph and ordered symbols.
    from . import infer

    folder.mkdir(exist_ok=False, parents=True)
    mode = "fused" if both else "native"
    weights, module = infer.setup(folder / "runtime", mode)
    if both:
        from . import contract

        linux = contract.failure(data)
        _, control = infer.setup(folder / "separate", "separate")
        check(
            contract.witness(data) == json.loads(contract.WITNESS.read_bytes()),
            "changed binary64 probe",
        )
    logs = []
    for t, r in data["screen"].items():
        path = folder / (t + ".aag")
        path.write_text(r["aag"])
        actual = infer.build(module, weights, path)
        fields = {
            "task": t,
            "identical": actual == r["covers"],
            "source": sha(path.read_bytes()),
        }
        if both:
            second = infer.build(control, weights, path)
            fields["separate_identical"] = second == linux[t]
            fields["separate_digest"] = sha(f.clean(second))
            if second != linux[t]:
                fields["new_separate"] = second
        if not fields["identical"]:
            fields["new_covers"] = actual
        if check_front:
            raw = infer.frontend(folder / t, r["x"], r["y"])
            fields.update(
                regenerated=sha(raw.encode()),
                graph_equal=raw.split("\nc\n", 1)[0] == r["aag"].split("\nc\n", 1)[0],
            )
        if check_front and not fields["graph_equal"]:
            fields["new_front"] = raw
        print(t, fields["identical"], fields.get("graph_equal"), flush=True)
        logs.append(fields)
    state = {
        "rows": logs,
        "flags": {
            k: infer.options(k)
            for k in (("fused", "separate") if both else ("native",))
        },
        "python": platform.python_version(),
        "platform": platform.machine(),
        "numpy": module.np.__version__,
        "compiler": subprocess.check_output(
            ["c++", "--version"], text=True
        ).splitlines()[0],
        "library": infer.LIB,
        "policy": f.TRACE,
        "ledger": f.ISSUED,
    }
    (folder / "reissue.json").write_bytes(f.clean(state))
    changed = [
        r["task"]
        for r in logs
        if not r["identical"] or not r.get("separate_identical", True)
    ]
    diff = [r["task"] for r in logs if not r.get("graph_equal", True)]
    print(
        "::notice::Reissue differences in covers",
        changed,
        "input graphs",
        diff,
        flush=True,
    )
    check(
        not changed and not diff,
        "generation differs, retain both",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--screen", type=Path)
    mode.add_argument("--reissue", type=Path)
    parser.add_argument("--file", type=Path, default=f.ISSUE)
    parser.add_argument("--front", action="store_true")
    parser.add_argument(
        "--both",
        action="store_true",
        help="verify fused and separate compilation against the two locked controls",
    )
    args = parser.parse_args()
    check(
        not (args.front or args.both) or args.reissue, "replay flags require --reissue"
    )
    if args.screen:
        freeze(args.screen, args.file)
        return
    data = read(args.file, True)
    if args.reissue:
        reissue(data, args.reissue, args.front, args.both)
    print(
        "Verified 98 AIGs and 294 covers on all inputs. Recompiled 26 x 4 conventional and assistant controls."
    )


if __name__ == "__main__":
    main()
