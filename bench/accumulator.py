"""Offline signed-lead protocol for the one-tile accumulator only."""

import argparse
from collections import defaultdict
from pathlib import Path
import re

from firmware.accumulator import run
from . import phase
from .model import (
    require,
    names,
    sha,
    digest,
    dumps,
    loads,
    expected,
    label,
    number,
    byte_array,
    utc,
)
from .toggle import LANES, CONTROL, contrast, SETTINGS

BASE = Path(__file__).resolve().parents[1] / "asic/accumulator"
ENDPOINT = "direct_ui0_accumulator_lead"
TIERS = {
    "accumulator_fixture": "accumulator_fixture",
    "accumulator_lab_plan": "declared_device_capture",
}


def specification():
    # No substitution of the older chip, its stimulus or result words.
    path = BASE / "lock.json"
    book = loads(path.read_bytes())
    require(
        book["schema"] == "sv-accumulator-forecast-v1"
        and book["tiles"] == "1x1"
        and book["physical"] is book["approval"] is False
        and set(book["trials"]) == set(LANES),
        "missing published one-tile forecast",
    )
    design = loads((BASE / "area/design.json").read_bytes())
    require(
        all(
            sha(BASE / "area" / (key + ".json")) == value
            for key, value in book["files"].items()
        )
        and design["gds_sha256"] == book["gds_sha256"]
        and design["electrically_eligible"] is True,
        "different design identity or electrical veto",
    )
    arms = {}
    vectors = []
    for name, banks in LANES.items():
        row = book["trials"][name]
        if not row:
            continue
        target = row["target"]
        a, b, c, d = row["stimulus"]
        require(
            byte_array([a, b, c, d], 4)
            and a ^ c == 1
            and b == d
            and type(target) is int
            and 0 <= target < 8
            and row["direction"] in ("direct", "challenger")
            and all(
                (expected(a, b, 161)[i] ^ expected(c, d, 161)[i]) & (1 << target)
                for i in banks
            ),
            "bad stimulus",
        )
        if row["stimulus"] not in vectors:
            vectors.append(row["stimulus"])
        arms[name] = dict(
            vector=vectors.index(row["stimulus"]),
            lanes=banks,
            bit=target,
            shorter=row["direction"],
            screen_pass=row["clears_25ps"],
        )
    require(arms, "empty decision panel")
    return dict(
        arms=arms,
        vectors=vectors,
        gds_sha256=book["gds_sha256"],
        commitment_sha256=sha(path),
    )


def bind(settings, procedure, fixture=False):
    names(settings, SETTINGS)
    require(procedure and procedure.strip(), "empty procedure")
    f = dict(
        **settings,
        **specification(),
        procedure_sha256=digest(procedure),
        schema="sv-feedback-plan-v1",
        evidence="accumulator_fixture" if fixture else "accumulator_lab_plan",
        endpoint=ENDPOINT,
    )
    check(f)
    return f


def edge(a):
    return "fall" if a & 1 else "rise"


def polarities(f):
    return sorted(set(edge(v[0]) for v in f["vectors"]))


def check(f):
    names(
        f,
        SETTINGS
        + " arms vectors gds_sha256 commitment_sha256 procedure_sha256 schema evidence endpoint",
    )
    require(
        f["schema"] == "sv-feedback-plan-v1"
        and f["evidence"] in TIERS
        and f["endpoint"] == ENDPOINT
        and re.fullmatch(r"[a-f0-9]{64}", f["procedure_sha256"]),
        "unrecognized protocol",
    )
    require(
        all(
            label(f[k])
            for k in ("run_id", "condition_id", "lab_id", "lot_id", "device_id")
        ),
        "bad identifier",
    )
    require(
        all(dumps(f[k]) == dumps(v) for k, v in specification().items()),
        "forecast substitution",
    )
    require(
        type(f["scope"]) is dict and sorted(f["scope"]) == polarities(f),
        "calibration directions",
    )
    for direction, scope in f["scope"].items():
        require(
            direction in ("rise", "fall") and type(scope.get("reference_ps")) is int,
            "reference",
        )
        phase.check_grid(dict(f, scope=scope))


def schedule(f):
    # Calibrate each required input polarity independently on both sides.
    indices = range(len(f["vectors"]))
    for sign in polarities(f):
        yield ["cal_pre", -1, 0, f["scope"][sign]["reference_ps"], sign]

    def event(kind, i, rep, d):
        return [kind, i, rep, d, edge(f["vectors"][i][0])]

    for i in indices:
        for kind in ("early", "late"):
            yield event(kind, i, 0, f[kind + "_ps"])
    for rep in range(f["repeats"]):
        panel = [event("sample", i, rep, d) for i in indices for d in f["grid_ps"]]
        yield from sorted(panel, key=lambda e: digest(dumps([f["seed"], e]).encode()))
    for i in reversed(indices):
        for kind in ("late", "early"):
            yield event(kind, i, 1, f[kind + "_ps"])
    for sign in reversed(polarities(f)):
        yield ["cal_post", -1, 0, f["scope"][sign]["reference_ps"], sign]


class Recorder:
    """Exercise the firmware on a trace recorder without access to hardware."""

    def __init__(self, b):
        self.b = b
        self.actions = []
        self.fired = False

    def begin(self):
        self.actions.append(["begin"])
        return "ready_low"

    def slow(self, release, command, operand):
        self.actions.append(["slow", release, command, operand])

    def read(self, k):
        self.actions.append(["read", k])
        if self.fired:
            return None
        return self.b if k != 15 else 160

    def capture(self, *args):
        self.fired = True
        self.actions.append(["capture", *args])

    def isolate(self):
        self.actions.append(["isolate"])
        return "isolated"


def compile_plan(path):
    raw = path.read_bytes()
    f = loads(raw)
    check(f)
    frozen = digest(raw)
    for i, event in enumerate(schedule(f)):
        _, n, _, d, sign = event
        if n == -1:
            operations = [["calibrate", sign, d]]
        else:
            v = f["vectors"][n]
            adapter = Recorder(v[1])
            run(adapter, v, d)
            operations = adapter.actions
        yield dict(
            schema="sv-feedback-command-v1",
            index=i,
            evidence=f["evidence"],
            endpoint=ENDPOINT,
            event=event,
            operations=operations,
            freeze_sha256=frozen,
        )


def crossing(samples, scope, sign):
    if sign == "rise":
        return phase.phase(samples, scope)
    require(
        sign == "fall"
        and type(samples) is list
        and len(samples) >= 6
        and all(
            type(x) is list and len(x) == 3 and all(number(y) for y in x)
            for x in samples
        )
        and all(
            0 < b[0] - a[0] <= scope["max_sample_ps"]
            for a, b in zip(samples, samples[1:])
        ),
        "invalid simultaneous waveform",
    )
    # Reflect only the UI voltage channel. The low and high cutoffs exchange
    # exactly. Also reflect the actual threshold and the allowed swing limits.
    k = scope["low_max_mv"] + scope["high_min_mv"]
    data = dict(
        scope,
        select=dict(scope["select"], threshold_mv=k - scope["select"]["threshold_mv"]),
        min_mv=k - scope["max_mv"],
        max_mv=k - scope["min_mv"],
    )
    mirror = [[t, k - y, z] for t, y, z in samples]
    a, b = phase._rise(mirror, data, "select", 1)
    c, d = phase._rise(samples, scope, "clock", 2)
    error = scope["deskew_u_ps"] + scope["jitter_ps"]
    return c - b - error, d - a + error


def readback(data, v, kind):
    names(data, "vector before after again")
    require(
        byte_array(data["vector"], 4)
        and data["vector"] == v
        and all(byte_array(data[key], 16) for key in ("before", "after", "again")),
        "bad readback",
    )
    a, b, c, d = v
    require(
        data["before"] == [b] * 15 + [160]
        and data["again"] == data["after"]
        and data["after"][15] == 161,
        "preload, count or duplicate read",
    )
    target = expected(a, b, 161) if kind == "early" else expected(c, d, 161)
    wrong = {i for i, value in enumerate(target) if value != data["after"][i]}
    require(
        not wrong or (kind == "sample" and not any(k in wrong for k in CONTROL)),
        "invalid guard or reference",
    )
    return wrong


def header(f, published):
    return dict(
        schema="sv-feedback-capture-v1",
        evidence=TIERS[f["evidence"]],
        endpoint=ENDPOINT,
        freeze_sha256=published,
        gds_sha256=f["gds_sha256"],
        **{
            key: f[key]
            for key in ("run_id", "condition_id", "device_id", "lab_id", "lot_id")
        },
    )


def replay(plan, raw, published, procedure):
    require(
        plan.is_file()
        and not plan.is_symlink()
        and raw.is_file()
        and not raw.is_symlink(),
        "input files",
    )
    buf = plan.read_bytes()
    require(digest(buf) == published, "changed plan")
    f = loads(buf)
    check(f)
    require(sha(procedure) == f["procedure_sha256"], "different procedure")
    checksum = sha(raw)
    descriptor = header(f, published)
    buckets = defaultdict(list)
    references = defaultdict(list)
    centers = defaultdict(list)
    previous = None
    with raw.open("rb") as stream:

        def read():
            line = stream.readline()
            require(line.endswith(b"\n"), "missing or truncated row")
            return loads(line)

        require(dumps(read()) == dumps(descriptor), "run identity")
        for count, event in enumerate(schedule(f), 1):
            kind, i, rep, d, sign = event
            s = f["scope"][sign]
            row = read()
            names(
                row,
                "utc event samples"
                + ("" if i == -1 else " dut voltage_mv temperature_c"),
            )
            require(dumps(row["event"]) == dumps(event), "event order or polarity")
            now = utc(row["utc"])
            require(
                (previous is None or previous <= now)
                and utc(s["valid_from"]) <= now < utc(s["valid_until"]),
                "time or calibration",
            )
            previous = now
            lo, hi = crossing(row["samples"], s, sign)
            require(
                d - s["max_error_ps"] <= lo <= hi <= d + s["max_error_ps"],
                "delivery uncertainty",
            )
            if i == -1:
                require(
                    lo <= d + s["reference_u_ps"] and hi >= d - s["reference_u_ps"],
                    "reference crossing",
                )
                references[sign].append((lo + hi) / 2)
                continue
            centers[sign, d].append((lo + hi) / 2)
            for field, u in (("voltage_mv", "mv"), ("temperature_c", "c")):
                require(
                    number(row[field])
                    and abs(row[field] - f[field]) + f["u_" + u] <= f["tolerance_" + u],
                    "environment",
                )
            wrong = readback(row["dut"], f["vectors"][i], kind)
            if kind == "sample":
                buckets[i, d].append((lo, hi, wrong, row["dut"]["after"]))
        require(not stream.read(1), "trailing bytes")
    for sign in polarities(f):
        cal = references[sign]
        require(
            len(cal) == 2 and abs(cal[0] - cal[1]) <= f["scope"][sign]["drift_ps"],
            "reference drift",
        )
    require(
        all(
            max(c) - min(c) <= f["scope"][sign]["spread_ps"]
            for (sign, _), c in centers.items()
        ),
        "spread",
    )
    require(
        sha(raw) == checksum
        and sha(plan) == published
        and sha(procedure) == f["procedure_sha256"],
        "inputs changed",
    )
    outcomes = {}
    for key, spec in f["arms"].items():
        i = spec["vector"]
        target = expected(*f["vectors"][i][2:], 161)
        grid = [buckets[i, d] for d in f["grid_ps"]]
        failures = [
            [
                (
                    lo,
                    hi,
                    {k for k in wrong if (sample[k] ^ target[k]) & (1 << spec["bit"])},
                )
                for lo, hi, wrong, sample in group
            ]
            for group in grid
        ]
        word = [[(lo, hi, wrong) for lo, hi, wrong, _ in group] for group in grid]
        lanes = {
            k: dict(
                target=phase._bracket(failures, k),
                word=phase._bracket(word, k),
                target_errors=[sum(k in t[2] for t in group) for group in failures],
                word_errors=[sum(k in t[2] for t in group) for group in word],
            )
            for k in spec["lanes"]
        }
        outcomes[key] = dict(
            contrast(spec, lanes), forecast_cleared_screen=spec["screen_pass"]
        )
    return dict(
        descriptor,
        schema="sv-feedback-replay-v1",
        raw_sha256=checksum,
        events=count,
        comparisons=outcomes,
        operator_identity_verified=False,
        grid_ps=f["grid_ps"],
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    b = sub.add_parser("bind")
    b.add_argument("settings", type=Path)
    b.add_argument("procedure", type=Path)
    b.add_argument("output", type=Path)
    b.add_argument("--fixture", action="store_true")
    for name in ("compile", "replay"):
        q = sub.add_parser(name)
        q.add_argument("plan", type=Path)
        if name == "replay":
            q.add_argument("raw", type=Path)
            q.add_argument("procedure", type=Path)
            q.add_argument("--published", required=True)
    a = p.parse_args()
    if a.action == "bind":
        lock = bind(loads(a.settings.read_bytes()), a.procedure.read_bytes(), a.fixture)
        with a.output.open("xb") as stream:
            stream.write((dumps(lock) + "\n").encode())
        print(sha(a.output))
    elif a.action == "compile":
        for command in compile_plan(a.plan):
            print(dumps(command))
    else:
        print(dumps(replay(a.plan, a.raw, a.published, a.procedure)))


if __name__ == "__main__":
    main()
