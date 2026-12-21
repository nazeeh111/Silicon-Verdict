"""Bind one registered placement and view to a complete public run.

The offline path verifies the hashes and arithmetic in the small retained
reports. Raw replay additionally regenerates the transistor netlists and reads
the archived voltages independently. It never executes downloaded programs.
"""

import argparse
import json
import re

from asic.recurrence import archives
from bench.carrytile import protocol
from manufacturing.records import digest, formatted, require

from .. import integrity, simulator
from . import circuit, independent, live, metric

STAGE = "transient-operand-pair"
RECORDS = circuit.HOME / "records"
FLAGS = {"physical": False, "approved": False, "decision": "HOLD"}
VIEWS = [(mode, corner) for corner in ("tt", "ff", "ss") for mode in circuit.MODES]


def cases(mode, corner):
    require((mode, corner) in VIEWS, "outside the registered population")
    return {
        f"operands-{mode}-{corner}-{k}-{variant}-{grid}": (k, variant, grid)
        for k in (31, 32)
        for grid in ("coarse", "fine")
        for variant in ("original", "coupled")
    }


def assignment(mode):
    """Bind nominations to the previously reported TT endpoints, even at SS/FF."""
    estimates = protocol.estimates(mode, "tt", [253, 261])
    for i, k in ((253, 31), (261, 32)):
        row = estimates["cases"][str(i)]
        a, q = circuit.operands(k, "original")
        require(
            (row["ones"], row["carry"], row["sign"], row["a"], row["q"])
            == (k, 1, "fall", a, q),
            "changed original stimulus",
        )
        pins = {}
        for item in row["lanes"]:
            (bit,) = item["target_bits"]
            pins[item["method"]] = 32 * item["lane"] + bit
        require(
            (pins["default"], pins["neural"]) == independent.PAIRS[mode][k]
            and tuple(pins.values()) == circuit.TARGETS[mode][k],
            "moved observation",
        )
    return estimates


def inventory(receipt, mode, corner):
    manifest = archives.check(receipt, STAGE)
    checks = integrity.bind(receipt)
    root = "operands-" + mode + "-" + corner
    names = {"pilot.json", root + "-request.json", root + "-comparison.json"}
    for tag in cases(mode, corner):
        names.update([tag + ".json", tag + "-timing.json"])
    require(
        set(checks) == names and len(checks) == 19, "incomplete or extra observations"
    )
    require(manifest["artifacts"][0]["selected"] == 19, "run selection")
    return checks


def calibrate(payload):
    """The same six analytic RC and loaded inverter controls must be present."""
    require(digest(payload) == integrity.PILOT, "different reference traces or build")
    body = json.loads(payload)
    integrity.versions(body)
    for corner in simulator.VIEWS:
        for grid in simulator.OPTIONS:
            record = body["records"][corner][grid]
            deck, cols = simulator.pilot(corner, grid)
            values = integrity.traces(record, cols, deck)
            require(
                simulator.score(values, corner) == record["summary"], "pilot changed"
            )


def request_check(request, mode, corner, entries):
    require(
        request
        == dict(
            FLAGS,
            schema="sv-preload-solver-1",
            mode=mode,
            corner=corner,
            plan=circuit.PLAN,
            registration=circuit.REGISTRATION,
            cases=[list(x) for x in entries.values()],
            pilot=integrity.PILOT,
            tools={k: integrity.VERSIONS[k] for k in integrity.CODE},
            decks=request["decks"],
        )
        and set(request["decks"]) == set(entries)
        and all(re.fullmatch("[0-9a-f]{64}", sha) for sha in request["decks"].values()),
        "wrong solver request",
    )
    require(
        digest((circuit.HOME / "plan.md").read_bytes()) == circuit.PLAN,
        "protocol differs from registration",
    )


def analyze(tag, payload, expected, corner, entry, deck_id):
    deck, columns, metadata = expected
    record = json.loads(payload)
    observation = record["observation"]
    require(
        record
        == dict(
            FLAGS,
            schema="sv-preload-transient-1",
            settings=metadata,
            observation=observation,
            log_sha256=record["log_sha256"],
        )
        and re.fullmatch("[0-9a-f]{64}", record["log_sha256"])
        and observation["input_sha256"] == deck_id == digest(deck.encode()),
        "identity or schematic changed for " + tag,
    )
    k, _, grid = entry
    volts = integrity.traces(observation, columns, deck)
    floating = metric.reduce_trace(volts, corner, k, grid)
    text = simulator.unpack(observation["trace"])
    second, brackets = independent.decimal_read(text, corner, k, grid)
    require(second == floating, "crossing or direction mismatch " + tag)
    return {
        "input_sha256": deck_id,
        "log_sha256": record["log_sha256"],
        "printed_sha256": digest(text.encode("ascii")),
        "solver_messages": observation.get("solver_messages", []),
        "summary": second,
        "brackets_fs": brackets,
    }


def recover(receipt, mode, corner, fetch=False, payloads=None):
    checks = inventory(receipt, mode, corner)
    if payloads is None:
        payloads = archives.raw(receipt, STAGE, fetch)
    payloads = {k.removeprefix(integrity.PREFIX): b for k, b in payloads.items()}
    require({k: digest(b) for k, b in payloads.items()} == checks, "raw files changed")
    calibrate(payloads["pilot.json"])
    root = f"operands-{mode}-{corner}"
    entries = cases(mode, corner)
    request = json.loads(payloads[root + "-request.json"])
    request_check(request, mode, corner, entries)
    designs = live.setup(mode, corner, fetch)
    observations = {}
    for tag, entry in entries.items():
        data = analyze(
            tag,
            payloads[tag + ".json"],
            designs[entry],
            corner,
            entry,
            request["decks"][tag],
        )
        require(
            formatted(data["summary"]) == payloads[tag + "-timing.json"],
            "archived crossings differ",
        )
        observations[tag] = data
    item = dict(
        FLAGS,
        schema="sv-operands-replay-v1",
        mode=mode,
        corner=corner,
        receipt=receipt,
        request=request,
        observations=observations,
        comparison=json.loads(payloads[root + "-comparison.json"]),
    )
    check(item, mode, corner)
    return item


def compact_trace(data, entry, corner):
    k, _, grid = entry
    observed, brackets = data["summary"], data["brackets_fs"]
    require(
        data["solver_messages"] in ([], integrity.STEPS)
        and all(
            re.fullmatch("[0-9a-f]{64}", data[x])
            for x in ("log_sha256", "printed_sha256")
        )
        and type(observed["rows"]) is int
        and observed["rows"] >= independent.STOP_FS[corner] // independent.STEP_FS[grid]
        and observed["trigger_fs"] == 1000000
        and set(observed["endpoints"])
        == set(brackets)
        == set(map(str, independent.PINS)),
        "malformed voltage report",
    )
    for pin, summary in observed["endpoints"].items():
        t = summary["crossings_fs"]
        require(
            len(t) % 2
            and t == sorted(t)
            and len(brackets[pin]) == len(t)
            and summary["monotone_threshold"] is (len(t) == 1)
            and summary["last_delay_fs"] == t[-1] - observed["trigger_fs"]
            and len(summary["directions"]) == len(t),
            "crossing count or delay",
        )
        first = int(int(pin) % 32 < k)
        for j, (edge, (lo, hi), direction) in enumerate(
            zip(t, brackets[pin], summary["directions"], strict=True)
        ):
            require(
                all(type(x) is int for x in (edge, lo, hi, direction))
                and (first ^ (j % 2)) == direction
                and 1000000 < edge <= independent.STOP_FS[corner] + 1
                and lo <= edge <= hi
                and 0 < hi - lo <= independent.STEP_FS[grid] + 2,
                "bad crossing bracket or direction",
            )


def check(item, mode, corner):
    entries = cases(mode, corner)
    assignment(mode)
    require(
        item["mode"] == mode
        and item["corner"] == corner
        and item["schema"] == "sv-operands-replay-v1"
        and item["physical"] is item["approved"] is False
        and item["decision"] == "HOLD",
        "evidence identity",
    )
    checks = inventory(item["receipt"], mode, corner)
    request = item["request"]
    request_check(request, mode, corner, entries)
    root = f"operands-{mode}-{corner}"
    require(
        digest(formatted(request)) == checks[root + "-request.json"],
        "solver request altered",
    )
    data = item["observations"]
    require(set(data) == set(entries), "missing or duplicate waveform")
    times = {}
    for tag, entry in entries.items():
        observed = data[tag]
        compact_trace(observed, entry, corner)
        require(
            observed["input_sha256"] == request["decks"][tag]
            and digest(formatted(observed["summary"])) == checks[tag + "-timing.json"],
            "timing report drift",
        )
        times[entry] = observed["summary"]
    paired = independent.paired_read(mode, corner, times)
    require(
        paired == item["comparison"] == metric.compare(mode, corner, times)
        and digest(formatted(paired)) == checks[root + "-comparison.json"],
        "registered pair statistics",
    )


def path(mode, corner):
    require((mode, corner) in VIEWS, "unknown placement or corner")
    return RECORDS / f"{mode}-{corner}.json"


def admit(mode, corner, run, commit, fetch=False):
    target = path(mode, corner)
    require(not target.exists(), "refusing to replace an admitted record")
    receipt, files = archives.seal(run, commit, STAGE)
    item = recover(receipt, mode, corner, fetch, files)
    RECORDS.mkdir(exist_ok=True)
    with target.open("xb") as output:
        output.write(formatted(item))
    require(formatted(item) == target.read_bytes(), "local write differed")
    return item


def load(mode, corner, raw=False, fetch=False):
    require(not fetch or raw, "--fetch requires --raw")
    data = path(mode, corner).read_bytes()
    record = json.loads(data)
    check(record, mode, corner)
    require(data == formatted(record), "record serialization")
    if raw:
        replay = recover(record["receipt"], mode, corner, fetch)
        require(data == formatted(replay), "raw replay changed")
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=circuit.MODES)
    parser.add_argument("corner", choices=simulator.VIEWS)
    command = parser.add_mutually_exclusive_group()
    command.add_argument("--admit", nargs=2, metavar=("RUN", "ARCHIVE_COMMIT"))
    command.add_argument("--raw", action="store_true")
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    if args.admit:
        item = admit(args.mode, args.corner, *args.admit, args.fetch)
    else:
        item = load(args.mode, args.corner, args.raw, args.fetch)
    print(
        item["mode"],
        item["corner"],
        item["receipt"]["pin"]["run"],
        "raw" if args.raw or args.admit else "compact",
        digest(formatted(item)),
    )
    for result in item["comparison"]["rows"]:
        print(
            result["ones"],
            result["direct_minus_neural"]["fine"],
            [result["lanes"][str(t)] for t in result["selected"].values()],
        )


if __name__ == "__main__":
    main()
