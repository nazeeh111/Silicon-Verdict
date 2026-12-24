"""Validate raw retained-bit transients from pinned branches and their solver logs."""

import argparse
import json
import re

from asic.recurrence import archives
from manufacturing.records import digest, formatted, require

from .. import integrity, simulator
from . import circuit, evidence, retained

BASE = evidence.RECORDS / "retention"
SOURCE = "b896fe65664f741386414987ce3752866550d003"
ARCHIVES = {
    "carrytile-tt": [
        "51587843027",
        "9b2c31dda0e94a2507d866360112a946221aeae0",
        "12e1bd7e860de39dc627de63e397b9b95a49adca94ed62f2097b023b1696938b",
    ],
    "carryfliptile-tt": [
        "51587849693",
        "64d874d49e5b3ca47dee191c5e3cf4d4da885e1d",
        "5b8b1eb71f4998d4df25b9ada3f62cfd4c454ce1e9b5487354f62ae52c6c38e7",
    ],
    "carrytile-ff": [
        "51587858556",
        "181c73767c86985d6e9702a81495e81733422418",
        "6c55e7b39f6de0356e090bc25140b0f49b49701f1a45b7eb31ee8bab32971c80",
    ],
    "carryfliptile-ff": [
        "51587865794",
        "d39cfe0c7657b02eceb1b53c5542a2652f9a4690",
        "ae89c7d5f7c9daa643b9557962404db3891d137a085c9cd0cdb3d54e263476b0",
    ],
    "carrytile-ss": [
        "51587875016",
        "b03a05bbe35f89a2a6e9233a77a4a0f5cdca71ef",
        "2b7678b9ed1edf85a495c68a9206094048841fbc7168ae79a3532ffebafccb5f",
    ],
    "carryfliptile-ss": [
        "51587882168",
        "e3b8b66ffdc641d4f68f2e9d583c49d1ea092852",
        "871799bf36705b989ae206301537b15a28ec87fda6a0c60568b9e5a5bf1876aa",
    ],
}


# The archive manifest binds the voltages and timing tables. These additional
# hashes also bind the independently derived brackets and diagnostic labels
# during an offline check that cannot inspect the raw files.
PROJECTIONS = {
    "carrytile-tt": "3b804b0367998471dc46e2dee239e323f1a390093e695f644d4587709f0b9915",
    "carryfliptile-tt": "86bd3e7e6ad3a96f4622c1f3ef5fb15474f386a3d9a95f9bb2a8a41eae5f0f7b",
    "carrytile-ff": "09961bba16e0eea7f82777e55ae6d8db909609fb64fa5faa70dae918be8005b8",
    "carryfliptile-ff": "057a2927a9d9e8cec7fa7d6f4804dd931d085bfa72e4e4d78acf51571785b016",
    "carrytile-ss": "120d3fb6d8c9007052afed3ecd031bb4e42723d5c41c3c32aa9ea62ba0407448",
    "carryfliptile-ss": "ebeb86805801e6efac519600315ce3767806f040d77cec52b85b42d517fdcac3",
}


def verify_receipt(receipt, mode, corner):
    r = archives.check(receipt, retained.STAGE)
    checks = integrity.bind(receipt)
    run, commit, sha = ARCHIVES[mode + "-" + corner]
    require(
        r["head_sha"] == SOURCE
        and receipt["pin"]
        == {
            "run": run,
            "commit": commit,
            "manifest_sha256": sha,
        },
        "different retention evidence",
    )
    required = {"pilot.json", f"retention-{mode}-{corner}-request.json"}
    required.update(
        tag + ext
        for tag in retained.entries(mode, corner)
        for ext in (".json", "-timing.json", "-solver.json")
    )
    require(
        set(checks) == required and len(required) == 14, "incomplete four-trace study"
    )
    return checks


def verify_startup(data, blob):
    log = simulator.unpack(json.loads(blob)["log"])
    require(digest(log.encode("utf-8")) == data["log_sha256"], "unverified solver log")
    notices = simulator.startup(log)
    require(
        (notices or []) == data["solver_messages"]
        and log.count("SV_TRANSIENT_COMPLETE") == 1,
        "undisclosed solver diagnostic",
    )
    rows = re.findall(r"No. of Data Rows *: *([0-9]+)", log)
    require(rows == [str(data["summary"]["rows"])], "wrong output length")


def check(item, mode, corner):
    retained.eligibility()
    require(
        item["schema"] == "sv-retention-replay-1"
        and item["physical"] is item["approved"] is False
        and item["decision"] == "HOLD"
        and item["mode"] == mode
        and item["corner"] == corner,
        "wrong evidence type or circuit",
    )
    checks = verify_receipt(item["receipt"], mode, corner)
    tags = retained.entries(mode, corner)
    observations = item["observations"]
    require(set(observations) == set(tags), "case coverage")
    decks = {k: v["input_sha256"] for k, v in observations.items()}
    control = retained.request(mode, corner, decks)
    require(
        digest(formatted(control)) == checks[f"retention-{mode}-{corner}-request.json"],
        "different solver settings",
    )
    for tag, entry in tags.items():
        data = observations[tag]
        evidence.compact_trace(data, entry, corner)
        require(
            digest(formatted(data["summary"])) == checks[tag + "-timing.json"],
            "timing digest",
        )
    require(
        digest(formatted(item)) == PROJECTIONS[mode + "-" + corner],
        "different projected waveform or solver state",
    )


def recover(mode, corner, fetch=False):
    run, commit, sha = ARCHIVES[mode + "-" + corner]
    if fetch:
        from manufacturing.records import tree

        tree(commit, True)
    receipt, files = archives.seal(run, commit, retained.STAGE)
    checks = verify_receipt(receipt, mode, corner)
    payloads = {k.removeprefix(integrity.PREFIX): v for k, v in files.items()}
    require(
        {k: digest(v) for k, v in payloads.items()} == checks
        and receipt["pin"]["manifest_sha256"] == sha,
        "different raw data",
    )
    evidence.calibrate(payloads["pilot.json"])
    jobs = retained.prepare(mode, corner, fetch)
    decks = {tag: digest(deck.encode()) for tag, (deck, _, _) in jobs.items()}
    control = retained.request(mode, corner, decks)
    require(
        payloads[f"retention-{mode}-{corner}-request.json"] == formatted(control),
        "deck identity",
    )
    answers = {}
    for tag, entry in retained.entries(mode, corner).items():
        data = evidence.analyze(
            tag, payloads[tag + ".json"], jobs[tag], corner, entry, decks[tag]
        )
        require(
            formatted(data["summary"]) == payloads[tag + "-timing.json"],
            "rounding or direction mismatch",
        )
        verify_startup(data, payloads[tag + "-solver.json"])
        answers[tag] = data
    result = {
        "schema": "sv-retention-replay-1",
        **evidence.FLAGS,
        "mode": mode,
        "corner": corner,
        "receipt": receipt,
        "observations": answers,
    }
    check(result, mode, corner)
    return result


def load(mode, corner, *, admit=False, raw=False, fetch=False):
    require(
        (mode, corner) in evidence.VIEWS and (not fetch or raw or admit),
        "unknown condition",
    )
    path = BASE / f"{mode}-{corner}.json"
    if raw or admit:
        record = recover(mode, corner, fetch)
        if admit:
            BASE.mkdir(exist_ok=True)
            if not path.exists():
                with path.open("xb") as out:
                    out.write(formatted(record))
        require(path.read_bytes() == formatted(record), "different raw replay")
    data = path.read_bytes()
    record = json.loads(data)
    check(record, mode, corner)
    require(formatted(record) == data, "noncanonical comparison")
    return record


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group()
    group.add_argument("--raw", action="store_true")
    group.add_argument("--admit", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--mode", choices=circuit.MODES)
    p.add_argument("--corner", choices=circuit.PERIOD)
    x = p.parse_args()
    for mode, corner in evidence.VIEWS:
        if (x.mode and mode != x.mode) or (x.corner and corner != x.corner):
            continue
        rec = load(mode, corner, admit=x.admit, raw=x.raw, fetch=x.fetch)
        obs = rec["observations"]
        print(
            mode,
            corner,
            rec["receipt"]["pin"]["run"],
            sum(t["summary"]["rows"] for t in obs.values()),
            "fallback",
            sum(bool(t["solver_messages"]) for t in obs.values()),
            digest(formatted(rec)),
            flush=True,
        )
