"""Independently decode the two-tile registers and clock crossings with only Python."""

import argparse
import csv
import hashlib
import io
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
OTHER = BASE.parent / "width"
FILES = {
    BASE
    / "prior.json": "0a4b28e09b92342b6206ee1eabb2411cd0a605b6bfa7106701c832ed88d49345",
    BASE
    / "records/result.json": "c88d15bfc464832277798ce9684e33dde72e776f97b9e4fc90d23e8d5b9383aa",
    OTHER
    / "records/result.json": "2b7755fed95e391fa080771512f4fdc435285cf93565877d9f53e2e06d73e917",
}
LANDING = BASE / "records/registers.csv"
SETTINGS = ("probe", "refined")
TARGET = ("10", "11", "12", "13")
PERIODS = {
    "tt": [1575, 1700, 1825, 1975, 2150, 2400, 2800],
    "ff": [1040, 1120, 1205, 1305, 1420, 1585, 1850],
    "ss": [2505, 2705, 2900, 3140, 3420, 3815, 4450],
    "fixed": [1575, 1640, 1670, 1730, 1760, 1825, 5000],
    "half": [1640, 1670, 1730, 1760],
}


def check(test, why):
    if not test:
        raise ValueError(why)


def read(path):
    b = path.read_bytes()
    if path in FILES:
        check(hashlib.sha256(b).hexdigest() == FILES[path], "pinned file changed")
    j = json.loads(b)
    check(j["physical"] is j["approved"] is False, "wrong evidence")
    return j


def gold():
    """Use lane formulae directly, including two independent XOR monitors."""
    stages = []
    q = [2] * 15 + [0]
    for n in range(3):
        stages.append(sum(v * 256**i for i, v in enumerate(q)))
        q = (
            [205, 205 ^ q[1]]
            + [
                (a * 205 + b * q[k]) % 256
                for k, (a, b) in enumerate(
                    [(3, 27)] * 4 + [(19, 25)] * 4 + [(21, 25)] * 4, 2
                )
            ]
            + [q[14] ^ 205, 2 * q[15] + 1]
        )
    return stages


def unpack(states):
    check(set(states) == {str(i) for i in range(124)}, "registers")
    words = [0] * 4
    for k, values in states.items():
        check(len(values) == 4, "read count")
        for j, b in enumerate(values):
            check(type(b) is int and b in (0, 1), "unknown read")
            words[j] |= b << int(k)
    g = gold()
    check(
        words[:2] == g[:2] and words[2] == words[3], "initialization or read stability"
    )
    wrong = words[2] ^ g[2]
    check(wrong >> 112 == 0 and wrong & 65535 == 0, "control error")
    return words[-1], [i for i in range(124) if wrong >> i & 1]


def clocks(nets, p, fixed):
    check(set(nets) == {"clk", "pad", *map(str, range(124))}, "clock set")
    # Validate the reference before using it to pair internal edges.
    for key in ("pad", "clk", *map(str, range(124))):
        obs = nets[key]
        r, f = obs["rises_fs"], obs["falls_fs"]
        check(len(r) == len(f) == 5, "clock count")
        stamps = [t for z in zip(r, f, strict=True) for t in z]
        check(
            all(type(t) is int and t > 0 for t in stamps)
            and stamps == sorted(set(stamps)),
            "clock order",
        )
        if key == "pad":
            width = 850000 if fixed else min(1000000, p * 500)
            check(
                r == [1500000, 14900000, 28300000, 41700000, 41700000 + p * 1000]
                and f[:3] == [2500000, 15900000, 29300000]
                and all(f[j] - r[j] == width for j in (-2, -1)),
                "source pulse",
            )
        else:
            src = nets["pad"]["rises_fs"]
            check(all(s < arr for s, arr in zip(src, r, strict=True)), "orphan clock")
    r, f = nets["clk"]["rises_fs"], nets["clk"]["falls_fs"]
    return [r[-1] - r[-2], f[-2] - r[-2], f[-1] - r[-1], r[-1] - f[-2]]


def solve(row, obs, setting, arm, p):
    d = obs["checkpoints"]
    check(d["period_ps"] == p and obs["source"]["ps"] == p, "period")
    pin = clocks(d["nets"], p, arm == "fixed")
    word, errors = unpack(d["states"])
    value = [word >> (8 * i) & 255 for i in range(10, 14)]
    declared = row["measurements"][setting]
    check(
        errors == declared["wrong"] and not declared["ambiguous"], "mismatched failures"
    )
    check(
        all(declared["reads"][k] == [v, v] for k, v in zip(TARGET, value, strict=True)),
        "mismatched byte",
    )
    # The original reader rounds a difference, while we subtract rounded
    # crossings. Rounding twice permits at most one femtosecond of difference.
    terminal = declared["pin"]
    for edge in ("rises_fs", "falls_fs"):
        check(d["nets"]["clk"][edge][-2:] == terminal[edge], "terminal edges")
    intervals = [terminal["period_fs"], *terminal["highs_fs"], terminal["low_fs"]]
    check(
        all(abs(a - b) <= 1 for a, b in zip(pin, intervals, strict=True)),
        "mismatched interval",
    )
    return word, errors, value, pin


def point(group, k, p, row, writer):
    extension = group in ("fixed", "half")
    root = OTHER if extension else BASE
    tag = "width" if extension else "word"
    f = root / "records" / group / k / (tag + "-summary.json")
    report = read(f)
    check(
        report["key"] == k and report["corner" if not extension else "policy"] == group,
        "wrong case",
    )
    check(row["ps"] == p and not row["flags"], "failed case")
    check(set(report["outcomes"]) == set(SETTINGS), "resolution set")
    values = []
    for s in SETTINGS:
        w, err, v, pin = solve(row, report["outcomes"][s], s, group, p)
        writer.writerow(
            [
                group,
                k,
                p,
                row["run"],
                s,
                *pin,
                f"{w:031x}",
                *v,
                len(err),
                sum(not 80 <= j < 112 for j in err),
                " ".join(map(str, err)),
            ]
        )
        values.append((w, err, v, pin))
    (w1, err1, v1, edges1), (w2, err2, v2, edges2) = values
    check(v1 == v2, "solver byte disagreement")
    check(
        max(abs(a - b) for a, b in zip(edges1, edges2, strict=True)) <= 10000,
        "waveform disagreement",
    )
    changed = [j for j in range(124) if (w1 ^ w2) >> j & 1]
    check(changed == row["changed_bits"], "solver change set")
    return v1, [edges1[0], edges2[0]], not (err1 or err2)


def bracket(values):
    """Use fail/pass observations only. An untested period is never a pass."""
    pairs = sorted(values.items())
    passed = [p for p, ok in pairs if ok]
    failed = [p for p, ok in pairs if not ok]
    check(
        failed and passed and max(failed) < min(passed), "unbracketed or nonmonotonic"
    )
    return [max(failed), min(passed)]


def endpoint(data, corner, old, result):
    prior = old["comparisons"][corner]
    start = prior["old_short_ps"]
    short = prior["coupled"]
    check(not short["guard"]["errors"], "wide guard")
    for s in SETTINGS:
        check(
            [short[s]["values"][k] for k in TARGET] == [[x, x] for x in (30, 4, 0, 30)],
            "initial probe",
        )
    table = {start: [30, 4, 0, 30], **{p: z[0] for p, z in data.items()}}
    bounds = {}
    for method, pair in (("binary", (0, 3)), ("skew", (1, 2))):
        bounds[method] = bracket(
            {p: all(v[k] == 28 for k in pair) for p, v in table.items()}
        )
    a, b = bounds["binary"], bounds["skew"]
    check(b[1] > a[1] and all(v % 4 == 0 for v in table[a[1]]), "first witness")
    delta = [b[0] - a[1], b[1] - a[0]]
    check(
        not result["missing"]
        and result["decision"] == "binary"
        and result["thresholds_ps"] == bounds
        and result["delta_ps"] == delta
        and result["finite_extra_ps"] == b[1] - a[1]
        and result["residual_ps"] == delta[0] - 50,
        "different decision",
    )
    other = bracket({p: z[2] for p, z in data.items()})
    print(
        corner, "both copies", a, b, "grid cost", b[1] - a[1], "ps, all 124 bits", other
    )
    return other


def widths(groups, answer):
    base = groups["tt"]
    half = {**groups["half"], **{k: base[k] for k in (1575, 1700, 1825)}}
    fixed = {k: v for k, v in groups["fixed"].items() if k != 5000}
    fixed[1700] = base[1700]
    check(
        groups["fixed"][5000][2] and half.keys() == fixed.keys() and len(fixed) == 7,
        "incomplete pairing",
    )
    shifts = []
    for p in sorted(fixed):
        check(fixed[p][0] == half[p][0], "byte width effect")
        if p in (1670, 1700, 1730):
            check(fixed[p][0] == [28, 12, 12, 28], "width witness")
        if p != 1700:
            for j, s in enumerate(SETTINGS):
                shifts.append([p, s, fixed[p][1][j] - half[p][1][j]])
    # Each independently rounded interval can differ by one fs.
    for (p, s, x), (t, k, y) in zip(
        shifts, answer["fixed_minus_half_pin_fs"], strict=True
    ):
        check((p, s) == (t, k) and abs(x - y) <= 2, "width or interval drift")
    bins = {}
    for key, panel in (("fixed", fixed), ("half", half)):
        bins[key] = {
            lane: bracket({p: v[0][i] == 28 for p, v in panel.items()})
            for i, lane in enumerate(TARGET)
        }
    low = max(a[k][1] for a in bins.values() for k in ("10", "13"))
    high = min(a[k][0] for a in bins.values() for k in ("11", "12"))
    check(
        answer["lane_brackets_ps"] == bins
        and answer["word_only_open_ps"] == [low + 25, high - 25]
        and answer["residual_ps"] == high - low - 50
        and answer["primary"] == "supported",
        "width support",
    )
    print("matched widths", low, high, "open after shifts", low + 25, high - 25, "ps")
    return low, high


def collect():
    old, first, second = map(read, FILES)
    writer_buf = io.StringIO()
    writer = csv.writer(writer_buf, lineterminator="\n")
    writer.writerow(
        [
            "group",
            "case",
            "period_ps",
            "run",
            "solver",
            "delivered_fs",
            "high1_fs",
            "high2_fs",
            "low_fs",
            "q123_to_q0_hex",
            *("lane" + l for l in TARGET),
            "wrong",
            "collateral",
            "wrong_positions",
        ]
    )
    got = {}
    runs = set()
    for arm, periods in PERIODS.items():
        main = arm in first["results"]
        points = first["results"][arm]["points"] if main else second["new"][arm]
        got[arm] = {}
        for k, p in zip(sorted(points), periods, strict=True):
            row = points[k]
            runs.add(row["run"])
            got[arm][p] = point(arm, k, p, row, writer)
        if main:
            endpoint(got[arm], arm, old, first["results"][arm]["comparison"])
    check(len(runs) == 32, "wrong inventory")
    widths(got, second["comparison"])
    n = sum(ok for panel in got.values() for _, _, ok in panel.values())
    target = sum(v == [28] * 4 for panel in got.values() for v, _, _ in panel.values())
    print(len(runs), "source cases,", target, "target wins,", n, "whole-bank passes")
    return writer_buf.getvalue().encode()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    data = collect()
    if cli.parse_args().record:
        with LANDING.open("xb") as f:
            f.write(data)
    check(data == LANDING.read_bytes(), "stored-state table drift")
    print(hashlib.sha256(data).hexdigest())
