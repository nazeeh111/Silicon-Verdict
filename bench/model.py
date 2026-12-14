"""Hardware-independent plan, evidence and DUT contracts. Times are picoseconds."""

import hashlib
import json
import math
import re
from datetime import datetime, timezone

LANES = tuple(range(2, 14))
BROADCAST = -1
POWER = ("active", "quiet")
TOP = "tt_um_silicon_verdict"

# These three boundaries cross the static control limit at all three corners.
# Retain the veto through acquisition, independent replay and model fitting.
# See characterization/results/routed.json for the exact 20 ns shuttle build.
CONTROL_SCREEN = {
    "2420f5979e00ac5a9b0017930103a6115a1c62b1ce7df2fee0bcdacdedb97b31":
        frozenset((10, 11, 13))
}


def screened_lanes(frozen):
    flags = frozen.get("controls", {})
    require(type(flags) is dict and set(flags) <= set(map(str, LANES)),
            "unknown control screen")
    require(all(type(v) is list and v and all(type(x) is str and x for x in v)
                for v in flags.values()), "malformed control reasons")
    return CONTROL_SCREEN.get(frozen.get("gds_sha256"), frozenset()) | frozenset(map(int, flags))


def require(ok, message):
    if not ok:
        raise ValueError(message)


def dumps(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def loads(text):
    def unique(pairs):
        obj = dict(pairs)
        require(len(pairs) == len(obj), "duplicate JSON key")
        return obj

    result = json.loads(text, object_pairs_hook=unique)
    dumps(result)  # reject nonfinite numbers, including exponent overflow
    return result


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sha(path):
    with path.open("rb") as stream:
        h = hashlib.sha256()
        for block in iter(lambda: stream.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def names(obj, fields):
    require(type(obj) is dict and set(obj) == set(fields.split()),
            "expected exactly these fields: " + fields)


def number(x):
    return type(x) in (float, int) and math.isfinite(x)


def positive(x):
    return number(x) and x > 0


def byte_array(x, size):
    return (type(x) is list and len(x) == size and
            all(type(v) is int and 0 <= v <= 255 for v in x))


def label(value):
    # IDs are also used in spreadsheets. Keep them short and formula-safe.
    return type(value) is str and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,95}", value)


def check_plan(p):
    names(p, "schema condition_id voltage_mv temperature_c tolerance_mv tolerance_c "
             "vectors sweep_ps guard_ps repeats seed energy_lanes")
    require(p["schema"] == "sv-plan-v1" and label(p["condition_id"]), "plan identity")
    require(positive(p["voltage_mv"]) and number(p["temperature_c"]) and
            positive(p["tolerance_mv"]) and positive(p["tolerance_c"]), "environment")
    require(type(p["repeats"]) is int and 1 <= p["repeats"] <= 100000 and
            type(p["seed"]) is int and 0 <= p["seed"] < 2**64, "repeats or seed")
    vectors = p["vectors"]
    require(type(vectors) is list and 0 < len(vectors) <= 65536 and
            all(byte_array(v, 4) and v[:2] != v[2:] for v in vectors) and
            len({tuple(v) for v in vectors}) == len(vectors), "unique transition vectors")
    for lane in (0, 1, 2, 8):
        require(any(expected(a, b, 0)[lane] != expected(c, d, 0)[lane]
                    for a, b, c, d in vectors), "no transition on lane " + str(lane))
    levels = p["sweep_ps"]
    require(type(levels) is list and len(levels) >= 2 and all(
        type(v) is int and v > 0 for v in levels + [p["guard_ps"]]) and
        levels == sorted(set(levels)) and p["guard_ps"] > max(levels), "period grid")
    energy = p["energy_lanes"]
    require(type(energy) is list and all(type(n) is int and n in LANES for n in energy)
            and len(energy) == len(set(energy)), "energy lanes")
    require(len(vectors) * p["repeats"] * (len(levels) + 2 * len(energy)) <= 2_000_000,
            "excessive trial count")


def check_prediction(frozen, evidence):
    physical = evidence == "asic_silicon"
    require(physical or evidence == "fixture", "unknown evidence tier")
    screened_lanes(frozen)
    require(frozen["schema"] == ("sv-physical-v1" if physical else "sv-fixture-v1")
            and frozen["evidence"] == ("asic_prediction" if physical else "fixture"),
            "incompatible prediction evidence")
    require(label(frozen["run_id"]) and re.fullmatch("[0-9a-f]{64}", frozen["gds_sha256"]),
            "prediction identity")
    keys = set(map(str, LANES))
    require(set(frozen["lanes"]) == set(frozen["periods_ps"]) == keys and
            all(positive(v) for v in frozen["periods_ps"].values()) and
            all(type(v) is str and v.strip() for v in frozen["lanes"].values()),
            "need all twelve predictions")


def utc(text):
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def check_setup(s, p, frozen, plan_sha, prediction_sha):
    names(s, "schema evidence lab_id device_id lot_id carrier_id sdk_id run_id prediction_sha256 "
             "plan_sha256 gds_sha256 firmware_sha256 bridge_sha256 procedure_sha256 calibration")
    require(s["schema"] == "sv-setup-v1", "setup schema")
    for name, value in s.items():
        if name.endswith("_id"):
            require(label(value), "invalid " + name)
        if name.endswith("_sha256"):
            require(re.fullmatch("[0-9a-f]{64}", value), "invalid hash " + name)
    check_prediction(frozen, s["evidence"])
    if "procedure_sha256" in frozen:
        require(s["procedure_sha256"] == frozen["procedure_sha256"], "procedure differs from forecast")
    if "plans" in frozen:
        require(type(frozen["plans"]) is list and plan_sha in frozen["plans"],
                "plan is outside the frozen campaign")
    require(s["plan_sha256"] == plan_sha and s["prediction_sha256"] == prediction_sha and
            s["gds_sha256"] == frozen["gds_sha256"] and s["run_id"] == frozen["run_id"],
            "plan, GDS, run or prediction mismatch")
    c = s["calibration"]
    names(c, "id valid_from valid_until min_period_ps min_high_ps min_low_ps low_max_mv "
             "high_min_mv threshold_mv u_clock_mv min_clock_mv max_clock_mv max_sample_ps "
             "u_ps u_mv u_c tolerance_ps "
             "reference_ps reference_u_ps energy")
    require(label(c["id"]) and utc(c["valid_from"]) < utc(c["valid_until"]), "calibration")
    require(all(positive(value) for key, value in c.items() if key.endswith(("_ps", "_mv", "_c"))
                and key != "min_clock_mv") and number(c["min_clock_mv"]) and
            c["min_clock_mv"] < c["low_max_mv"] < c["threshold_mv"] <
            c["high_min_mv"] < c["max_clock_mv"], "calibration limits")
    require(c["max_sample_ps"] * 2 < min(c["min_high_ps"], c["min_low_ps"])
            and c["min_period_ps"] >= c["min_high_ps"] + c["min_low_ps"]
            and min(p["sweep_ps"]) - c["tolerance_ps"] >= c["min_period_ps"]
            and p["guard_ps"] - c["tolerance_ps"] > max(p["sweep_ps"]) + c["tolerance_ps"]
            and c["max_sample_ps"] + c["u_ps"] <= c["tolerance_ps"],
            "insufficient sampling or timing headroom")
    require(c["u_mv"] <= p["tolerance_mv"] and c["u_c"] <= p["tolerance_c"],
            "insufficient environmental resolution")
    require(bool(p["energy_lanes"]) == (c["energy"] is not None), "energy setup mismatch")
    if c["energy"] is not None:
        e = c["energy"]
        names(e, "rail start_ps stop_ps u_pj")
        require(label(e["rail"]) and number(e["start_ps"]) and e["start_ps"] < 0
                and positive(e["stop_ps"]) and e["stop_ps"] > p["guard_ps"]
                and positive(e["u_pj"]), "energy window or uncertainty")


def schedule(plan):
    """Block by repeat, randomize deterministically by hash, pair each idle with one active."""
    guard = plan["guard_ps"]
    vecs = list(range(len(plan["vectors"])))

    def order(items, group):
        return sorted(items, key=lambda item: digest(dumps(
            [plan["seed"], group, item]).encode()))

    for v in vecs:
        yield ["pre", 0, v, guard, BROADCAST]
    for r in range(plan["repeats"]):
        grid = [(v, period) for v in vecs for period in plan["sweep_ps"]]
        for v, period in order(grid, ["timing", r]):
            yield ["timing", r, v, period, BROADCAST]
        for v, lane in order([(v, n) for v in vecs for n in plan["energy_lanes"]], ["energy", r]):
            for kind in order(POWER, [v, lane, r]):
                yield [kind, r, v, guard, lane]
    for v in reversed(vecs):
        yield ["post", 0, v, guard, BROADCAST]


def stimulus(plan, event):
    vector = plan["vectors"][event[2]]
    return vector[:2] * 2 if event[0] == "quiet" else vector


def expected(a, b, count, lane=BROADCAST):
    y = [a, a ^ b] + [(a + b) % 256] * 6 + [(3 * a + 5 * b) % 256] * 6 + [a ^ b]
    return [value if lane in (BROADCAST, n) else 0 for n, value in enumerate(y)] + [count]


def check_bytes(data, vector, lane):
    names(data, "vector lane before after again diag")
    require(byte_array(data["vector"], 4) and data["vector"] == vector and
            type(data["lane"]) is int and data["lane"] == lane, "stimulus mismatch")
    require(all(byte_array(data[k], 16) for k in ("before", "after", "again"))
            and byte_array(data["diag"], 6), "malformed chip readback")
    require(-1 <= lane <= 15, "invalid lane")
    a0, b0, a1, b1 = vector
    after = expected(a1, b1, 8, lane)
    errors = {i for i, (got, want) in enumerate(zip(data["after"], after)) if got != want}
    flags = []
    if data["before"] != expected(a0, b0, 6, lane):
        flags.append("prime")
    if data["diag"] != vector + [0x53, 0x56]:
        flags.append("diagnostics")
    if data["after"] != data["again"]:
        flags.append("unstable")
    if errors - set(LANES):
        flags.append("control")
    return errors, flags
