"""Replay SV Open 01 data with an independently bound per-vehicle arithmetic oracle.

Only this checkout's code runs. Submitted and archived Python, HDL and instrument
scripts are never loaded. Inputs are data and locally computed content digests.
"""

import math
import re
from pathlib import Path

from scripts.designs import TASKS

from .. import archive, model, study
from ..model import (
    LANES,
    byte_array,
    digest,
    dumps,
    label,
    loads,
    names,
    number,
    positive,
    require,
    sha,
    utc,
)
from ..reduce import Level, boundary
from ..trace import pair

CONDITION = (
    "condition_id",
    "voltage_mv",
    "temperature_c",
    "tolerance_mv",
    "tolerance_c",
)
FOLDER = Path(__file__).resolve().parent


def is_digest(value):
    return isinstance(value, str) and re.fullmatch("[a-f0-9]{64}", value)


def read(p):
    require(
        p.is_file() and not p.is_symlink(),
        "missing or linked campaign member " + p.name,
    )
    return loads(p.read_bytes())


def oracle(tasks, a, b, count, lane=-1):
    # The coefficients are from the evaluator, never an expression supplied by an entry.
    outputs = [a, a ^ b]
    for task in tasks:
        x, y = TASKS[task]
        outputs.extend([(x * a + y * b) & 255] * 6)
    outputs.extend([a ^ b, count])
    return [n if lane in (-1, k) or k == 15 else 0 for k, n in enumerate(outputs)]


def identity(vehicle, raw_hash):
    v = vehicle
    require(
        v["schema"] == "sv-vehicle-v1"
        and v["role"] in ("practice", "accepted")
        and v["physical"] is v["approved_for_submission"] is False
        and is_digest(v["roster_sha256"])
        and is_digest(v["checks"]["src/project.v"])
        and is_digest(raw_hash),
        "vehicle identity",
    )
    tasks = tuple(c["task"] for c in v["chosen"])
    require(
        len(tasks) == len(set(tasks)) == 2 and set(tasks) <= set(TASKS), "unknown bank"
    )
    key = v["lanes"]
    require(
        len(key) == 16
        and key[:2] == ["echo", "xor"]
        and key[-2:] == ["xor", "counter"],
        "control layout",
    )
    out = {
        "vehicle_sha256": raw_hash,
        "roster_sha256": v["roster_sha256"],
        "rtl_sha256": v["checks"]["src/project.v"],
        "task": {},
        "lanes": {},
        "design_sha256": {},
    }
    require(len(v["implementations"]) == 6, "implementation count")
    source_tasks = {}
    for pos, bank in enumerate(study.BANKS):
        t = tasks[pos]
        entry = v["chosen"][pos]["entry"]
        require(
            entry["task"] == t and entry["forecast"]["stage"] == "die_pair",
            "forecast stage",
        )
        for j, (a, b) in enumerate(bank):
            k = f"set{pos}_design{j}"
            impl = v["implementations"][k]
            require(
                key[a] == key[b] == k
                and impl["task"] == t
                and impl["coefficients"] == list(TASKS[t])
                and impl["method"]
                in ({"direct"}, {"ripple", "prefix", "select"}, {"graph"})[j]
                and is_digest(impl["source_sha256"]),
                "mapping",
            )
            require(
                source_tasks.setdefault(impl["source_sha256"], t) == t,
                "one source cannot implement two distinct tasks",
            )
            if j == 2:
                require(
                    entry["rtl_sha256"] == impl["source_sha256"],
                    "selected graph identity",
                )
            for n in (str(a), str(b)):
                out["task"][n] = t
                out["lanes"][n] = k
                out["design_sha256"][n] = impl["source_sha256"]
    return out


def check_plan(p, tasks):
    names(
        p,
        "schema condition_id voltage_mv temperature_c tolerance_mv tolerance_c vectors sweep_ps guard_ps repeats seed energy_lanes",
    )
    require(
        p["schema"] == "sv-plan-v1"
        and label(p["condition_id"])
        and positive(p["voltage_mv"])
        and number(p["temperature_c"])
        and positive(p["tolerance_mv"])
        and positive(p["tolerance_c"]),
        "operating block",
    )
    vectors = p["vectors"]
    require(
        type(vectors) is list
        and 0 < len(vectors) <= 65536
        and all(byte_array(v, 4) and v[:2] != v[2:] for v in vectors)
        and len(set(map(tuple, vectors))) == len(vectors),
        "trial vectors",
    )
    for lane in (0, 1, 2, 8):
        require(
            any(
                oracle(tasks, a, b, 0)[lane] != oracle(tasks, c, d, 0)[lane]
                for a, b, c, d in vectors
            ),
            "unexercised bank",
        )
    # A transition can exercise every output yet hide an echo substitution.
    # Distinguish each chosen arithmetic function at both the preload and
    # capture edges from all supported alternatives and the control responses.
    for offset, count in ((0, 6), (2, 8)):
        inputs = [(v[offset], v[offset + 1]) for v in vectors]
        traces = {
            "echo": bytes(a for a, b in inputs),
            "xor": bytes(a ^ b for a, b in inputs),
            "counter": bytes([count]) * len(vectors),
        }
        for name, (x, y) in TASKS.items():
            traces[name] = bytes((x * a + y * b) & 255 for a, b in inputs)
        for task in tasks:
            require(
                sum(t == traces[task] for t in traces.values()) == 1,
                "ambiguous task signature at preload or capture",
            )
    levels = p["sweep_ps"]
    require(
        type(levels) is list
        and len(levels) >= 2
        and all(type(x) is int and x > 0 for x in [*levels, p["guard_ps"]])
        and levels == sorted(set(levels))
        and p["guard_ps"] > levels[-1],
        "period levels",
    )
    energy = p["energy_lanes"]
    require(
        type(energy) is list
        and all(type(x) is int and x in LANES for x in energy)
        and len(set(energy)) == len(energy),
        "energy list",
    )
    require(
        type(p["seed"]) is int
        and 0 <= p["seed"] < 2**64
        and type(p["repeats"]) is int
        and 1 <= p["repeats"] <= 100000
        and len(vectors) * p["repeats"] * (len(levels) + 2 * len(energy)) <= 2_000_000,
        "schedule size",
    )


def design(root, role):
    """Validate the layout without opening any future run or test outcome."""
    f = read(root / "layout.json")
    require(
        f["role"] == role
        and f["endpoint"] == "two_edge_period"
        and label(f["process"])
        and positive(f.get("clock_threshold_mv")),
        "wrong study",
    )
    require(
        not {"corrected_ps", "model_sha256", "transfer"}.intersection(f),
        "layout must precede fitting",
    )
    vehicle = read(root / "vehicle.json")
    contract = identity(vehicle, sha(root / "vehicle.json"))
    require(all(f.get(k) == v for k, v in contract.items()), "frozen identities")
    fixture = f["evidence"] == "fixture"
    require(vehicle["role"] == ("practice" if fixture else "accepted"), "vehicle tier")
    if fixture:
        model.check_prediction(f, "fixture")
    else:
        study.validate_freeze(f)
        for name in ("procedure", "reaffirmation", "signoff"):
            src = root / (name + ".bin")
            require(
                not src.is_symlink()
                and src.is_file()
                and src.stat().st_size > 0
                and sha(src) == f[name + "_sha256"],
                "external document mismatch",
            )
    members = f["enrolled"]
    require(
        type(members) is list
        and members
        and all(label(v) for v in members)
        and members == sorted(set(members))
        and len({v.casefold() for v in members}) == len(members),
        "device roster",
    )
    require(
        set(f["features"]) == set(f["lanes"]) and "controls" in f, "missing path data"
    )
    for x in f["features"].values():
        require(
            set(x) == set(study.FEATURES)
            and all(map(number, x.values()))
            and 0 <= x["wire_fraction"] <= 1
            and min(x["logic_stages"], x["fanout"]) >= 0,
            "feature range",
        )
    p = read(root / "plan.json")
    require(
        f["plans"] == [sha(root / "plan.json")],
        "expected one precommitted condition per analysis",
    )
    tasks = tuple(v["task"] for v in vehicle["chosen"])
    check_plan(p, tasks)
    return f, p, tasks


def signals(data, vector, lane, tasks):
    names(data, "vector lane before after again diag")
    require(
        byte_array(data["vector"], 4)
        and data["vector"] == vector
        and type(data["lane"]) is int
        and data["lane"] == lane
        and all(byte_array(data[x], 16) for x in ("before", "after", "again"))
        and byte_array(data["diag"], 6),
        "readback",
    )
    prior = oracle(tasks, *vector[:2], 6, lane)
    after = oracle(tasks, *vector[2:], 8, lane)
    failures = {i for i, value in enumerate(data["after"]) if value != after[i]}
    bad = (
        data["before"] != prior
        or data["after"] != data["again"]
        or data["diag"] != vector + [83, 86]
        or bool(failures - set(LANES))
    )
    return failures, bad


def readback(path, evt, row, p, setup, tasks):
    c = setup["calibration"]
    require(
        utc(c["valid_from"]) <= utc(row["utc"]) < utc(c["valid_until"])
        and path.is_file()
        and not path.is_symlink()
        and row["trace_sha256"] == sha(path),
        "invalid trace or calibration",
    )
    if evt[0] == "reference":
        names(row, "index event utc trace_sha256")
        pair(path, c)
        return None
    names(row, "index event utc trace_sha256 voltage_mv temperature_c dut")
    for key, unit in (("voltage_mv", "mv"), ("temperature_c", "c")):
        require(
            number(row[key])
            and abs(row[key] - p[key]) + c["u_" + unit] <= p["tolerance_" + unit],
            "operating limits",
        )
    pulse = pair(path, c, evt[3], energy_plan=p if evt[0] in model.POWER else None)
    missing, bad = signals(row["dut"], model.stimulus(p, evt), evt[4], tasks)
    return pulse, missing, bad


def one(run, die, forecast, f, p, tasks):
    setup = read(run / "setup.json")
    disk = run / "plan.json"
    require(
        read(disk) == p
        and f["plans"] == [sha(disk)]
        and setup["device_id"] == die
        and setup["evidence"]
        == ("fixture" if f["evidence"] == "fixture" else "asic_silicon"),
        "unregistered run",
    )
    setup_hash = sha(run / "setup.json")
    model.check_setup(setup, p, f, sha(disk), sha(forecast))
    require(
        setup["calibration"]["threshold_mv"] == f["clock_threshold_mv"],
        "clock threshold differs from forecast",
    )
    raw = run / "raw.jsonl"
    require(
        raw.is_file() and not raw.is_symlink() and not (run / "traces").is_symlink(),
        "missing raw stream",
    )
    levels = {v: Level() for v in p["sweep_ps"]}
    invalid = 0
    guard = math.inf
    signature = sha(raw)
    with raw.open("rb") as stream:
        head = "0" * 64

        def next_row():
            nonlocal head
            b = stream.readline(1 << 20)
            require(b.endswith(b"\n"), "truncated archive")
            obj = loads(b)
            names(obj, "previous data")
            require(
                obj["previous"] == head and dumps(obj).encode() + b"\n" == b,
                "noncanonical or broken chain",
            )
            head = digest(b)
            return obj["data"]

        require(
            next_row() == archive.header(disk, run / "setup.json", forecast),
            "archive header",
        )
        before = None
        for index, evt in enumerate(archive.events(p)):
            row = next_row()
            require(
                type(row["index"]) is int
                and row["index"] == index
                and dumps(row["event"]) == dumps(evt),
                "schedule mismatch",
            )
            at = utc(row["utc"])
            require(before is None or at >= before, "time reversal")
            before = at
            result = readback(archive.trace_path(run, index), evt, row, p, setup, tasks)
            if result is None or evt[0] in model.POWER:
                continue
            pulse, failed, bad = result
            if evt[0] == "timing":
                levels[evt[3]].add(pulse, failed, evt[2])
                invalid += int(bad)
            else:
                invalid += int(bad or bool(failed))
                guard = min(guard, pulse.lower_ps)
        require(
            next_row() == {"sealed": index + 1} and not stream.read(1),
            "missing end seal",
        )
    require(
        sha(raw) == signature
        and sha(run / "setup.json") == setup_hash
        and sha(disk) == f["plans"][0],
        "changed while reading",
    )
    observed, status = {}, {}
    ordered = list(levels.values())
    blocked = model.screened_lanes(f)
    for lane in LANES:
        state, lo, hi = boundary(ordered, lane, invalid)
        if not invalid and guard <= ordered[-1].upper:
            state = "unresolved"
        if not invalid and lane in blocked:
            state = "control_censored"
        observed[lane] = (lo, hi) if state == "bracketed" else None
        status[lane] = state
    return {
        "die_id": die,
        "condition": p["condition_id"],
        "lab": setup["lab_id"],
        "lot": setup["lot_id"],
        "run_sha256": signature,
        "setup_sha256": setup_hash,
        "observed": observed,
        "status": status,
    }
