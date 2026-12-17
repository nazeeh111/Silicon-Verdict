"""Bind every result to its own frozen deck and rebuild the score from the retained evidence."""

import argparse
import json
import subprocess
from functools import lru_cache

from asic.recurrence import archives
from characterization.aliases import verify as original
from characterization.carrier import composite, pad_audit, startup
from characterization.transient import integrity, simulator
from characterization.transport import eligibility
from manufacturing.records import digest, formatted, require

from . import decision, run
from . import decks as d
from . import readout as r

FREEZE = "5d45ae194c3ee86b840b82599fa824bb80ad7242"
ROOT = d.BASE / "records"
INDEX = ROOT / "index.json"
RESULT = ROOT / "summary.json"
PIN = "360f0286305f6e9a5f8f2807831c300ac068b304605f08dd63fd0a5f175b8c04"
NOTE = "9bfdf050dd1402f569d50c5d9ab81b6b3c3634880cc37d1091d97d79ecc12102"
READER = "db869a6a3922e8ea2c1ec5e7ae000f044def8b423a995cce5a2a522e2413ab59"


def provenance():
    require(
        digest(eligibility.DISCLOSURE.read_bytes()) == NOTE
        and digest((d.BASE / "eligibility.py").read_bytes()) == READER,
        "pulse audit drift",
    )


def recorded():
    b = INDEX.read_bytes()
    require(digest(b) == PIN, "unauthenticated idle record")
    return json.loads(b)


@lru_cache(maxsize=24)
def source(rev):
    files = [
        "characterization/" + name
        for name in (
            "transport/plan.md",
            "transport/decks.py",
            "transport/schedule.json",
            "transport/decision.py",
            "transport/readout.py",
            "transport/run.py",
            "transport/test_transport.py",
            "aliases/decks.py",
            "aliases/readout.py",
            "carrier/console.py",
            "carrier/composite.py",
            "carrier/delivery.py",
            "carrier/drive.py",
            "carrier/joint.py",
            "carrier/matrix.py",
            "carrier/startup.py",
            "words/experiment.py",
            "transient/cone.py",
            "transient/reduce.py",
            "transient/simulator.py",
            "transient/integrity.py",
            "transient/sampling.py",
            "transient/journal.py",
        )
    ]
    files.extend(
        [
            "asic/fourway/delivery.py",
            "asic/fourway/logic.py",
            "bench/fourway/catalog.json",
        ]
    )

    def tree(s):
        return subprocess.check_output(
            ["git", "ls-tree", "-r", s, "--", *files], cwd=d.BASE.parents[1]
        )

    base = tree(FREEZE)
    require(
        len(base.splitlines()) == len(files) and tree(rev) == base,
        "different experimental code",
    )
    subprocess.run(
        ["git", "merge-base", "--is-ancestor", FREEZE, rev],
        cwd=d.BASE.parents[1],
        check=True,
    )


def retained(record, row):
    require(
        record["source"] == row and type(record["rows"]) is int and record["rows"] > 0,
        "metadata",
    )
    startup.checked(record["diagnostics"])
    nets = record["nets"]
    terminal = record["terminal"]
    require(
        set(nets) == {"pad", "clk", *map(str, range(124))}
        and all(composite.order(k) is k["ordered"] for k in nets.values())
        and terminal == record["path"]["clk"]
        and set(record["idle"]) == {"idle_half", "idle_project"},
        "clock census",
    )
    eligibility.aligned(terminal)
    faults = r.clocks(nets, terminal, record["idle"], row)
    reads = record["samples"]
    veto = {"clock": faults}
    crossings = 0
    state = [None] * 124
    if faults:
        require(not reads, "clock failure provided a verdict")
    else:
        a, b = terminal["rises_fs"]
        times = (a - 500000, b - 100000, b + 2500000, b + 2750000, b + 3000000)
        for snapshot, t in zip(reads, times, strict=True):
            left, right = snapshot["neighbors_fs"]
            require(
                len(snapshot["samples_ppm"]) == len(snapshot["states"]) == 124
                and abs(snapshot["t_ps"] * 1000 - t) < 0.01
                and left <= t <= right
                and right - left <= 7000,
                "misaligned read",
            )
            for actual, triplet in zip(
                snapshot["states"], snapshot["samples_ppm"], strict=True
            ):
                expected = original.decide(triplet)
                if expected == "boundary":
                    crossings += 1
                else:
                    require(
                        actual == expected and (actual is None or type(actual) is int),
                        "readout bin",
                    )
        state = r.bits.consensus([x["states"] for x in reads[-3:]])
        for j, label in enumerate(("preload", "launch", "controls")):
            sample = reads[j]["states"] if j < 2 else state
            expected = r.bits.oracle(row, j)
            veto[label] = [
                k
                for k in range(124)
                if sample[k] != expected[k] and (j < 2 or k < 48 or k >= 112)
            ]
    require(
        veto == record["veto"]
        and record["valid"] is (not any(veto.values()))
        and state == record["settled"]
        and r.bits.fields(state) == record["observed"],
        "recomputed samples",
    )
    return crossings


def recover(mode, trial, level, raw=False, fetch=False):
    book = d.read()
    names = {s: d.slug(mode, trial, level, s) for s in d.SETTINGS}
    folder = ROOT / mode / trial / level
    data, receipt = archives.read(
        d.STAGE, [run.FILE], root=folder, prefix=integrity.PREFIX
    )
    record = data[run.FILE]
    files = integrity.bind(receipt)
    integrity.versions(record["tools"])
    require(
        set(files) == {run.FILE, "pilot.json", *[n + ".json" for n in names.values()]}
        and set(record["results"]) == set(d.SETTINGS)
        and record
        == {
            **run.header(
                mode, trial, level, record["tools"], pad_audit.load()["extra_models"]
            ),
            "results": record["results"],
            "decision": record["decision"],
        },
        "wrong circuit inventory",
    )
    provenance()
    attribution = {}
    material = None
    revision = receipt["manifest"]["head_sha"]
    if raw or fetch:
        source(revision)
        material = archives.raw(receipt, d.STAGE, fetch)
    count = 0
    for s, n in names.items():
        item = record["results"][s]
        row = book["jobs"][n]
        require(item["raw_sha256"] == files[n + ".json"], "waveform missing")
        count += retained(item, row)
        if material is not None:
            trace = material[integrity.PREFIX + n + ".json"]
            payload = json.loads(trace)
            deck, cols, metadata = d.program(mode, trial, level, s, fetch)
            require(
                metadata == row
                and cols == payload["columns"]
                and digest(deck.encode()) == row["input"]
                and formatted(payload) == trace,
                "different inputs",
            )
            values = simulator.parse(simulator.unpack(payload["trace"]), cols)
            require(
                formatted(r.outcome(values, payload, row)) == formatted(item),
                "waveform mismatch",
            )
            peaks = eligibility.idle(values, cols)
            del values, payload, trace
        else:
            cert = recorded()[mode][trial][level]
            peaks = cert["attribution"][s]["max_abs_volts"]
        attribution[s] = eligibility.check(item, row, peaks)
        if material is None:
            require(attribution[s] == cert["attribution"][s], "pulse certificate drift")
    choice = r.combine(record["results"], book["jobs"][names["base"]])
    require(record["decision"] == choice, "incorrect joint decision")
    item = {
        "run": receipt["pin"]["run"],
        "sha": receipt["pin"]["commit"],
        "revision": revision,
        "receipt": digest((folder / (d.STAGE + ".json")).read_bytes()),
        "rounding_boundary": count,
        "attribution": attribution,
        **choice,
    }
    print(
        mode,
        trial,
        level,
        item["run"],
        item["periods_fs"],
        item["readback"]["bytes"],
        item["valid"],
        flush=True,
    )
    return item


def group(mode, raw=False, fetch=False):
    return {t: {k: recover(mode, t, k, raw, fetch) for k in d.POINTS} for t in d.TRIALS}


def summarize(panel):
    trials = [v for m in panel.values() for t in m.values() for v in t.values()]
    require(
        len(trials) == len({x["run"] for x in trials}) == 16,
        "duplicated or missing condition",
    )
    return {
        "schema": "sv-transport-result-1",
        "schedule": d.LOCK,
        "precommit": FREEZE,
        "physical": False,
        "approved": False,
        "evidence": d.EVIDENCE,
        "inventory": digest(formatted(panel)),
        "rounding_boundary": sum(r["rounding_boundary"] for r in trials),
        "original_reader": decision.assessment(panel, d.policy()),
        "audit_note": NOTE,
        "audit_code": READER,
        "trials": eligibility.score(panel),
    }


def verify(raw=False, fetch=False, record=False):
    if record:
        require(raw or fetch, "a new inventory requires complete raw simulation replay")
        require(PIN is None, "results sealed")
    panel = {k: group(k, raw, fetch) for k in d.PROGRAMS}
    outcome = summarize(panel)
    if record:
        require(PIN is None, "results sealed")
        for path, item in ((INDEX, panel), (RESULT, outcome)):
            with path.open("xb") as fd:
                fd.write(formatted(item))
    else:
        require(digest(formatted(panel)) == PIN, "unexpected inventory")
    require(
        INDEX.read_bytes() == formatted(panel)
        and RESULT.read_bytes() == formatted(outcome),
        "summary drift",
    )
    print("VERIFIED", outcome["inventory"], digest(formatted(outcome)))
    return outcome


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for flag in ("raw", "fetch", "record"):
        cli.add_argument("--" + flag, action="store_true")
    choose = cli.add_mutually_exclusive_group()
    choose.add_argument("--point", nargs=3)
    choose.add_argument("--layout", choices=d.PROGRAMS)
    a = cli.parse_args()
    if a.point:
        recover(*a.point, a.raw, a.fetch)
    elif a.layout:
        items = group(a.layout, a.raw, a.fetch)
        require(
            digest(INDEX.read_bytes()) == PIN
            and items == json.loads(INDEX.read_bytes())[a.layout],
            "panel mismatch",
        )
        print("REPLAY", a.layout, digest(formatted(items)))
    else:
        out = verify(a.raw, a.fetch, a.record)
        for key, results in out["trials"].items():
            print(key, results["clock"], results["bit_forecast"])
