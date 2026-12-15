"""Build eleven new paired clock stimuli without changing the frozen circuit."""

import argparse
import json
from math import ceil
from pathlib import Path

from characterization.carrier import joint
from characterization.words import experiment as origin
from manufacturing.records import digest, formatted, require

HERE = Path(__file__).resolve().parent
PLAN = "82f8b6d99d74369f74dcff590cd6827d140d39995eed5ea6fbc27ea5ae03e23b"
TABLE = HERE / "inputs.json"
LOCK = "7362feaa214c6b32173f379df7253bc7e4b3b9a34d66f23636463b76aeac0219"
STUDY = "transient-width"
LEVELS = {"a": 1575, "b": 1640, "c": 1670, "d": 1730, "e": 1760, "f": 1825, "g": 5000}
SETS = {"fixed": "abcdefg", "half": "bcde"}
MODES = origin.MODES
TIMES = (1575, 1640, 1670, 1700, 1730, 1760, 1825)
CENTRAL = "e9dbfb3374a148ef3a3923c53e2062335954c6de"


def jobs():
    return [(policy, k) for policy, keys in SETS.items() for k in keys]


def check():
    origin.prior_controls()
    origin.locked()
    require(
        PLAN is not None and digest((HERE / "plan.md").read_bytes()) == PLAN,
        "unregistered comparison",
    )
    require(
        joint.WINDOW == [1500, 14900, 28300] and joint.BEGIN == 41700,
        "preparation timing changed",
    )
    require(
        wave("fixed", 1700) == wave("half", 1700) == joint.source(1700),
        "different bridge",
    )


def name(policy, k, mode):
    require((policy, k) in jobs() and mode in MODES, "unregistered case")
    return f"width-{policy}-{k}-{mode}"


def high(policy, p):
    require(policy in SETS and p in (*TIMES, 5000), "unsupported width or spacing")
    return 850 if policy == "fixed" else min(p / 2, 1000)


def wave(policy, p):
    width = high(policy, p)
    pulses = [(t, 1000) for t in joint.WINDOW] + [
        (joint.BEGIN + i * p, width) for i in (0, 1)
    ]
    return [(0, 0)] + [event for t, w in pulses for event in ((t, 1), (t + w, 0))]


def line(stimulus):
    return joint.cone.drive("pad", "pad", "inputpin", stimulus, joint.ref.IO["tt"], 150)


def construct(policy, k, mode, fetch=False):
    key = name(policy, k, mode)
    base, cols, meta = origin.reference("tt", mode, fetch)
    p = LEVELS[k]
    stop = ceil(joint.BEGIN + p + 6500)
    step = joint.drive.SETTINGS[meta["quality"]][2]

    def end(t):
        return f"tran {step}p {t}p 0 {step}p"

    old = line(joint.source(meta["period_ps"]))
    updated = line(wave(policy, p))
    changes = {old: updated, end(meta["limit_ps"]): end(stop)}
    edited = base
    for before, after in changes.items():
        require(
            edited.count("\n" + before + "\n") == 1
            and "\n" + after + "\n" not in edited,
            "deck change",
        )
        edited = edited.replace("\n" + before + "\n", "\n" + after + "\n")
    delta = [
        (x, y)
        for x, y in zip(base.splitlines(), edited.splitlines(), strict=True)
        if x != y
    ]
    require(delta == list(changes.items()), "unexpected circuit change")
    net = {**meta, "period_ps": p, "limit_ps": stop}
    row = {
        "name": key,
        "corner": "tt",
        "key": k,
        "mode": mode,
        "policy": policy,
        "ps": p,
        "high_fs": int(high(policy, p) * 1000),
        "base": digest(base.encode()),
        "input": digest(edited.encode()),
        "common": digest(
            edited.replace("\n" + updated + "\n", "\n* stimulus\n").encode()
        ),
        "net": digest(formatted(net)),
        "columns": digest(formatted(cols)),
    }
    return edited, cols, net, row


def validate(rows):
    want = [name(a, b, c) for a, b in jobs() for c in MODES]
    require(
        [r["name"] for r in rows] == want
        and len({r["input"] for r in rows}) == len(rows) == 22,
        "width manifest",
    )
    old = origin.locked()
    result = {r["name"]: r for r in rows}
    for a, b in jobs():
        for m in MODES:
            r = result[name(a, b, m)]
            ref = old[origin.name("tt", "b", m)]
            require(
                r["mode"] == m
                and r["key"] == b
                and r["policy"] == a
                and r["corner"] == "tt"
                and r["ps"] == LEVELS[b]
                and r["high_fs"] == high(a, r["ps"]) * 1000
                and (r["base"], r["columns"]) == (ref["base"], ref["columns"])
                and r["input"] not in {q["input"] for q in old.values()},
                "width plan drift",
            )
            if a == "half":
                control = result[name("fixed", b, m)]
                for key in ("common", "ps", "net", "columns", "base"):
                    require(control[key] == r[key], "unmatched clock control")
                require(control["high_fs"] != r["high_fs"], "identical widths")
    return result


def locked():
    check()
    raw = TABLE.read_bytes()
    require(LOCK == digest(raw), "different stimulus schedule")
    return validate(json.loads(raw))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--record", action="store_true")
    args = cli.parse_args()
    check()
    rows = [construct(a, b, m, args.fetch)[3] for a, b in jobs() for m in MODES]
    validate(rows)
    raw = formatted(rows)
    if args.record:
        require(LOCK is None, "already frozen")
        with TABLE.open("xb") as f:
            f.write(raw)
    else:
        require(
            locked() == validate(rows) and TABLE.read_bytes() == raw, "different decks"
        )
    print("22 paired clock inputs", digest(raw))
