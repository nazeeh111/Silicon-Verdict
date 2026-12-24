"""Run the predeclared modular inputs on the unchanged distributed branch circuit.

Only the fixed A and Q sources can differ from the original command deck.
Delays end at D. No clock, latch or timing decision is modeled here.
"""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor

from bench.carrytile.targets import check, search, stimulus
from characterization.library import verify
from manufacturing.records import digest, formatted, require

from .. import integrity, simulator
from . import circuit, evidence, live

STAGE = "transient-operand-retention"
NAME = "applied"
WORDS = {31: (0xE10F0F0F, 0x9EF0F0F0), 32: (0xE10F0F0F, 0x1EF0F0F0)}
HOLD = "6ce68061a86a6cf3a83070e12d4d1814ab2a35db1d9cb438c1b812565d1a1c73"


def eligibility():
    report = (search.HERE / "records/report.json").read_bytes()
    require(digest(report) == HOLD, "routed check changed")
    checked = json.loads(report)
    require(
        checked["inputs"] == check.WORDS
        and checked["pins"]["strict_selected"]
        == checked["pins"]["new_strict_hits"]
        == 93489
        and all(not v["differences"] for v in checked["layouts"].values()),
        "lost support or unexpected pin discrepancy",
    )
    require(
        digest((search.HERE / "plan.md").read_bytes()) == search.PLAN,
        "different retention plan",
    )
    require(digest(search.TABLE.read_bytes()) == check.WORDS, "different inputs")
    for n, (a, q) in WORDS.items():
        i = 8 * n + 5
        require(
            stimulus.operands(i, NAME) == (a, q)
            and (a + q) % 2**32 == (a ^ q) == (1 << n) - 1,
            "input identity or modular carry class",
        )
    for mode in circuit.MODES:
        layout = checked["layouts"][mode]
        rows = layout["policies"][NAME]["tt"]
        require(
            len(rows) == 4 and all(read == [1] for _, _, _, read in rows),
            "hidden target",
        )
        evidence.assignment(mode)


def variant(cut, corner, k, grid):
    """Change the ideal operand sources. Confirm every other element by identity."""
    baseline, columns, meta = circuit.configure(cut, corner, k, "original", grid)
    before_a, before_q = meta["a"], meta["q"]
    a, q = WORDS[k]
    require((a ^ before_a) == (q ^ before_q) == 0xE10F0F0F, "unexpected input mask")
    volts = simulator.VIEWS[corner][0]
    deck = baseline.splitlines(keepends=True)
    body = {
        line.split()[0]: pos for pos, line in enumerate(deck) if line.startswith("Vin")
    }
    require(len(body) == len(cut.sources), "missing sources")
    changes = []
    for pos, (net, terminal) in enumerate(sorted(cut.sources.items())):
        if net == "branch":
            continue
        at = body[f"Vin{pos}"]
        bit = cut.inputs[net][2]
        prev = circuit.value(net, bit, before_a, before_q)
        want = circuit.value(net, bit, a, q)
        pin = f"Vin{pos} {terminal} 0 "
        require(
            deck[at] == pin + (volts if prev else "0") + "\n", "wrong original voltage"
        )
        if want != prev:
            require(
                bit is not None and (0 <= bit < 64 or 256 <= bit < 288),
                "non-operand change",
            )
            deck[at] = pin + (volts if want else "0") + "\n"
            changes.append(bit)
    expected = sorted(j + i for j in (0, 32, 256) for i in range(32) if a >> i & 1)
    require(
        len(changes) == 48 and sorted(changes) == expected, "changed source identity"
    )
    deck[0] = f"Silicon Verdict branch transfer {cut.mode} {corner} {k} {NAME} {grid}\n"
    return (
        "".join(deck),
        columns,
        {
            **meta,
            "a": a,
            "q": q,
            "variant": NAME,
            "baseline": digest(baseline.encode()),
            "flipped": sorted(changes),
            "retention_plan": search.PLAN,
            "selection": check.WORDS,
        },
    )


def entries(mode, corner):
    return {
        live.key(mode, corner, k, NAME, grid): (k, NAME, grid)
        for grid in circuit.SOLVERS
        for k in WORDS
    }


def prepare(mode, corner, fetch=False):
    eligibility()
    verify(fetch)
    cut = circuit.Cut(mode, circuit.files(mode, fetch))
    return {
        tag: variant(cut, corner, k, grid)
        for tag, (k, _, grid) in entries(mode, corner).items()
    }


def request(mode, corner, decks):
    return {
        "schema": "sv-retention-decks-1",
        **evidence.FLAGS,
        "mode": mode,
        "corner": corner,
        "registered": search.REVISION,
        "plan": search.PLAN,
        "nomination": circuit.PLAN,
        "table": check.WORDS,
        "gate_report": HOLD,
        "frozen": stimulus.FROZEN,
        "pilot": integrity.PILOT,
        "tools": {key: integrity.VERSIONS[key] for key in integrity.CODE},
        "decks": decks,
    }


def execute(mode, corner, fetch):
    integrity.versions(simulator.tools())
    evidence.calibrate((simulator.OUT / "pilot.json").read_bytes())
    jobs = prepare(mode, corner, fetch)
    control = request(
        mode, corner, {tag: digest(deck.encode()) for tag, (deck, _, _) in jobs.items()}
    )
    live.store(f"retention-{mode}-{corner}-request", control)
    schedule = list(entries(mode, corner).items())
    with ThreadPoolExecutor(max_workers=2) as pool:
        for start in (0, 2):
            futures = {
                tag: pool.submit(live.simulate, mode, corner, case, jobs[tag])
                for tag, case in schedule[start : start + 2]
            }
            for tag, work in futures.items():
                data = work.result()
                # Retain the complete solver output for independent startup checks.
                folder = simulator.BASE / "jobs" / tag
                stdout = (folder / "log").read_bytes()
                written = (simulator.OUT / (tag + ".json")).read_bytes()
                require(
                    digest(stdout) == json.loads(written)["log_sha256"],
                    "different solver messages",
                )
                live.store(
                    tag + "-solver", {"log": simulator.pack(stdout.decode("utf-8"))}
                )
                require(
                    formatted(data)
                    == (simulator.OUT / (tag + "-timing.json")).read_bytes(),
                    "damaged timing output",
                )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=circuit.MODES)
    cli.add_argument("corner", choices=circuit.PERIOD)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--prepare", action="store_true")
    args = cli.parse_args()
    if args.prepare:
        for name, (deck, _, meta) in prepare(
            args.mode, args.corner, args.fetch
        ).items():
            print(name, digest(deck.encode()), meta["baseline"], len(meta["flipped"]))
    else:
        execute(args.mode, args.corner, args.fetch)
