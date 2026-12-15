"""Measure stored state, checking the actual pad edges against the width contract."""

import argparse

from characterization.carrier import composite, console, delivery, joint, startup
from characterization.transient import cone, integrity, journal, sampling
from characterization.transient import simulator as sim
from characterization.words import experiment, prior
from manufacturing.records import digest, formatted, require

from . import inputs as i

BITS = tuple(range(124))
CHANNELS = ("pad", "p2c", "ctrl_input", "ctrl_gate", "slot_gate", "clk")
REPORT = "width-summary.json"


def check_pad(table, row):
    """Check both polarities directly, independently of waveform construction."""
    ext = table["nets"]["pad"]
    p = row["ps"] * 1000
    high = row["high_fs"]
    rises = [1500000, 14900000, 28300000, 41700000, 41700000 + p]
    falls = [t + v for t, v in zip(rises, [1000000] * 3 + [high] * 2, strict=True)]
    require(
        ext["ordered"]
        and table["period_ps"] == row["ps"]
        and all(
            abs(x - y) <= 1
            for field, expected in (("rises_fs", rises), ("falls_fs", falls))
            for x, y in zip(ext[field], expected, strict=True)
        ),
        "incorrect pad waveform",
    )


def decision(table, row):
    check_pad(table, row)
    clocks = table["nets"]
    states = table["states"]
    require(
        set(states) == set(map(str, BITS))
        and set(clocks) == set(states) | {"pad", "clk"}
        and set(table["idle"]) == {"idle_project", "idle_half"}
        and all(composite.order(c) is c["ordered"] for c in clocks.values())
        and table["terminal"] == table["path"]["clk"],
        "signal inventory",
    )
    root = clocks["clk"]
    bad = [k for k, x in clocks.items() if not x["ordered"]]
    ready = root["ordered"] and all(
        a * 1000 < r < f < b * 1000
        for a, b, r, f in zip(
            joint.WINDOW,
            joint.LATE,
            root["rises_fs"][:3],
            root["falls_fs"][:3],
            strict=True,
        )
    )
    pair = table["terminal"]
    if pair["status"] == "pair":
        require(
            all(pair[k] == root[k][-2:] for k in ("rises_fs", "falls_fs")),
            "root timing",
        )
    delivered = bool(
        ready
        and pair["status"] == "pair"
        and max(table["idle"].values()) <= 200
        and table["coverage"]
        and not bad
    )
    errors = {k: [] for k in ("initial_errors", "control_errors", "wrong", "ambiguous")}
    for bit in BITS:
        values = states[str(bit)]
        require(
            len(values) == 4
            and all(v is None or type(v) is int and v in (0, 1) for v in values),
            "invalid stored logic",
        )
        a, b, c = (joint.oracle(bit, j) for j in range(3))
        if values[:2] != [a, b]:
            errors["initial_errors"].append(bit)
        if bit in joint.REFS and values[2:] != [c, c]:
            errors["control_errors"].append(bit)
        if values[2] is None or values[2] != values[3]:
            errors["ambiguous"].append(bit)
        elif values[2] != c:
            errors["wrong"].append(bit)
    return {
        "qualified": delivered
        and not errors["initial_errors"]
        and not errors["control_errors"],
        "prepared": bool(ready),
        "delivered": delivered,
        "malformed": bad,
        "all_bits": delivered and not any(errors.values()),
        **errors,
    }


def samples(data, cols, meta, row):
    require(
        meta["corner"] == "tt"
        and sorted(meta["registers"]) == list(BITS)
        and meta["period_ps"] == row["ps"],
        "bank",
    )
    end = meta["limit_ps"]
    require(data[0][0] == 0 and abs(data[-1][0] * 1e12 - end) < 0.01, "trace duration")
    idx = {k: j + 1 for j, k in enumerate(cols)}
    ref = float(sim.VIEWS["tt"][0])
    pad = float(joint.ref.IO["tt"])
    clocks = {
        "clk": joint.clock(data, idx["clk"], ref, end),
        "pad": joint.clock(data, idx["pad"], pad, end),
    }
    phases = {
        k: delivery.segment(
            data, idx[k], pad if k == "pad" else ref, joint.LATE[-1] + 1800, end
        )
        for k in CHANNELS
    }
    pair = phases["clk"]
    coverage = pair["status"] == "pair" and pair["rises_fs"][-1] / 1000 + 3300 < end
    states = {}
    idle = {
        k: round(1000 * max(abs(v[idx[k]]) for v in data) / ref)
        for k in ("idle_half", "idle_project")
    }
    for bit in BITS:
        local = joint.clock(data, idx[f"{bit}_CLK"], ref, end)
        clocks[str(bit)] = local
        q = [None] * 4
        if coverage:
            a, b = (x / 1000 for x in pair["rises_fs"])
            t = local["rises_fs"][4] / 1000 - 100 if local["ordered"] else None
            q = [
                cone.level(data, idx[f"{bit}_Q"], ref, x) if x is not None else None
                for x in (a - 400, t, b + 2700, b + 3300)
            ]
        states[str(bit)] = q
    return {
        "states": states,
        "nets": clocks,
        "terminal": pair,
        "path": phases,
        "idle": idle,
        "period_ps": row["ps"],
        "coverage": coverage,
        "window_ps": [joint.BEGIN - 500, end - 200],
    }


def score(data, raw, meta, row):
    require(
        raw["input_sha256"] == row["input"]
        and digest(formatted(raw["columns"])) == row["columns"]
        and raw["rows"] == len(data)
        and raw.get("solver_messages", []) in ([], integrity.STEPS),
        "trace identity",
    )
    table = samples(data, raw["columns"], meta, row)
    return {
        "checkpoints": table,
        "source": row,
        "rows": len(data),
        "diagnostics": experiment.diagnostics(raw),
        "decision": decision(table, row),
        "sensitivity": sampling.verify(data, raw["columns"], meta, table, joint=True),
        "grid_policy": sampling.PROTOCOL,
        "clock_errors": composite.correlate(table),
        "bytes": prior.words(table["states"]),
        "raw_sha256": digest(formatted(raw)),
    }


def header(policy, k, tools, models):
    return {
        "schema": "sv-duty-control-1",
        "physical": False,
        "approved": False,
        "evidence": "simulated_full_bank",
        "controls": i.CENTRAL,
        "policy": policy,
        "key": k,
        "plan": i.PLAN,
        "schedule": i.LOCK,
        "tools": tools,
        "models": models,
        "console": console.policy(),
        "startup": startup.PIN,
        "timeout_seconds": experiment.TIMEOUT,
    }


def run(policy, k, fetch=False):
    planned = i.locked()
    labels = [i.name(policy, k, m) for m in i.MODES]
    progress = journal.Journal(f"width-{policy}-{k}", labels)
    models = {
        k: digest((sim.BIN / (k + ".osdi")).read_bytes()) for k in ("r3_cmc", "mosvar")
    }
    report = header(policy, k, sim.tools(), models)
    report["outcomes"] = {}
    for m, label in zip(i.MODES, labels, strict=True):
        with progress.call(label):
            deck, cols, meta, row = i.construct(policy, k, m, fetch)
            require(row == planned[label], "simulation differs from registered deck")
            print("BEGIN", label, row["input"], flush=True)
            data, raw = console.simulate(label, deck, cols, timeout=experiment.TIMEOUT)
            with (sim.OUT / (label + ".json")).open("xb") as f:
                f.write(formatted(raw))
            result = score(data, raw, meta, row)
            report["outcomes"][m] = result
            print("END", label, result["bytes"], result["decision"], flush=True)
            del data, raw
    with (sim.OUT / REPORT).open("xb") as f:
        f.write(formatted(report))
    progress.complete()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("policy", choices=i.SETS)
    parser.add_argument("key", choices=i.LEVELS)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    run(args.policy, args.key, args.fetch)
