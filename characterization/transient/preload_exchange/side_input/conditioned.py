"""Two-stage, vector-conditioned delay baseline for the registered bit-29 comparison.

Parse only the pinned IHP library grammar. No SPICE delays enter the lookup.
"""

import argparse
import re
from bisect import bisect_right
from decimal import Decimal as D
from itertools import pairwise

from characterization.library import verify
from manufacturing.records import digest, require

from ... import reduce as rc
from .. import circuit

FIRST = "sg13cmos5l_a221oi_1"
NEXT = "sg13cmos5l_nor2_1"
DFF = "sg13cmos5l_dfrbpq_1"
SLEW = D("0.0966")
NS = 10**6
CONDS = {0: "(!A1 * !A2 * B2 * !C1)", 1: "(A1 * !A2 * B2 * !C1)"}


def axis(v, q):
    require(
        len(v) > 1
        and all(x.is_finite() for x in v)
        and all(a < b for a, b in pairwise(v)),
        "malformed grid",
    )
    if not v[0] <= q <= v[-1]:
        return None
    j = min(len(v) - 2, bisect_right(v, q) - 1)
    return j, (q - v[j]) / (v[j + 1] - v[j])


def interpolate(x, y, z, t, c):
    require(
        len(z) == len(x)
        and all(len(row) == len(y) and all(v.is_finite() for v in row) for row in z),
        "table dimensions",
    )
    tx, cy = axis(x, t), axis(y, c)
    if tx is None or cy is None:
        return None
    i, f = tx
    j, g = cy
    left, right = [(1 - g) * row[j] + g * row[j + 1] for row in z[i : i + 2]]
    return (1 - f) * left + f * right


def decode(data):
    def vector(s):
        return [D(x.strip()) for x in s.split(",")]

    ix = re.findall(r'index_[12] \("([^"]+)"\);', data)
    require(
        len(ix) == 2 and data.index("index_1") < data.index("index_2"), "explicit axes"
    )
    x, y = map(vector, ix)
    z = [vector(v) for v in re.findall(r'"([^"]+)"', data.split("values (")[-1])]
    require(len(x) == len(y) == 7 and x[1] == SLEW, "different library axes")
    return x, y, z


def arc(corner, model, source, cond, quantity):
    pin = rc.cells(corner)[model]["Y"]
    require(
        rc.prop(pin, "function")
        == {FIRST: "!((A1*A2)+(B1*B2)+C1)", NEXT: "!(A+B)"}[model],
        "logic",
    )
    # The generic block reader maps by name and would collapse multiple
    # timing () blocks. Keep every instance before filtering on the state.
    hits = {}
    for item in re.findall(
        r"^      timing \(\) \{\n(.*?)^      \}", pin, re.MULTILINE | re.DOTALL
    ):
        if rc.prop(item, "related_pin") != source:
            continue
        require(
            rc.prop(item, "timing_sense") == "negative_unate"
            and rc.prop(item, "timing_type") == "combinational",
            "unknown polarity",
        )
        key = (
            rc.prop(item, "when")
            if re.search(r"^ +when :", item, re.MULTILINE)
            else None
        )
        require(key not in hits, "ambiguous condition")
        hits[key] = item
    expect = (
        {None, *CONDS.values(), "(!A1 * A2 * B2 * !C1)"} if model == FIRST else {None}
    )
    require(set(hits) == expect and cond in hits, "unknown pin states")
    tables = rc.blocks(hits[cond], quantity, 8)
    require(list(tables) == ["TIMING_DELAY_7x7ds1"], "unexpected template")
    return decode(tables["TIMING_DELAY_7x7ds1"])


def capacitance(cut, corner, net, inst, port, model):
    _, shunt, pins = cut.nets[net]
    inputs = [p[1:] for p in pins if p[3] == "I"]
    require(inputs == [(inst, port, "I", model)], "single receiver assumption")
    ground = sum(D(v) for _, v in shunt)
    coupling = sum(
        D(v)
        for a, b, v in cut.coupling
        if (cut.owner[a] == net) != (cut.owner[b] == net)
    )
    receiver = rc.load(corner, model, port)
    require(min(ground, coupling, receiver) > 0, "missing load component")
    return {
        "ground": str(ground),
        "coupling": str(coupling),
        "receiver": str(receiver),
        "total": str(ground + coupling + receiver),
    }


def lookup(cut, corner):
    file = rc.library(corner)
    text = file.read_text()
    require(
        'time_unit : "1ns";' in text
        and "capacitive_load_unit (1,pf);" in text
        and "lu_table_template (TIMING_DELAY_7x7ds1) {\n    variable_1 : input_net_transition;\n    variable_2 : total_output_net_capacitance;"
        in text,
        "table units",
    )
    for sense in ("rise", "fall"):
        for name, value in (
            ("input_threshold", 50),
            ("output_threshold", 50),
            ("slew_lower_threshold", 20),
            ("slew_upper_threshold", 80),
        ):
            require(D(rc.prop(text, f"{name}_pct_{sense}")) == value, "threshold")
    cy = capacitance(cut, corner, "_1045_", "_1895_", "B", NEXT)
    cd = capacitance(cut, corner, "_0099_", "_2403_", "D", DFF)
    result = {
        "liberty": digest(file.read_bytes()),
        "load_pf": {"Y": cy, "D": cd},
        "slew_fs": int(SLEW * NS),
        "stages_fs": {},
    }
    totals = []
    for level, cond in CONDS.items():
        dy, sy = [
            interpolate(*arc(corner, FIRST, "B1", cond, kind), SLEW, D(cy["total"]))
            for kind in ("cell_fall", "fall_transition")
        ]
        dd = (
            interpolate(*arc(corner, NEXT, "B", None, "cell_rise"), sy, D(cd["total"]))
            if sy is not None
            else None
        )
        total = dy + dd if dy is not None and dd is not None else None
        result["stages_fs"][str(level)] = {
            k: None if v is None else str((v * NS).quantize(D("0.0001")))
            for k, v in {
                "first": dy,
                "transition": sy,
                "second": dd,
                "total": total,
            }.items()
        }
        totals.append(total)
    low, high = totals
    result["difference_fs"] = (
        None if low is None or high is None else round((low - high) * NS)
    )
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true")
    args = p.parse_args()
    verify(args.fetch)
    cut = circuit.Cut("carryfliptile", circuit.files("carryfliptile", args.fetch))
    for c in ("tt", "ff", "ss"):
        print(c, lookup(cut, c), flush=True)
