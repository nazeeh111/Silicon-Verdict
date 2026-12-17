"""Recount the clock study from printed voltage triples using only the standard library."""

import argparse
import csv
import hashlib
import json
from fractions import Fraction
from io import StringIO
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE / "records"
PIN = "360f0286305f6e9a5f8f2807831c300ac068b304605f08dd63fd0a5f175b8c04"
FORECAST = "0c794d68876c3ee803c6a188528ebd365522b38e047b8336ef61f8aef9e5eb6a"
SCORE = "f59a03a8f92e85f4f001e0c406bf6ddff9b53d2fcac2e7491041df657cb1f519"
OUTPUT = ROOT / "voltages.csv"
ROLES = {
    "four": (
        "Direct",
        "Signed",
        "Signed",
        "Direct",
        "Binary",
        "Skew",
        "Skew",
        "Binary",
    ),
    "exchange4": (
        "Signed",
        "Direct",
        "Direct",
        "Signed",
        "Skew",
        "Binary",
        "Binary",
        "Skew",
    ),
}
SETTINGS = ("base", "fine")
WORDS = {"original": (205, 2), "draw0": (88, 131)}


def check(test, label):
    if not test:
        raise ValueError(label)


def locked(path, h):
    b = path.read_bytes()
    check(hashlib.sha256(b).hexdigest() == h, "source mismatch " + path.name)
    return json.loads(b)


def decode(triples):
    """Decode 15 complete bytes and four status bits. Refuse rounding ties."""
    check(len(triples) == 124, "state length")
    bank = 0
    for i, group in enumerate(triples):
        check(len(group) == 3 and all(type(v) is int for v in group), "voltage format")
        if min(group) > 800000 and max(group) < 1100000:
            bank |= 1 << i
        else:
            check(-100000 < min(group) <= max(group) < 200000, "ambiguous bit")
    return list(bank.to_bytes(16, "little"))


def oracle(a, b, t):
    # Closed forms for exactly zero, one or two changes. Only the low nibble
    # of the last index corresponds to physical flops in this record.
    check(t in (0, 1, 2), "edge count")
    if t == 0:
        return [b] * 15 + [0]
    arithmetic = (21 * a + 25 * b if t == 1 else 546 * a + 625 * b) % 256
    left = (b << t) | ((~(b >> (8 - t))) & ((1 << t) - 1))
    right = (b >> t) | ((~b & ((1 << t) - 1)) << (8 - t))
    return [
        a,
        b ^ a if t == 1 else b,
        left % 256,
        right,
        b ^ 255 if t == 1 else b,
        255 - a,
        *([arithmetic] * 8),
        b ^ a if t == 1 else b,
        (1 << t) - 1,
    ]


def read(row, a, b, guard):
    check(len(row["samples"]) == 5 and row["valid"] is True, "validity")
    clk = row["nets"]["clk"]
    x, y = clk["rises_fs"][-2:]
    dwell = [x - 500000, y - 100000, y + 2500000, y + 2750000, y + 3000000]
    words = []
    for i, (point, target) in enumerate(zip(row["samples"], dwell, strict=True)):
        lo, hi = point["neighbors_fs"]
        check(
            lo <= target <= hi
            and hi - lo <= 7000
            and abs(point["t_ps"] * 1000 - target) < 0.01,
            "sample misalignment",
        )
        bank = decode(point["samples_ppm"])
        expected = oracle(a, b, min(i, 2))
        for j in range(16):
            if i < 2 or guard or not 6 <= j <= 13:
                check(bank[j] == expected[j], f"state mismatch at {i}/{j}")
        words.append(bank)
    check(words[2] == words[3] == words[4], "unsettled final word")
    delta = y - x
    period = row["terminal"]["period_fs"]
    check(abs(delta - period) <= 1, "period disagrees with edge times")
    return words[-1][6:14], period


def claims():
    book = locked(HERE / "schedule.json", FORECAST)["forecast"]
    index = locked(ROOT / "index.json", PIN)
    scores = locked(ROOT / "summary.json", SCORE)
    check(
        scores["inventory"] == PIN and scores["schedule"] == FORECAST,
        "experiment identity",
    )
    # Infer the three external requests afresh from the registered observations.
    first, second, anchor = book["delivered_fs"]
    p, q, last = book["external_fs"]
    aim = book["ideal_fs"]
    inverse = p + Fraction((q - p) * (aim - first), second - first)
    commands = {
        "a": aim // 1000,
        "b": round(Fraction(last + aim - anchor, 1000)),
        "c": (inverse + 500) // 1000,
        "d": 5000,
    }
    check(commands == book["commands_ps"], "policy reconstruction")
    lines = []
    for mode, roles in ROLES.items():
        for trial, (a, b) in WORDS.items():
            expected = oracle(a, b, 2)[6]
            ranges = {}
            for level, period in commands.items():
                meta = index[mode][trial][level]
                folder = ROOT / mode / trial / level
                rec = locked(folder / "transient-transport.json", meta["receipt"])
                key = "audit/transient/reports/transport-summary.json"
                collected = locked(
                    folder / "transport-summary.json", rec["manifest"]["files"][key]
                )
                check(
                    (collected["mode"], collected["trial"], collected["level"])
                    == (mode, trial, level),
                    "incorrect assignment",
                )
                observations = []
                for setting in SETTINGS:
                    data = collected["results"][setting]
                    measured, pin = read(data, a, b, level == "d")
                    check(
                        data["source"]["period_ps"] == period
                        and not meta["attribution"][setting]["errors"],
                        "command or pulse attribution",
                    )
                    observations.append((measured, pin))
                    for j, (role, value) in enumerate(
                        zip(roles, measured, strict=True)
                    ):
                        match = ((value ^ expected) & 8) == 0
                        prediction = (
                            role in ("Signed", "Binary")
                            if trial == "original" and level != "d"
                            else None
                        )
                        lines.append(
                            [
                                mode,
                                trial,
                                level,
                                setting,
                                period,
                                pin,
                                abs(pin - (aim if level != "d" else 5000000)),
                                j + 6,
                                role,
                                value,
                                expected,
                                int(match),
                                int(value == expected),
                                "" if prediction is None else int(prediction == match),
                                meta["run"],
                            ]
                        )
                check(
                    observations[0][0]
                    == observations[1][0]
                    == meta["readback"]["bytes"],
                    "byte consensus",
                )
                times = [n for _, n in observations]
                check(times == meta["periods_fs"], "period consensus")
                if level != "d":
                    case = scores["trials"][trial]["layouts"][mode]["cases"][level]
                    byte = observations[0][0]
                    check(
                        [v == expected for v in byte] == case["byte"]
                        and [not ((v ^ expected) & 8) for v in byte] == case["bit"],
                        "word verdict",
                    )
                    ranges[level] = sorted(abs(n - aim) for n in times)
            for competitor in "ab":
                margin = ranges[competitor][0] - ranges["c"][1]
                record = scores["trials"][trial]["layouts"][mode]["comparisons"][
                    competitor
                ]
                check(
                    margin > 0
                    and margin == record["signed_gap_fs"]
                    and 2 * record["opposing_radius_fs"] == margin,
                    "clock decision",
                )
    check(len(lines) == 256, "response count")
    return lines


def run(record=False):
    rows = claims()
    data = StringIO()
    writer = csv.writer(data, lineterminator="\n")
    writer.writerow(
        [
            "layout",
            "trial",
            "level",
            "setting",
            "command_ps",
            "delivered_fs",
            "abs_error_fs",
            "address",
            "method",
            "observed",
            "expected",
            "bit3_correct",
            "byte_correct",
            "bit_forecast_matched",
            "run",
        ]
    )
    writer.writerows(rows)
    body = data.getvalue().encode()
    if record:
        with OUTPUT.open("xb") as f:
            f.write(body)
    check(body == OUTPUT.read_bytes(), "different export")
    main = [r for r in rows if r[1:4] == ["original", "c", "fine"]]
    totals = [sum(x[j] for x in main) for j in (11, 12, 13)]
    check(len(main) == 16 and totals == [8, 5, 16], "incorrect primary result")
    print(
        "Reconstructed",
        len(rows),
        "addresses from",
        32 * 5 * 124 * 3,
        "retained voltage values",
        "primary bit passes, byte passes and forecast matches",
        totals,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", action="store_true")
    run(p.parse_args().record)
