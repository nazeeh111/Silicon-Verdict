"""Check the hard words with a byte-programmed RTL bench and dense rational solve."""

import argparse
import csv
import gzip
import io
import json
import subprocess
import tempfile
from pathlib import Path

from .. import direct
from . import recount as r
from .recount import HERE, require, sha


def select(doc, raw):
    from operator import itemgetter

    cases = {0, 65535, 1, *doc["examples"].values()}
    cases.update(
        info["first_high_lower"] for info in doc["policies"].values() if info["wrong"]
    )
    smallest = None
    worst = None
    extreme = []
    for row in csv.reader(io.StringIO(raw.decode("ascii").split("\n", 1)[1])):
        i = int(row[0])
        if any(row[r.HEADER.index(k)] != row[19] for k in ("seven", "midpoint")):
            cases.add(i)
        s = list(map(int, itemgetter(30, 31, 42, 43)(row)))
        a, b = s[:2], s[2:]
        x, y = (a, b) if a[1] < b[0] else (b, a)
        lo, hi = r.radius(x, y)
        extreme.append((lo, hi, i))
        if smallest is None or (hi, i) < smallest:
            smallest = (hi, i)
        if worst is None or (lo, -i) > worst:
            worst = (lo, -i)
    cases.update((smallest[1], -worst[1]))
    lo_bound = min(l for l, h, i in extreme if i != smallest[1])
    hi_bound = max(h for l, h, i in extreme if i != -worst[1])
    require(
        0 < len(cases) <= 256 and None not in cases, "unexpected number of witnesses"
    )
    return sorted(cases), {
        "least_radius": smallest[1],
        "greatest_radius": -worst[1],
        "least_unique": lo_bound > smallest[0],
        "greatest_unique": hi_bound < worst[0],
    }


def capture(mode, selected):
    from asic.product.pincheck import pin

    from . import activity, gateproof

    planes, probes, data, chip, models = activity.terminal(mode, False)
    trial = gateproof.read()["records"][mode]["report"]
    require(
        data["planes"] == trial["planes"]
        and data["pins"] == trial["pins"]
        and data["net"] == trial["net"],
        "different driver set",
    )
    taps = ",\n       ".join(pin(probes[key]) for key in sorted(planes))
    template = (HERE / "witness.sv").read_text()
    text = (
        template.replace("OBSERVATIONS", taps)
        .replace("ENDPOINT", str(len(probes) - 1))
        .replace("LAST_WORD", str(len(selected) - 1))
    )
    path = Path("build/toggles/shift-witness")
    path.mkdir(exist_ok=True, parents=True)
    w = Path(tempfile.mkdtemp(dir=path, prefix=mode + "-"))
    for k, v in {**models, "tb.sv": text.encode(), "chip.v": chip}.items():
        (w / k).write_bytes(v)
    (w / "cases.txt").write_text("".join(f"{i:04x}\n" for i in selected))
    subprocess.run(
        [
            "iverilog",
            "-g2012",
            "-s",
            "witness",
            "-o",
            "sparse.vvp",
            *models,
            "chip.v",
            "tb.sv",
        ],
        cwd=w,
        check=True,
        timeout=1200,
    )
    logs = subprocess.check_output(
        ["vvp", "sparse.vvp"], cwd=w, text=True, timeout=2400
    )
    traces = direct.received(logs, len(probes), selected)
    for n in selected:
        for loc, sample in enumerate(traces[str(n)]):
            expected = "".join(
                str((planes[key][loc] >> n) & 1) for key in sorted(planes)
            )
            require(sample == expected, "alternate register load mismatch")
    return traces


def solve(mode, traces):
    doc, raw, _, _ = r.load(mode)
    projected = json.loads(
        gzip.decompress((HERE / mode / "projected.json.gz").read_bytes())
    )
    words, extrema = select(doc, raw)
    require(sorted(map(int, traces)) == words, "wrong witness list")
    keep = {
        int(row[0]): row
        for row in csv.reader(io.StringIO(raw.decode("ascii").split("\n", 1)[1]))
        if row[0] in traces
    }
    solutions = {w: [] for w in words}
    for j, name in enumerate(r.SIDES):
        model = projected["cases"][name]["model"]
        system = direct.terms(model)
        for w in words:
            a, b = traces[str(w)]
            require(
                len(a) == len(b) == len(system[0]) and not set(a + b) - {"0", "1"},
                "unreadable sample",
            )
            x = [int(v) - int(u) for u, v in zip(a, b, strict=True)]
            result = direct.values(model, system, x)
            s = list(map(int, keep[w][20 + 12 * j : 32 + 12 * j]))
            require(
                len(result) == 6
                and all(
                    s[2 * i] <= v * 50000 <= s[2 * i + 1] for i, v in enumerate(result)
                ),
                "direct score outside bounds",
            )
            solutions[w].append(result)
        print(mode, name, len(words), "direct checks", flush=True)
    return {
        "assignment": mode,
        "cases": words,
        "extrema": extrema,
        "board_data": False,
        "approval": False,
        "status": "HOLD",
        "rows": doc["word_records_sha256"],
        "projected": doc["projection"],
        "fixture": sha((HERE / "witness.sv").read_bytes()),
        "traces": traces,
        "west_minus_east": {str(w): direct.difference(q) for w, q in solutions.items()},
    }


def run(mode, simulate=False, save=False):
    stored = HERE / mode / "witness.json"
    if simulate:
        doc, raw, _, _ = r.load(mode)
        selected, _ = select(doc, raw)
        print("witnesses", mode, selected, flush=True)
        traces = capture(mode, selected)
    else:
        traces = json.loads(stored.read_bytes())["traces"]
    report = solve(mode, traces)
    buf = (json.dumps(report, sort_keys=True, indent=2) + "\n").encode()
    if save:
        require(simulate, "record needs independent bench")
        with stored.open("xb") as fp:
            fp.write(buf)
    require(stored.read_bytes() == buf, "different witness replay")
    print("Checked", mode, len(traces), report["extrema"], sha(buf))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("mixed", "swapped"))
    p.add_argument("--simulate", action="store_true")
    p.add_argument("--record", action="store_true")
    opt = p.parse_args()
    run(opt.mode, opt.simulate, opt.record)
