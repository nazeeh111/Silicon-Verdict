"""Reconstruct all intended analog inputs before accepting an output waveform."""

import argparse
import json
import re
from decimal import Decimal

from manufacturing.records import digest, formatted, require

from . import circuit, predict
from . import simulate as run

IDENTITY = "576504bb2e5b3bec07386a0f925b567ea821fc23529c021d04e687b95edc8dfc"
REGISTRY = predict.HERE / "inputs.json"


def ports(deck, net):
    """Reconstruct the stimulus at the chip pins from piecewise-linear breakpoints."""
    reverse = {v: k for k, v in net.bindings.items()}
    result = {}
    for row in deck.splitlines():
        if not row.startswith("Vin"):
            continue
        _, pin, ground, pattern = row.split(maxsplit=3)
        key = reverse[pin]
        require(ground == "0" and key not in result, "bad stimulus pin")
        if pattern.startswith("PWL("):
            parts = pattern[4:-1].split()
            require(len(parts) % 2 == 0 and parts[0] == "0p", "piecewise drive")
            result[key] = [
                (Decimal(x.removesuffix("p")), Decimal(y))
                for x, y in zip(parts[::2], parts[1::2], strict=True)
            ]
        else:
            result[key] = [(Decimal(0), Decimal(pattern))]
    require(result.keys() == net.bindings.keys(), "missing drive")
    return result


def command(deck, net, case, corner, condition):
    supply = Decimal({"ff": "1.32", "tt": "1.20", "ss": "1.08"}[corner])
    p = Decimal(case["corner"][corner]["period_ps"])
    if condition in ("wide", "initial"):
        p = Decimal(8000)
    if condition == "shift":
        p -= 250
    a, b, x, y = case["stimulus"]
    rises = (3000, 13000, 23000, 33000, 43000, 53000, 63000, 73000, 73000 + p)
    codes = (0, 32, 64, 96, 128, 176, 176, 208, 208)
    values = (0, a, b, x, y, 0, 0, 0, 0)
    expected = {"ena": [1] * 9, "rst_n": [0] + [1] * 8}
    for i in range(8):
        for k, byteset in (("ui_in", values), ("uio_in", codes)):
            expected[f"{k}[{i}]"] = [(z >> i) & 1 for z in byteset]
    for port, points in ports(deck, net).items():
        last = points[0][1]
        starts = []
        half = []
        for left, right in zip(points[1::2], points[2::2], strict=True):
            require(
                right[0] - left[0] == 50
                and last == left[1]
                and {left[1], right[1]} == {0, supply},
                "slew or voltage",
            )
            m = (left[0] + right[0]) / 2
            if port == "clk":
                (starts if right[1] else half).append(m)
            last = right[1]
        if port == "clk":
            require(
                tuple(starts) == rises
                and [b - a for a, b in zip(starts, half, strict=True)]
                == [2500] * 7 + [p / 2, p / 2]
                and points[0][1] == points[-1][1] == 0,
                "wrong periods",
            )
        else:
            for t, bit in zip(rises, expected[port], strict=True):
                level = [v for ts, v in points if ts < t][-1]
                require(
                    level == supply * bit
                    and all(abs(ts - t) > 1000 for ts, _ in points[1:]),
                    "drive setup",
                )
    return p


def descriptor(net, case, arm, corner, condition):
    deck, meta = run.setup(net, case, arm, corner, condition)
    period = command(deck, net, case, corner, condition)
    (tran,) = re.findall(r"(?m)^tran (.*)$", deck)
    (save,) = re.findall(r"(?m)^save (.*)$", deck)
    (record,) = re.findall(r"(?m)^wrdata raw.dat (.*)$", deck)
    step = 4 if condition == "fine" else 8
    require(
        len(meta["columns"]) == len(set(save.split())) == 249
        and save == record
        and meta["step_ps"] == step
        and tran == f"{step}p {meta['stop_ps']}p 0 {step}p"
        and Decimal(meta["period_ps"]) == period
        and meta["stop_ps"] >= Decimal(79000) + period * Decimal("1.5")
        and deck.count(".nodeset ") == (122 if condition == "initial" else 0),
        "different integration",
    )
    require(
        len(meta["registers"]) == 122
        and len(meta["count"]) == 16
        and len(meta["references"]) == 2,
        "unexpected closure",
    )
    return {
        "deck": digest(deck.encode()),
        "model": digest(formatted(meta)),
        "period_ps": meta["period_ps"],
        "logical_state": digest(formatted(meta["registers"])),
        "columns": digest(formatted(meta["columns"])),
    }


def build(fetch=False):
    doc = predict.freeze()
    src = circuit.sources(doc, fetch)
    frames = {}
    for arm, trial in doc["trials"].items():
        net = circuit.create(src, trial)
        for corner in predict.VIEWS:
            for condition in run.CONDITIONS:
                frames[(arm, corner, condition)] = descriptor(
                    net, trial, arm, corner, condition
                )
            print("Verified", arm, corner, len(run.CONDITIONS), "decks", flush=True)
    require(
        len(frames) == len({q["deck"] for q in frames.values()}) == 30, "case collision"
    )
    return {
        "predictions": digest(predict.BASE.read_bytes()),
        "plan": predict.PLAN,
        "physical": False,
        "cases": {"/".join(k): v for k, v in frames.items()},
    }


def inputs():
    require(digest(REGISTRY.read_bytes()) == IDENTITY, "deck inventory changed")
    doc = json.loads(REGISTRY.read_bytes())
    require(
        doc["physical"] is False
        and doc["plan"] == predict.PLAN
        and doc["predictions"] == digest(predict.BASE.read_bytes())
        and set(doc["cases"])
        == {
            f"{a}/{c}/{w}"
            for a in predict.PERIODS
            for c in predict.VIEWS
            for w in run.CONDITIONS
        },
        "input frame",
    )
    return doc["cases"]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--write", action="store_true")
    a = p.parse_args()
    x = formatted(build(a.fetch))
    if a.write:
        with REGISTRY.open("xb") as stream:
            stream.write(x)
    require(x == REGISTRY.read_bytes(), "different input script")
    print(len(inputs()), "independently checked scripts", digest(x))
