"""Build the self-contained clock transfer viewer from authenticated records."""

import argparse
import json
from fractions import Fraction as Q
from pathlib import Path

from characterization.sampling import audit, display, phase, signals
from characterization.transport import decks as d
from characterization.transport import verify
from firmware import fourway
from manufacturing.records import digest, formatted, require

ROOT = Path(__file__).resolve().parents[2]
FILE = ROOT / "docs/clock/measure.js"
PIN = "de4e986512ea19e66021d4db66544ce73d45a2347cab6ba24e5f19106be4ff6b"


def evidence(mode, trial, level):
    point = signals.path(mode, trial, level)
    source = json.loads(point.read_bytes())
    records = json.loads(display.path(mode, trial, level).read_bytes())
    for quality, block in records.items():
        require(
            source["records"][quality]["slice"] == block["source"],
            "plot came from a different observation",
        )
        data = block["points"]
        require(
            len(data) >= 10
            and all(len(row) == 3 and all(type(v) is int for v in row) for row in data),
            "display data",
        )
    return records


def sample_at(signal, rate, target, shift):
    h = Q(1000, rate)
    result = phase.bracket(signal, h, Q(shift, rate))
    if isinstance(result, str):
        return [result]
    low, high = result
    return [
        "inside" if phase.distance(result, target)[1] <= phase.TOLERANCE else "outside",
        str(low),
        str(high),
    ]


def channel_data(signal, target):
    rates = {}
    for n in phase.RATES:
        row = phase.analyze(signal, n, target)
        rates[str(n)] = {
            "admitted": row["all_valid"],
            "inside": row["all_inside"],
            "fraction": str(row["mass"].get("inside", "0")),
            "ambiguous": str(row["mass"].get("ambiguous", "0")),
            "knots": row["knots"],
            "samples": {
                str(offset): sample_at(signal, n, target, offset)
                for offset in (0, 125, 500, 625, 999)
            },
        }
    return {"wave": signal.record(), "rates": rates, "target": target}


def payload():
    # Audit linked data before using it. The archive, command and transfer
    # witnesses are checked separately by the raw replay workflow.
    prior = verify.recorded()
    book = d.read()
    require(digest(audit.FILE.read_bytes()) == audit.PIN, "wrong metrology study")
    method = json.loads(audit.FILE.read_bytes())["voltage_models"]["binary64"]
    require(method["transport_inventory"] == verify.PIN, "transfer index mismatch")
    records = {}
    for mode in d.PROGRAMS:
        for trial in d.TRIALS:
            for level in d.POINTS:
                name = f"{mode}/{trial}/{level}"
                choice = prior[mode][trial][level]
                require(
                    choice["valid"]
                    and not choice["unknown"]
                    and not any(
                        info["errors"] for info in choice["attribution"].values()
                    )
                    and (level != "d" or choice["all_correct"]),
                    "unqualified result",
                )
                shape = evidence(mode, trial, level)
                mv = signals.path(mode, trial, level, signals.ROOT / "binary64")
                require(
                    digest(mv.read_bytes()) == method["inputs"][name], "crossing file"
                )
                wave = json.loads(mv.read_bytes())
                nominal = book["forecast"]["commands_ps"][level]
                obs = {}
                for setting in d.SETTINGS:
                    block = wave["records"][setting]
                    require(
                        shape[setting]["source"] == block["slice"], "time series hash"
                    )
                    data = {}
                    for k, info in block["channels"].items():
                        require("signal" in info, "inadmissible shape")
                        data[k] = channel_data(
                            phase.Signal.restore(info["signal"]),
                            signals.target(k, level, nominal),
                        )
                    obs[setting] = {
                        **data,
                        "raw": block["waveform"],
                        "count": block["rows"],
                        "plot": shape[setting]["points"],
                    }
                records[name] = {
                    "command": nominal,
                    "target": choice["expected"]["bytes"][0],
                    "bytes": choice["readback"]["bytes"],
                    "pin": choice["periods_fs"],
                    "run": choice["run"],
                    "archive": choice["sha"],
                    "samples": obs,
                }
    require(len(records) == 16, "record inventory")
    return {
        "simulation": True,
        "device": False,
        "plan": phase.PLAN,
        "transfer": verify.PIN,
        "sampling": audit.PIN,
        "forecast": book["forecast"]["bit"],
        "reference": book["forecast"]["direct"],
        "commands": book["forecast"]["commands_ps"],
        "positions": fourway.POSITIONS,
        "inputs": d.TRIALS,
        "records": records,
        "rates": phase.RATES,
        "rendering_mV": display.ERROR / 1000,
    }


def run(record=False):
    data = payload()
    require(
        digest(formatted(data)) == PIN or (record and PIN is None),
        "untrusted clock book",
    )
    encoded = (
        "globalThis.ClockEvidence = "
        + json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":"))
        + ";\n"
    )
    if record:
        require(PIN is None, "existing freeze")
        FILE.parent.mkdir(parents=True, exist_ok=True)
        with FILE.open("xb") as f:
            f.write(encoded.encode())
    require(FILE.read_bytes() == encoded.encode(), "different explorer data")
    print("CLOCK_BOOK", digest(formatted(data)), len(encoded), "bytes")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    run(cli.parse_args().record)
