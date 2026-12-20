"""Test the paired copy at identical operands and distinguish shared from private Q.

These are exploratory questions about a selected input class. The original
forecast still uses only the registered panel. Counts are exact over A,Q
under the same single-switch assumptions as the individual path screen.
"""

import argparse
import json
from pathlib import Path

from asic.recurrence import archives
from characterization.library import verify
from manufacturing.comparison import CORNERS
from manufacturing.records import formatted

from . import assess, delivery, timing, verify_support
from . import symbolic as sy
from .stage import digest, require

N = 1 << 32
MASK = N - 1
LOW = MASK >> 1


def command(a, sign, end_sign):
    require(
        type(a) is int and 0 <= a < N and sign in (0, 1) and end_sign in (0, 1),
        "bad rule",
    )
    return a ^ (LOW if sign == end_sign else MASK)


def evaluate(mode, corner, doc, net, traces):
    checks = verify_support.BASE / f"{mode}-{corner}-support.json"
    score = json.loads(checks.read_bytes())
    require(
        score["layout"] == mode
        and score["corner"] == corner
        and score["net_sha256"] == doc["net_sha256"]
        and score["summary"]
        == digest((assess.PANEL / f"{mode}-{corner}.rpt").read_bytes()),
        "wrong support",
    )
    out = {}
    for edge in timing.DIRECTIONS:
        d = sy.Space()
        lower = d.both(
            *(d.gate("^", a, b) for a, b in zip(d.a[:31], d.b[:31], strict=True))
        )
        enough = d.both(lower, d.neg(d.gate("^", d.a[31], d.b[31])))
        require(d.count(lower) == 2 * N and d.count(enough) == N, "operand population")
        roots = {}
        commands = []
        for view in timing.OBSERVATIONS:
            signals = net.evaluate(d, edge, view == "bypass")
            known = score["conditions"][view + "-" + edge]
            rows = []
            for group, indices in timing.groups()[:-1]:
                raw = timing.unpack(
                    traces["views"][view]["files"][f"{group}_{edge}.json"]
                )
                j = indices[-1]
                row = timing.rows(raw, doc["registers"])[j][2]
                root, _ = net.trace(d, row, j, edge, signals)
                for label, v in d.summarize(root).items():
                    require(v == known["rows"][j][label], "different per-path support")
                rows.append(root[-1])
                if view == "arithmetic":
                    end = int(sy.SENSE[row["source_path"][-1]["sv_transition"]])
                    q = command(0, sy.DIRECTION[edge], end)
                    commands.append(q)
                    require(
                        root[-1] == (enough if q == LOW else d.complement),
                        "incorrect policy class",
                    )
            joint = d.both(*rows)
            require(
                d.describe(joint) == known["joint"]["bit31"]["robust"],
                "different joined support",
            )
            roots[view] = rows
        common = d.both(*roots["arithmetic"])
        bypass = d.both(*roots["bypass"])
        paired = [
            d.both(a, b)
            for a, b in zip(roots["arithmetic"], roots["bypass"], strict=True)
        ]
        require(
            d.count(common) == (N if len(set(commands)) == 1 else 0),
            "simultaneous rule",
        )
        out[edge] = {
            "per_lane_xor": [f"{q:08x}" for q in commands],
            "broadcasts": sorted({f"{q:08x}" for q in commands}),
            "common_arithmetic": d.count(common),
            "all_arithmetic_and_all_bypass": d.count(d.both(common, bypass)),
            "per_lane_paired": [d.count(q) for q in paired],
            "bypass_excludes_exactly_all_top_changes": bypass == d.neg(lower),
            "all_bypass_on_either_class": d.count(d.both(bypass, lower)),
            "all_bypass_unrestricted": str(d.count(bypass)),
        }
        print(
            mode,
            corner,
            edge,
            "broadcasts",
            len(set(commands)),
            "paired",
            out[edge]["per_lane_paired"],
            flush=True,
        )
    return out


def run(fetch=False):
    verify(fetch)
    receipt = json.loads((assess.PANEL / (assess.JOB + ".json")).read_bytes())
    require(
        receipt["pin"]["commit"] == assess.ARCHIVE
        and receipt["pin"]["run"] == assess.RUN,
        "wrong timing archive",
    )
    data = archives.raw(receipt, assess.JOB, fetch)
    verify_support.inspect()
    observations = {}
    for mode in delivery.RUNS:
        doc, net, *_ = delivery.read(mode, fetch)
        graph = sy.Network(net)
        for c in CORNERS:
            name = f"{mode}-{c}"
            traces = json.loads(data[assess.PREFIX + name + ".json"])
            observations[name] = evaluate(mode, c, doc, graph, traces)
    return {
        "schema": "sv-carry-common-input-1",
        "physical": False,
        "approved": False,
        "prospective": False,
        "timing": assess.ARCHIVE,
        "support": verify_support.ARCHIVE,
        "settings": observations,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--out", type=Path)
    opts = cli.parse_args()
    result = formatted(run(opts.fetch))
    if opts.out:
        opts.out.parent.mkdir(exist_ok=True, parents=True)
        with opts.out.open("xb") as fd:
            fd.write(result)
    else:
        require(
            result == (delivery.RECORDS / "common.json").read_bytes(),
            "changed input result",
        )
    print("Verified 96 bit-31 pairs", digest(result))
