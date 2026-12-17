"""Independent certificate from the recorded uncertainty-band crossings.

The only dependencies are the standard library and the two pinned sets of
printed crossings. No sweep, phase model or floating point enters the proof.
"""

import argparse
import csv
import itertools
import json
import subprocess
from fractions import Fraction as Q
from hashlib import sha256
from io import StringIO
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE / "records"
PIN = "03d02d1f98aaa25c03d1ee0dd24f827bc092ce9c3b263675e74a63ba99f59a97"
T = Q(1532)
U = Q(2)
OUT = ROOT / "separation.csv"
REPORT = ROOT / "separation.json"


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def sealed(path, pin):
    data = path.read_bytes()
    check(sha256(data).hexdigest() == pin, "changed " + path.name)
    return json.loads(data)


def certificate(wave):
    """All inputs are rational picoseconds measured from the acquisition origin."""
    pulses = wave["crossings"]
    lines = [tuple(Q(z) for z in pulses[str(level)]) for level in (19, 49, 50, 51, 81)]
    check(len(pulses) == 5 and all(len(a) == 4 for a in lines), "two pulses required")
    order = [Q(wave["start"])]
    for j, edges in enumerate(zip(*lines, strict=True)):
        order.extend(edges if j % 2 == 0 else reversed(edges))
    order.append(Q(wave["stop"]))
    check(
        all(x < y for x, y in itertools.pairwise(order)),
        "extra, missing or misplaced edge",
    )
    _, lower, half, upper, _ = lines
    actual = half[2] - half[0]
    right = upper[2] - lower[0]
    width = max(abs(x - y) for x, y in zip(lower, upper, strict=True))
    check(0 < actual < right and width > 0, "invalid extrema")
    return {"period": actual, "right": right, "width": width}


def limit(first, second, u):
    """Upper bound on a guaranteed lead of the second policy over the first."""
    check(first["period"] < T < second["period"] and u >= 0, "orientation")
    q1, q2 = first["right"], second["right"]
    return max(0, T - q1 - u) - (q2 + u - T)


def compute():
    record = sealed(ROOT / "study.json", PIN)
    check(record["physical"] is record["approved"] is False, "wrong evidence class")
    table = StringIO()
    writer = csv.writer(table, lineterminator="\n")
    writer.writerow(
        [
            "voltage",
            "layout",
            "trial",
            "command",
            "solver",
            "period_ps",
            "q_ps",
            "max_band_ps",
        ]
    )
    data = {}
    for model, folder in (("rational", ROOT), ("binary64", ROOT / "binary64")):
        refs = record["voltage_models"][model]["inputs"]
        data[model] = {"b": [], "c": []}
        for mode, test, key in itertools.product(
            ("four", "exchange4"), ("original", "draw0"), "bc"
        ):
            anchor = refs[f"{mode}/{test}/{key}"]
            obs = sealed(folder / f"{mode}-{test}-{key}.json", anchor)
            check(
                (obs["mode"], obs["trial"], obs["level"]) == (mode, test, key),
                "case binding",
            )
            for setting in ("base", "fine"):
                item = obs["records"][setting]
                wave = item["channels"]["clk"]["signal"]
                proof = certificate(wave)
                data[model][key].append(proof)
                writer.writerow([model, mode, test, key, setting, *proof.values()])
    models = {}
    for model, bank in data.items():
        a, b = bank["b"], bank["c"]
        check(len(a) == len(b) == 8, "missing traces")
        pairs = list(itertools.product(a, b))
        # Use independent choices for the two commands. A common phase,
        # layout or solver is a restriction of this larger class.
        margin = max(limit(x, y, U) for x, y in pairs)
        trimmed = max(T - (x["right"] + y["right"]) / 2 for x, y in pairs)
        widths = min(v["width"] for v in a + b)
        separation = max(limit(x, y, widths) for x, y in pairs)
        check(all(x["right"] + U < T for x in a), "clamp branch changed")
        check(margin < 0 and 0 < trimmed < widths and separation < 0, "strict gap lost")
        models[model] = {
            "comparisons": len(pairs),
            "minimum_q_ps": {
                k: str(min(v["right"] for v in vs)) for k, vs in bank.items()
            },
            "minimum_max_band_ps": str(widths),
            "supremum_bound_on_lead_ps": str(margin),
            "necessary_u_below_ps": str(trimmed),
            "uniform_zero_u_bound_on_lead_ps": str(separation),
        }
    encoded = table.getvalue().encode()
    report = {
        "schema": "sv-threshold-separation-1",
        "phase_study": PIN,
        "csv": sha256(encoded).hexdigest(),
        "target_ps": int(T),
        "uncertainty_ps": int(U),
        "evidence": "inequality_on_simulated_voltages",
        "physical": False,
        "approved": False,
        "models": models,
    }
    return encoded, (json.dumps(report, sort_keys=True, indent=2) + "\n").encode()


def formal():
    expected = ["unsat", "unsat", "unsat", "unsat", "sat", "sat"]
    for tool in (["z3", "-T:120"], ["cvc5", "--incremental", "--tlimit=115000"]):
        p = subprocess.run(
            [*tool, str(HERE / "separation.smt2")],
            capture_output=True,
            text=True,
            check=True,
            timeout=180,
        )
        check(
            p.stdout.split() == expected and not p.stderr.strip(),
            "counterexample solver",
        )
        print(tool[0], "4 infeasible counterexamples and 2 controls", flush=True)


def main():
    cmd = argparse.ArgumentParser(description=__doc__)
    cmd.add_argument("--record", action="store_true")
    cmd.add_argument("--solve", action="store_true")
    args = cmd.parse_args()
    rows, proof = compute()
    if args.record:
        check(not OUT.exists() and not REPORT.exists(), "existing certificate")
        OUT.write_bytes(rows)
        REPORT.write_bytes(proof)
    check(
        OUT.read_bytes() == rows and REPORT.read_bytes() == proof,
        "replacement calculation",
    )
    for k, row in json.loads(proof)["models"].items():
        # Floating-point conversion is for terminal display only.
        print(
            k,
            row["comparisons"],
            {t: float(Q(v)) for t, v in row.items() if isinstance(v, str)},
            {t: float(Q(v)) for t, v in row["minimum_q_ps"].items()},
        )
    if args.solve:
        formal()


if __name__ == "__main__":
    main()
