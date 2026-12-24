"""Bind each follow-up to its full public voltage archive and preregistered input.

Compact replay rechecks the manifest, solver request, numerical records and
all paired decisions. Raw mode generates every netlist before decoding the
voltage and log files. No program from a result branch is imported or run.
"""

import argparse
import json
from pathlib import Path

from asic.recurrence import archives
from manufacturing.records import digest, formatted, require, tree

from .. import integrity
from . import evidence, independent, monitor
from .resolution import decks, restart
from .resolution import run as precise
from .side_input import forecast
from .side_input import run as pins
from .side_input.taps import ACTIVE

FOLDER = Path(__file__).parent / "records/followup"
SETS = (*decks.LOADS, *forecast.JOBS)
PRODUCER = {
    "resolution": "4ca435427e94795a9bf88e25192c82955bf4727d",
    "side": "2934c4bf7ac6441bd332f8f5b8a5a454f344e9d9",
}
RESUMED = {
    "heavy": "faef01454c283352172cbe7f574b11484da7f1d9",
    "light": "1560c2324f817282b1ebf7e30a3b38d470c5d970",
    "nominal": "1560c2324f817282b1ebf7e30a3b38d470c5d970",
}
INDEX = {
    "heavy": "e492e21049cb01d81890d3ce50192bc498656fecdee9f3e4d2cc9a4f8baa1de1",
    "light": "77236787c36c3ccd959f7a7c318f8ceea61c6098271f5377edb8abefd71b1595",
    "nominal": "d18b6b761ad14b84472ed078cfcc72a1ef8c9eb46804bdaee2c00f40d0217364",
    "clamp": "2dfa020420cc9c98980005a11ce89bf8d7c8992fcf6961be53445b10c532d740",
    "fast": "4422159529210013c048c44a904f0137c5db699f95f8b9660e6f3524b83f8ffe",
    "natural": "000c84d419759b1633ade4cb3ac02cbacb2b6dc4e87973fd5b9e25c212092a21",
    "slow": "bccda802c660757033a765ea8f9a0d8efc0f7c06749b50c78f79a4aa05ed00d4",
    "typical": "1f54f2088c53f91c602d8fbf6393dbc3b4e591ba069084f1881991aca4ee4425",
}


def specification(group):
    require(group in SETS, "unregistered family")
    if group in decks.LOADS:
        return (
            "resolution",
            decks.cases(group),
            decks.request(group, precise.expected(group)),
        )
    return "side", forecast.entries(group), pins.request(group)


def stage(group):
    if group in RESUMED:
        return "transient-operand-resume-" + group
    return (
        "transient-operand-" + ("resolve-" if group in decks.LOADS else "side-") + group
    )


def required(group):
    kind, entries, control = specification(group)
    name = kind + "-" + group + "-request.json"
    wanted = {"pilot.json", name} | {
        tag + ext for tag in entries for ext in restart.KINDS
    }
    return wanted, name, digest(formatted(control))


def checks(group, receipt):
    kind, _, _ = specification(group)
    meta = archives.check(receipt, stage(group))
    require(
        meta["head_sha"] == RESUMED.get(group, PRODUCER[kind]), "wrong circuit revision"
    )
    sha = integrity.bind(receipt)
    if group in RESUMED:
        prior = restart.original(group)
        base = integrity.bind(prior["receipt"])
        req = restart.request(group)
        note = "resolution-" + group + "-restart.json"
        require(
            set(sha)
            == {note, "pilot.json"}
            | {tag + ext for tag in req["decks"] for ext in restart.KINDS}
            and sha.pop(note) == digest(formatted(req)),
            "replayed a complete trace or missed a failure",
        )
        for tag in req["decks"]:
            del base[tag + "-failure.json"]
        require(
            set(base) & set(sha) == {"pilot.json"}
            and base["pilot.json"] == sha["pilot.json"],
            "overlap between attempts",
        )
        sha = {**base, **sha}
    wanted, name, code = required(group)
    require(
        set(sha) == wanted and sha[name] == code,
        "different job population or deck list",
    )
    return sha


def provenance(group):
    if group in RESUMED:
        return {"interrupted": restart.original(group)["receipt"]["pin"]}
    return {}


def check_internal(case, trace):
    internal = trace["internal"]
    events = internal["edges"]
    require(set(events) == set(ACTIVE), "internal pins")
    for gate, values in events.items():
        require(
            len(values) % 2 == 1 and values == sorted(values), "edge count or order"
        )
        for j, (t, up, a, b) in enumerate(values):
            require(
                all(type(x) is int for x in (t, up, a, b))
                and up == (ACTIVE[gate] ^ (j % 2))
                and 1000000 < t <= independent.STOP_FS[case["corner"]]
                and a <= t <= b
                and 0 < b - a <= independent.STEP_FS[case["grid"]] + 2,
                "internal interval",
            )
    at = {k: v[-1][0] for k, v in events.items()}
    arrival = trace["summary"]["endpoints"]["29"]["crossings_fs"][-1]
    require(
        internal["segment_fs"]
        == {
            "B1_Y": at["Y"] - at["B1"],
            "wire_Y": at["nor_B"] - at["Y"],
            "nor": at["nor_Y"] - at["nor_B"],
            "wire_D": arrival - at["nor_Y"],
        },
        "decomposition",
    )


def validate(group, record):
    kind, entries, control = specification(group)
    sha = checks(group, record["receipt"])
    require(
        record["schema"] == "sv-followup-1"
        and record["set"] == group
        and record["approved"] is record["physical"] is False
        and record["decision"] == "HOLD",
        "claim type",
    )
    expected = provenance(group)
    require(
        {k: record[k] for k in record if k == "interrupted"} == expected,
        "missing or different interruption",
    )
    require(set(record["observations"]) == set(entries), "incomplete panel")
    for tag, case in entries.items():
        t = record["observations"][tag]
        require(t["input_sha256"] == control["decks"][tag], "altered deck")
        if kind == "side":
            evidence.compact_trace(
                t, (case["ones"], "side", case["grid"]), case["corner"]
            )
            check_internal(case, t)
            target = t
        else:
            evidence.compact_trace(t, case, "ss")
            target = t["summary"]
        require(
            digest(formatted(target)) == sha[tag + "-timing.json"],
            "stored timing digest",
        )
    if group in INDEX:
        require(
            digest(formatted(record)) == INDEX[group], "different retained observations"
        )


def recover(group, receipt, fetch=False, files=None):
    kind, entries, control = specification(group)
    sha = checks(group, receipt)
    if files is None:
        files = archives.raw(receipt, stage(group), fetch)
    blobs = {
        path.removeprefix(integrity.PREFIX): value for path, value in files.items()
    }
    if group in RESUMED:
        prior = restart.recover(group, fetch)
        note = blobs.pop("resolution-" + group + "-restart.json")
        require(
            note == formatted(restart.request(group))
            and set(prior) & set(blobs) == {"pilot.json"}
            and blobs["pilot.json"] == prior["pilot.json"],
            "conflicting restart payload",
        )
        blobs = {**prior, **blobs}
    require(
        {name: digest(v) for name, v in blobs.items()} == sha,
        "missing or swapped waveform",
    )
    evidence.calibrate(blobs["pilot.json"])
    if kind == "side":
        cut, prior = forecast.setup(fetch)
        prepared = forecast.prepare(group, cut, prior)
        forecast.check_group(group, prepared)
    else:
        prepared = decks.prepare(group, fetch)
    require(
        {k: digest(deck.encode()) for k, (deck, _, _) in prepared.items()}
        == control["decks"],
        "changed reconstruction",
    )
    result = {}
    for tag, case in entries.items():
        data = blobs[tag + ".json"]
        solver = blobs[tag + "-solver.json"]
        if kind == "side":
            item = json.loads(data)
            messages = json.loads(solver)
            require(
                data == formatted(item) and solver == formatted(messages),
                "canonical payloads",
            )
            t = pins.analyze(tag, case, prepared[tag], item, messages)
        else:
            t = evidence.analyze(
                tag, data, prepared[tag], "ss", case, control["decks"][tag]
            )
            monitor.verify_startup(t, solver)
        result[tag] = t
        require(
            formatted(t if kind == "side" else t["summary"])
            == blobs[tag + "-timing.json"],
            "two-reader check " + tag,
        )
    record = {
        "schema": "sv-followup-1",
        **evidence.FLAGS,
        "set": group,
        "receipt": receipt,
        **provenance(group),
        "observations": result,
    }
    validate(group, record)
    return record


def read(group, *, raw=False, fetch=False):
    require(group in SETS and (not fetch or raw), "unknown set or request")
    path = FOLDER / (group + ".json")
    buf = path.read_bytes()
    doc = json.loads(buf)
    validate(group, doc)
    require(formatted(doc) == buf, "different projection format")
    if raw:
        require(
            formatted(recover(group, doc["receipt"], fetch)) == buf,
            "different raw reconstruction",
        )
    return doc


def admit(group, run, commit, fetch):
    require(group in SETS, "job not registered")
    path = FOLDER / (group + ".json")
    require(not path.exists(), "will not replace earlier results")
    if fetch:
        tree(commit, True)
    receipt, files = archives.seal(run, commit, stage(group))
    body = recover(group, receipt, fetch, files)
    FOLDER.mkdir(exist_ok=True)
    with path.open("xb") as stream:
        stream.write(formatted(body))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("group", nargs="?", choices=SETS)
    parser.add_argument("--fetch", action="store_true")
    select = parser.add_mutually_exclusive_group()
    select.add_argument("--raw", action="store_true")
    select.add_argument("--admit", nargs=2, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.admit:
        require(args.group, "use one named job for admission")
        admit(args.group, *args.admit, args.fetch)
    for group in [args.group] if args.group else SETS:
        item = read(group, raw=args.raw, fetch=args.fetch and not args.admit)
        obs = item["observations"]
        print(
            group,
            item["receipt"]["pin"]["run"],
            digest(formatted(item)),
            len(obs),
            sum(t["summary"]["rows"] for t in obs.values()),
            sum(bool(t["solver_messages"]) for t in obs.values()),
            flush=True,
        )


if __name__ == "__main__":
    main()
