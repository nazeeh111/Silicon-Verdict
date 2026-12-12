"""Reanalyze two public instrument datasets without importing project acquisition code."""

import argparse
import csv
from collections import Counter
from fractions import Fraction as F
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import re
import subprocess
from statistics import mean, median

HERE = Path(__file__).resolve().parent
INPUT = HERE / "jnw"
TRAIN = (0, 3, 6, 9, 13)
SENSORS = ("GR06", "GR07")
ORIGIN = "ckdur/asicone_sg13g2"
REV = "4e61b8615d57dcd5026343e0f022a0949b020b3a"
RAW = {
    "run1.uart.log": "2c81c272c05a91dbcf02858ff81952e4de7d595351fb44f465708433bb84af58",
    "sim.csv": "4385bf3b41b2dbec5c86000ff59c37c65d6cbd5252c56c7f53e3daf5b4f240db",
    "pex_summary.csv": "6e2c322aa0d0f813106fa551759fa27b531d60866bf0c21889cabac5f10484d8",
}
JNW = {
    "summary": "8660f836c5c147e951f9c8385924ff7aae436b35104467701a89ca00640894ff",
    "trace": "31ebaaacad925930684612558736f90c21101fb3ba0245f0987376581ab691f8",
}
ROOT = HERE.parent
OUTPUT = HERE / "results.json"


def require(test, message):
    if not test:
        raise ValueError(message)


def tables(kind):
    blob = (INPUT / ("2026-08-03_chamber_" + kind + ".csv")).read_bytes()
    require(sha256(blob).hexdigest() == JNW[kind], "chamber file digest mismatch")
    return list(csv.DictReader(io.StringIO(blob.decode()), strict=True))


def points():
    rows = sorted(tables("summary"), key=lambda row: F(row["set_c"]))
    require(
        len(rows) == 14
        and all(F(r["set_c"]) == 5 * (i + 1) for i, r in enumerate(rows)),
        "different frame",
    )
    return rows


def polynomial(rows, sensor, degree):
    """Tiny exact normal equations. Rates are normalized to each training fold."""
    x = [F(row[sensor + "_rate_hz"]) for row in rows]
    y = [F(row["ref_c"]) for row in rows]
    offset = x[0]
    scale = x[-1] - offset
    require(
        scale > 0 and degree in (1, 2) and len(rows) > degree,
        "unidentified calibration",
    )
    u = [(v - offset) / scale for v in x]
    size = degree + 1
    a = [
        [sum(t ** (i + j) for t in u) for j in range(size)]
        + [sum(t**i * v for t, v in zip(u, y, strict=True))]
        for i in range(size)
    ]
    for i in range(size):
        p = a[i][i]
        require(p > 0, "singular design")
        a[i] = [v / p for v in a[i]]
        for j in range(size):
            if i != j:
                a[j] = [v - a[j][i] * w for v, w in zip(a[j], a[i], strict=True)]
    coef = [row[-1] for row in a]

    def predict(row):
        r = (F(row[sensor + "_rate_hz"]) - offset) / scale
        return sum(r**i * c for i, c in enumerate(coef))

    return predict


def trace_check(rows):
    time = -1.0
    counts = Counter()
    off = 0
    for r in tables("trace"):
        t = float(r["t_rel_s"])
        require(time < t and math.isfinite(t), "nonmonotone elapsed time")
        time = t
        require(r["chamber_on"] in ("0", "1"), "unknown status")
        if r["chamber_on"] == "0":
            off += 1
            continue
        for name in ("chamber_actual_c", "GR07_rate_hz", "GR06_rate_hz"):
            require(math.isfinite(float(r[name])), "invalid sample")
        counts[int(F(r["chamber_set_c"]))] += 1
    require(
        set(counts) == {int(F(r["set_c"])) for r in rows}
        and sum(counts.values()) + off == 7405,
        "incomplete trace",
    )
    return dict(
        samples=sum(counts.values()),
        chamber_off=off,
        active_rows_by_setpoint={str(k): v for k, v in sorted(counts.items())},
    )


def rounded(x):
    return round(float(x), 8)


def temperature():
    rows = points()
    training = [rows[i] for i in TRAIN]
    held = [row for i, row in enumerate(rows) if i not in TRAIN]
    out = {
        "split_c": [int(F(r["set_c"])) for r in training],
        "trace": trace_check(rows),
        "models": {},
    }
    for degree, tag in ((1, "affine"), (2, "quadratic")):
        cv = {}
        guesses = {}
        for name in SENSORS:
            errors = []
            for i, p in enumerate(training):
                estimate = polynomial(training[:i] + training[i + 1 :], name, degree)
                errors.append(abs(estimate(p) - F(p["ref_c"])))
            cv[name] = mean(errors)
            fitted = polynomial(training, name, degree)
            guesses[name] = [fitted(p) for p in held]
        choice = min(SENSORS, key=cv.__getitem__)
        errors = {
            name: [abs(y - F(r["ref_c"])) for y, r in zip(pred, held, strict=True)]
            for name, pred in guesses.items()
        }
        errors["average"] = [
            abs(mean((u, v)) - F(r["ref_c"]))
            for u, v, r in zip(guesses["GR06"], guesses["GR07"], held, strict=True)
        ]
        oracle = [
            min(a, b) for a, b in zip(errors["GR06"], errors["GR07"], strict=True)
        ]
        scores = {}
        for name, e in errors.items():
            loo = [mean(e[:i] + e[i + 1 :]) for i in range(len(e))]
            scores[name] = dict(
                mae_c=rounded(mean(e)),
                maximum_c=rounded(max(e)),
                mean_minus_channel_oracle_c=rounded(mean(e) - mean(oracle)),
                omit_one_mae_range_c=[rounded(min(loo)), rounded(max(loo))],
            )
        out["models"][tag] = dict(
            loo_mae_c={k: rounded(v) for k, v in cv.items()},
            choice=choice,
            scores=scores,
            oracle_mae_c=rounded(mean(oracle)),
            held=[
                dict(
                    set_c=int(F(r["set_c"])),
                    reference_c=float(r["ref_c"]),
                    GR06_c=rounded(guesses["GR06"][i]),
                    GR07_c=rounded(guesses["GR07"][i]),
                    choice_excess_c=rounded(errors[choice][i] - oracle[i]),
                )
                for i, r in enumerate(held)
            ],
        )
    return out


def raw_files(folder):
    data = {}
    for name, digest in RAW.items():
        if folder is not None:
            blob = (folder / name).read_bytes()
        else:
            path = f"repos/{ORIGIN}/contents/report/data/ro_20261029/{name}?ref={REV}"
            blob = subprocess.check_output(
                ["gh", "api", path, "-H", "Accept: application/vnd.github.raw+json"],
                timeout=90,
            )
        require(sha256(blob).hexdigest() == digest, "unverified external file " + name)
        data[name] = blob.decode()
    return data


def extract(data):
    """Return numerical pad counts only, retaining both-off and disabled checks."""
    lines = data["run1.uart.log"].splitlines()
    begin = lines.index("RO test")
    end = lines.index("RO test done", begin)
    log = lines[begin + 1 : end]
    modes = {"Both off": "off", "RO101 on": "101", "RO13 on": "13", "Both on": "both"}
    mode = None
    counts = []
    pending = {}
    for line in log:
        if not line.strip():
            continue
        group = re.fullmatch(r"(.+) \(gate (\d+) cycles at (\d+) Hz\):", line.strip())
        if group:
            require(
                not pending and group[2] == group[3] == "50000000", "unknown timebase"
            )
            mode = modes[group[1]]
            continue
        r = re.fullmatch(
            r"RO(101|13): (\d+) edges, pad (\d+) Hz, ring (\d+) Hz", line.strip()
        )
        require(r is not None and mode and r[1] not in pending, "ambiguous readback")
        require(r[2] == r[3] and int(r[4]) == 32 * int(r[3]), "arithmetic mismatch")
        pending[r[1]] = int(r[2])
        if len(pending) == 2:
            counts.append({"mode": mode, "pad_counts_1s": pending})
            pending = {}
    require(
        not pending
        and [q["mode"] for q in counts] == ["off", "101", "13"] + ["both"] * 5,
        "missing block",
    )

    def records(file):
        return list(csv.DictReader(io.StringIO(data[file])))

    def nominal(r):
        return (
            r["corner"] == "mos_tt" and float(r["vdd"]) == 1.2 and int(r["temp"]) == 27
        )

    targets = {}
    for ring in ("13", "101"):
        (pre,) = [
            r
            for r in records("sim.csv")
            if nominal(r)
            and r["n"] == ring
            and r["group"] == "corner"
            and r["pad"] == "1"
            and float(r["cext"]) == 0
            and r["div"] == "0"
        ]
        (post,) = [
            r
            for r in records("pex_summary.csv")
            if nominal(r)
            and r["cell"] == "top_" + ring
            and r["start"] == "footer"
            and r["pex"] == "1"
        ]
        targets[ring] = dict(
            schematic_hz=float(pre["f_pad"]), extracted_hz=float(post["f_out"])
        )
    return dict(
        domain="external_asicone_pad_counts",
        revision=REV,
        sha256=RAW,
        capture=counts,
        simulation=targets,
        boot_failure_after_test="BOOT FAILED" in lines[end + 1 :],
    )


def oscillator(data):
    require(
        data["domain"] == "external_asicone_pad_counts"
        and data["sha256"] == RAW
        and data["revision"] == REV,
        "wrong dataset",
    )
    calls = data["capture"]
    require(
        [r["mode"] for r in calls] == ["off", "101", "13"] + ["both"] * 5,
        "incomplete timing groups",
    )
    results = {}
    for ring in ("13", "101"):
        expected = data["simulation"][ring]
        active = {"alone": [], "both": []}
        for row in calls:
            count = row["pad_counts_1s"][ring]
            require(type(count) is int and count >= 0, "invalid count")
            if row["mode"] in (ring, "both"):
                active["both" if row["mode"] == "both" else "alone"].append(count)
            else:
                require(count == 0, "disabled control active")
        scores = {}
        for mode, items in active.items():
            pos = [v for v in items if v > 0]
            stats = dict(
                gates=len(items),
                silent=len(items) - len(pos),
                median_hz=median(pos) if pos else None,
            )
            if pos:
                stats["observed_over_predicted_pad_rate"] = {
                    k: rounded(median(pos) / v) for k, v in expected.items()
                }
            scores[mode] = stats
        a, b = (scores[k]["median_hz"] for k in ("alone", "both"))
        results[ring] = {
            "readbacks": scores,
            "joint_rate_change_fraction": rounded(b / a - 1) if a and b else None,
        }
    return dict(
        pad_only=True,
        boot_failure_after_test=data["boot_failure_after_test"],
        oscillators=results,
    )


def as_text(v):
    return json.dumps(v, sort_keys=True, indent=2, allow_nan=False) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    g = ap.add_mutually_exclusive_group()
    g.add_argument(
        "--verify-source",
        action="store_true",
        help="read only three pinned public files with gh",
    )
    g.add_argument(
        "--source", type=Path, help="check three previously downloaded files"
    )
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    path = HERE / "pad-counts.json"
    if args.verify_source or args.source:
        raw = extract(raw_files(args.source))
        if args.write:
            path.write_text(as_text(raw))
        elif as_text(raw) != path.read_text():
            raise ValueError("external pad extraction differs")
    source = path.read_bytes()
    result = dict(
        evidence="external_published_measurements",
        silicon_verdict_device=False,
        eligible_for_project_learning=False,
        pad_input_sha256=sha256(source).hexdigest(),
        protocol_sha256=sha256((HERE / "protocol.md").read_bytes()).hexdigest(),
        temperature=temperature(),
        asicone=oscillator(json.loads(source)),
    )
    if args.write:
        OUTPUT.write_text(as_text(result))
    elif as_text(result) != OUTPUT.read_text():
        raise ValueError("external reanalysis differs")
    for name, r in result["temperature"]["models"].items():
        print(name, r["choice"], r["scores"][r["choice"]])
    print(result["asicone"])


if __name__ == "__main__":
    main()
