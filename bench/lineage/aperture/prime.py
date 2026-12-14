"""The single preparation-edge repair. Compare the complete input before solving."""

import argparse
import json
import re
from decimal import Decimal

from manufacturing import monitor
from manufacturing.records import TOP, digest, formatted, require

from ..period import backwards, replay
from ..pulses import delay
from . import circuit, decks, predict
from . import simulate as run

PLAN = "dd5c9bd1afdc553be6f5cbddebc4354e326d26c9e4d10f46b4b4edd744659f7a"
EXTRA = "92ad8ab9bbdee957ce4af41646e45d86f2fb89e6cb6dba1f7d5b09e7e378da28"
REGISTRY = predict.HERE / "primed.json"
IDENTITY = "fc3b295058f72ec4765a422ef4a1d6a73d4db78136bc784325a8e32eb4b4e510"
STAGE = "transient-prime"


def program():
    require(
        digest((predict.HERE / "prime.md").read_bytes()) == PLAN
        and digest((predict.HERE / "continuity.md").read_bytes()) == EXTRA,
        "changed control protocol",
    )
    return predict.freeze()


def retime(deck, reverse=False):
    # The final prime begins at 63 ns. Only its falling ramp moves.
    left, right = (65475, 65525) if not reverse else (63975, 64025)
    shift = 1500 if reverse else -1500
    pattern = rf" {left}p ([0-9.]+) {right}p 0 "
    changed, n = re.subn(pattern, rf" {left + shift}p \g<1> {right + shift}p 0 ", deck)
    require(n == 1, "cannot identify final preparation pulse")
    return changed


def shape(points, p, original):
    """Read exact clock crossing times from the PWL points, without the generator."""
    require(len(points) == 37 and points[0] == (0, 0), "missing control edges")
    on = points[2][1]
    require(on > 0, "expected clock high")
    rising = []
    falling = []
    for (a, x), (b, y) in zip(points[1::2], points[2::2], strict=True):
        require(b - a == 50 and {x, y} == {0, on}, "invalid edge or voltage")
        (rising if y > x else falling).append((a + b) / 2)
    require(
        rising == [3000, 13000, 23000, 33000, 43000, 53000, 63000, 73000, 73000 + p],
        "unexpected clock rises",
    )
    require(
        falling
        == [
            5500,
            15500,
            25500,
            35500,
            45500,
            55500,
            65500 if original else 64000,
            73000 + p / 2,
            73000 + p * 3 / 2,
        ],
        "unexpected clock falls",
    )
    earlier = [val for t, val in points if t < 65000]
    require(
        earlier
        and earlier[-1] == (on if original else 0)
        and all(abs(t - 65000) > 8 for t, _ in points),
        "incorrect last command clock",
    )
    return {
        "initial_level": int(bool(earlier[-1])),
        "rises": sum(t > 65000 for t in rising),
        "falls": sum(t > 65000 for t in falling),
    }


def renew(deck, model, net, case, arm, corner, condition):
    reference = decks.inputs()[f"{arm}/{corner}/{condition}"]
    require(
        digest(deck.encode()) == reference["deck"]
        and digest(formatted(model)) == reference["model"],
        "original source changed",
    )
    p = decks.command(deck, net, case, corner, condition)
    require(p == Decimal(reference["period_ps"]), "shifted target")
    new = retime(deck)
    before, after = (decks.ports(v, net) for v in (deck, new))
    a = shape(before.pop("clk"), p, True)
    b = shape(after.pop("clk"), p, False)
    require(
        a == {"initial_level": 1, "rises": 2, "falls": 3}
        and b == {"initial_level": 0, "rises": 2, "falls": 2},
        "bad trigger",
    )
    require(
        retime(new, True) == deck
        and before == after
        and model["stop_ps"] - p - 73000 >= 5000,
        "not the registered change",
    )
    changed = dict(
        model, prime=PLAN, preparation_high_ps=1000, original_deck=reference["deck"]
    )
    return new, changed


def construct(deck, model, net, case, arm, corner, condition):
    changed, meta = renew(deck, model, net, case, arm, corner, condition)
    record = inputs()[f"{arm}/{corner}/{condition}"]
    require(
        record["deck"] == digest(changed.encode())
        and record["model"] == digest(formatted(meta)),
        "unfrozen deck",
    )
    return changed, meta


def clock_limits(fetch, layout="later"):
    raw = monitor.inspect(layout, fetch)[1]
    net = backwards.design(raw["submission/" + TOP + ".v"])
    combined = {}
    for c, h in replay.lock()[0][layout]["sdf_sha256"].items():
        (table,) = [
            v for key, v in raw.items() if key.endswith(".sdf") and digest(v) == h
        ]
        db = delay.View(table, net)
        combined[c] = {
            "worst_fall_ps": max(max(db.clock(n, 1)) for n in db.storage),
            "period_floor_fs": db.widths()["worst"]["period_fs"],
            "pulse_width_ps": {
                wire: [max(db.width[ff, i]) for i in (0, 1)]
                for wire, (_, ff, q, _) in net.items()
                if q == "Q"
            },
        }
        if layout != "later":
            require(layout == "calibration", "unexpected vehicle")
            continue
        worst = combined[c]["worst_fall_ps"]
        require(
            worst == {"ff": 254, "tt": 356, "ss": 534}[c]
            and combined[c]["period_floor_fs"]
            == {"ff": 218000, "tt": 338000, "ss": 538000}[c],
            "other preparation clock",
        )
    return combined


def build(fetch=False):
    trial = program()
    sources = circuit.sources(trial, fetch)
    data = {}
    for arm, case in trial["trials"].items():
        net = circuit.create(sources, case)
        for c in predict.VIEWS:
            for s in run.CONDITIONS:
                deck, meta = run.setup(net, case, arm, c, s)
                new, changed = renew(deck, meta, net, case, arm, c, s)
                k = f"{arm}/{c}/{s}"
                data[k] = {
                    **decks.inputs()[k],
                    "deck": digest(new.encode()),
                    "model": digest(formatted(changed)),
                }
            print(
                arm,
                c,
                "verified every old and new clock against exact commands",
                flush=True,
            )
    require(len(data) == len({r["deck"] for r in data.values()}) == 30, "inventory")
    return {
        "plan": PLAN,
        "additional": EXTRA,
        "original": decks.IDENTITY,
        "predictions": digest(predict.BASE.read_bytes()),
        "physical": False,
        "cases": data,
        "limits": clock_limits(False),
    }


def document():
    raw = REGISTRY.read_bytes()
    require(digest(raw) == IDENTITY, "changed pulse tests")
    d = json.loads(raw)
    require(
        d["physical"] is False
        and d["plan"] == PLAN
        and d["additional"] == EXTRA
        and d["original"] == decks.IDENTITY
        and d["predictions"] == digest(predict.BASE.read_bytes())
        and set(d["cases"]) == set(decks.inputs()),
        "inconsistent revised panel",
    )
    return d


def inputs():
    return document()["cases"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--run", nargs=2, metavar=("CORNER", "CONDITION"))
    args = parser.parse_args()
    if args.run:
        corner, condition = args.run
        program()
        require(
            corner in predict.VIEWS and condition in run.CONDITIONS, "wrong iteration"
        )
        run.run(corner, condition, args.fetch, transform=construct)
    else:
        payload = formatted(build(args.fetch))
        if args.write:
            with REGISTRY.open("xb") as f:
                f.write(payload)
        require(REGISTRY.read_bytes() == payload, "different inputs")
        print(len(payload), digest(payload))
