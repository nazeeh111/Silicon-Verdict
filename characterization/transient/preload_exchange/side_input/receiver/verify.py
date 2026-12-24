"""Rebuild the waveform study from compact records or the complete voltage archive."""

import argparse
import json
import re
from fractions import Fraction as F

from asic.recurrence import archives
from manufacturing.records import digest, formatted, require, tree

from .... import integrity, simulator
from ... import evidence
from . import effects, exact, record
from . import experiment as ex

SOURCE = "d579386bcdf4a89b8aa1cc84b34f0915c6b82f44"
RAW = ex.HOME / "timing.json"
RESULT = ex.HOME / "effects.json"
PIN = "df7bd73bba2de76c6f06267615840a3e27f8b1de36fc76d00634ef0f26977802"
FLAGS = ("input_sha256", "printed_sha256", "log_sha256")


def control():
    buf = ex.OUT.read_bytes()
    params = json.loads(buf)
    require(
        digest(buf) == record.INPUTS
        and formatted(params) == buf
        and digest((ex.HOME / "plan.md").read_bytes()) == params["plan"] == ex.PLAN
        and params["revision"] == ex.REGISTERED
        and params["pilot"] == integrity.PILOT,
        "unregistered receiver study",
    )
    return params


def inventory(receipt, params):
    meta = archives.check(receipt, ex.STAGE)
    hashes = integrity.bind(receipt)
    wanted = {"pilot.json", "receiver-request.json", "receiver-summary.json"} | {
        k + ".json" for k in params["decks"]
    }
    require(
        meta["head_sha"] == SOURCE
        and set(hashes) == wanted
        and len(wanted) == 123
        and hashes["receiver-request.json"] == record.INPUTS,
        "unexpected receiver archive",
    )
    return hashes


def validate(item, params):
    require(
        item["schema"] == "sv-wave-replay-1"
        and item["physical"] is item["approved"] is False
        and item["decision"] == "HOLD",
        "evidence class",
    )
    hashes = inventory(item["receipt"], params)
    exact.validate(item["actual"], params)
    obs = item["observations"]
    info = item["intervals"]
    require(set(obs) == set(info) == set(params["decks"]), "incomplete waveforms")
    summary = {"observations": obs, "failures": [], **evidence.FLAGS}
    require(
        digest(formatted(summary)) == hashes["receiver-summary.json"], "timing digest"
    )
    for tag, row in obs.items():
        exact.check(info[tag], row["input_fs"], row["output_fs"])
        lo, hi = row["delay_interval_fs"]
        a, b = row["input_samples_fs"]
        c, d = row["output_samples_fs"]
        delay = F(info[tag]["interval_fs"])
        step = int(1000 * F(ex.SETTINGS[tag.split("-")[-1]][0]))
        require(
            row["input_sha256"] == params["decks"][tag]
            and all(re.fullmatch("[a-f0-9]{64}", row[k]) for k in FLAGS)
            and [lo, hi] == [c - b, d - a]
            and a <= F(info[tag]["launch_fs"]) <= b
            and c <= F(info[tag]["response_fs"]) <= d
            and 0 < b - a <= step + 2
            and 0 < d - c <= step + 2
            and lo <= delay <= hi
            and round(delay) == row["delay_fs"]
            and abs(row["slew_fs"] - row["wanted_slew_fs"]) <= 2 * step + 1
            and row["rows"] >= ex.STOP // step
            and type(row["fallback"]) is bool,
            "unverified timing " + tag,
        )
    require(digest(formatted(item)) == PIN, "different interpolated crossings")


def recover(receipt, fetch=False, files=None):
    params = control()
    known = inventory(receipt, params)
    if files is None:
        files = archives.raw(receipt, ex.STAGE, fetch)
    blobs = {k.removeprefix(integrity.PREFIX): v for k, v in files.items()}
    require({k: digest(v) for k, v in blobs.items()} == known, "incomplete payload")
    evidence.calibrate(blobs["pilot.json"])
    jobs, rebuilt = ex.prepare(fetch)
    require(
        formatted(rebuilt) == formatted(params) == blobs["receiver-request.json"],
        "different reconstructed netlists",
    )
    actual = exact.targets(fetch)
    obs = {}
    intervals = {}
    for tag, job in jobs.items():
        buf = blobs[tag + ".json"]
        doc = json.loads(buf)
        require(formatted(doc) == buf, "waveform encoding")
        obs[tag] = row = record.analyze(tag, job, params, doc)
        signal = simulator.unpack(doc["observation"]["trace"])
        voltage = simulator.VIEWS[params["cases"][job[1][0]]["view"]][0]
        intervals[tag] = exact.read(
            signal, voltage, 1, 2, row["input_samples_fs"], row["output_samples_fs"]
        )
    item = {
        "schema": "sv-wave-replay-1",
        **evidence.FLAGS,
        "receipt": receipt,
        "actual": actual,
        "observations": obs,
        "intervals": intervals,
    }
    validate(item, params)
    return item


def score(item, params):
    validate(item, params)
    response = effects.evaluate(params, item["actual"], item["intervals"])
    response["timing_sha256"] = digest(formatted(item))
    return response


def check(raw=False, fetch=False):
    require(not fetch or raw, "use --raw with --fetch")
    buf = RAW.read_bytes()
    doc = json.loads(buf)
    require(digest(buf) == PIN and formatted(doc) == buf, "different retained records")
    if raw:
        require(
            formatted(recover(doc["receipt"], fetch)) == buf,
            "different reconstructed data",
        )
    result = score(doc, control())
    require(formatted(result) == RESULT.read_bytes(), "score mismatch")
    return doc, result


def admit(run, commit, fetch=False):
    require(not RAW.exists() and not RESULT.exists(), "will not overwrite any study")
    if fetch:
        tree(commit, True)
    receipt, files = archives.seal(run, commit, ex.STAGE)
    parsed = recover(receipt, fetch, files)
    result = score(parsed, control())
    for name, doc in [(RAW, parsed), (RESULT, result)]:
        with name.open("xb") as out:
            out.write(formatted(doc))
    print("timing", digest(formatted(parsed)))
    return parsed, result


def display(data, result):
    rows = data["observations"]
    print(
        "Transistor simulations",
        len(rows),
        "time rows",
        sum(r["rows"] for r in rows.values()),
        "DC fallbacks",
        sum(r["fallback"] for r in rows.values()),
    )
    print(
        "Fine grid in fs. Target, ramp, replay, shape term, slew term and interaction"
    )
    for k, row in result["pairs"].items():
        fine = row["half"]["contrasts_fs"]
        print(
            k,
            *[
                f"{float(F(n)):.3f}"
                for n in [
                    row["target_fs"],
                    *(
                        fine[x]
                        for x in ("ramps", "replay", "shape", "slew", "interaction")
                    ),
                ]
            ],
        )
    for grid, stat in result["summary"].items():
        print(
            grid,
            "mean absolute error in fs",
            {k: round(float(F(v)), 4) for k, v in stat["mae_fs"].items()},
            "coverage",
            stat["coverage"],
        )
    decision = result["decision_rule"]
    print(
        decision["winner"],
        {k: round(float(F(v)), 4) for k, v in decision.items() if k != "winner"},
    )
    print("One isolated receiving cell. HOLD", digest(formatted(result)))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    opts = cli.add_mutually_exclusive_group()
    opts.add_argument("--raw", action="store_true")
    opts.add_argument("--admit", nargs=2, help=argparse.SUPPRESS)
    args = cli.parse_args()
    if args.admit:
        display(*admit(*args.admit, args.fetch))
    else:
        display(*check(args.raw, args.fetch))
