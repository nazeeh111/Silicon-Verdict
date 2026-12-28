"""Recover every paper row from the gate archive and exact integer records."""

import hashlib
import json
import zlib
from decimal import Decimal
from fractions import Fraction
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FOLDER = ROOT / "asic/carrytile/encoded"
DATA = FOLDER / "records"
PIN = "0b5a2cdcdefaf2091de4757a721ff2bd396f83d6"
NAME = "capture-visibility"
MODES = ("carrytile", "carryfliptile")
WIDTHS = (0, 8, 32)
LABELS = {"carrytile": "Direct", "carryfliptile": "Neural"}
ANCHORS = [
    "An ambiguous correct answer",
    "fixed operands",
    "The optimal allocation",
    "When an extra copy costs more",
    "to a timing table",
    "What was built",
    "at the two result registers",
    "Which controller answered?",
    "Consequences for a ranking",
    "Evidence and limitations",
]
REFS = {
    "touba": "https://users.ece.utexas.edu/~touba/research/vts96a.pdf",
    "cheng": "https://cecs.uci.edu/~papers/compendium94-03/papers/1994/dac94/pdffiles/23_4.pdf",
    "roy": "https://arxiv.org/abs/2205.07000v1",
    "pilato": "https://arxiv.org/abs/2612.09567",
    "bryant": "https://www.cs.cmu.edu/~bryant/pubdir/ieeetc86.pdf",
    "yosys": "https://yosyshq.readthedocs.io/projects/yosys/en/latest/using_yosys/synthesis/cell_libs.html",
    "ihp": "https://github.com/IHP-GmbH/IHP-Open-PDK",
    "zthree": "https://www.microsoft.com/en-us/research/publication/z3-an-efficient-smt-solver/",
    "icarus": "https://steveicarus.github.io/iverilog/usage/simulation.html",
}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def inputs():
    # Explicit file sets exclude drafts and unrelated runs in this shared checkout.
    names = [
        "asic/carrytile/bypass/records/directions/classes.csv",
        "characterization/cmos5l.json",
    ]
    studies = [
        "plan.md",
        "design.py",
        "visibility.py",
        "bounds.py",
        "mapping.py",
        "mapped_proof.py",
        "pins.py",
        "replay.py",
        "pins.sv",
        "transaction.py",
        "transaction.v",
        "allocation.py",
        "specific.py",
        "identity.py",
        "sensitivity.py",
    ]
    results = [
        "proof.json",
        "coverage.json",
        "sensitivity.json",
        "specific.json",
        "allocations.json",
        "identity/summary.json",
    ]
    for mode in MODES:
        for width in WIDTHS:
            key = f"{mode}-{width}"
            results.extend([key + ".json", key + ".v.z", "symbolic/" + key + ".json"])
            for phase in ("rtl", "mapped"):
                results.extend(
                    ["pins/" + key + "/" + phase + ext for ext in (".bin.z", ".json")]
                )
                results.append("identity/" + key + "-" + phase + ".bin")
    names += ["asic/carrytile/encoded/" + v for v in studies]
    names += ["asic/carrytile/encoded/records/" + v for v in results]
    require(len(names) == len(set(names)), "duplicate input path")
    return {name: sha((ROOT / name).read_bytes()) for name in names}


def identity():
    block = json.dumps(inputs(), sort_keys=True, separators=(",", ":")).encode("ascii")
    return sha(block)


def receipt(filename):
    body = json.loads((DATA / filename).read_bytes())
    require(
        body["decision"] == "HOLD" and body["physical"] is body["approved"] is False,
        "changed scope " + filename,
    )
    if "registration" in body:
        require(body["registration"] == PIN, "registration")
    return body


def readout(key, counts):
    # Do not rely on aggregate detection claims. Compare raw forward and
    # reverse scans, independently locating the differences after each force.
    answers = {}
    for phase, size in (("rtl", 108), ("mapped", 324)):
        name = "pins/" + key + "/" + phase
        doc = receipt(name + ".json")
        out = zlib.decompressobj()
        raw = out.decompress((DATA / (name + ".bin.z")).read_bytes(), size * 1816 + 1)
        require(
            out.eof
            and not out.unused_data
            and len(raw) == size * 1816 == doc["bytes"]
            and doc["shots"] == 1816
            and sha(raw) == doc["raw"],
            "trace " + key,
        )
        answers[phase] = raw
    visible = [[], [], [], []]
    for j in range(1816):
        shot = answers["mapped"][324 * j : 324 * (j + 1)]
        baseline = answers["rtl"][108 * j : 108 * (j + 1)]
        require(
            baseline == shot[:108] and baseline[26] == 241 and baseline[80] == 244,
            "F status",
        )
        for start in range(0, 324, 54):
            require(
                shot[start : start + 27] == shot[start + 27 : start + 54][::-1],
                "scan direction",
            )
        post = shot[54:81]
        observed = []
        for lane, start in enumerate((108, 216)):
            require(shot[start + 54 : start + 81] == post, "release")
            changed = int.from_bytes(
                shot[start : start + 27], "little"
            ) ^ int.from_bytes(post, "little")
            mask = 0xFFFFFFFF << (lane * 32)
            require(changed.bit_count() <= 1 and not changed & ~mask, "fault extent")
            observed.append(bool(changed))
        visible[j % 4].append(tuple(observed))
    for j in range(454):
        a, b, h, k = (s[j] for s in visible)
        require(
            a == b and h == k and all(x != y for x, y in zip(a, h, strict=True)),
            "control agreement",
        )
    pairs = [
        sum(all(t) for t in visible[0][i:j])
        for i, j in ((0, 256), (256, 322), (322, 388), (388, 454))
    ]
    require(
        pairs[0] == counts["reference_tt_visible"]
        and pairs[1:]
        == [counts["challenge_" + t + "_visible"] for t in ("ff", "tt", "ss")],
        "panel counts",
    )
    split = []
    for lo in (256, 322, 388):
        # Count only cases with a visible write in exactly one lane.
        singles = [
            i for i, pair in enumerate(visible[0][lo : lo + 66]) if sum(pair) == 1
        ]
        split.append(singles)
    require(
        split == ([[41]] * 3 if key == "carryfliptile-8" else [[], [], []]),
        "split pair",
    )
    return pairs, [sum(map(sum, x[:256])) for x in visible]


def percent(fraction, decimals=4):
    x = Fraction(fraction)
    return f"{100 * Decimal(x.numerator) / Decimal(x.denominator):.{decimals}f}"


def rows():
    budgets = receipt("allocations.json")
    optimum = receipt("specific.json")
    coverage = receipt("coverage.json")
    proof = receipt("proof.json")
    ids = receipt("identity/summary.json")
    sensitivity = receipt("sensitivity.json")
    require(
        sha((FOLDER.parent / "bypass/records/directions/classes.csv").read_bytes())
        == coverage["timing_targets"]
        == optimum["timing_targets"]
        == sensitivity["targets"],
        "targets",
    )
    out = {
        k: []
        for k in (
            "BudgetRows",
            "PrefixRows",
            "CostRows",
            "PanelRows",
            "SignatureRows",
            "SensitivityRows",
        )
    }
    for lane in range(1, 5):
        record = {
            r["width"]: r for r in budgets["near_threshold"] if r["lanes"] == lane
        }
        out["BudgetRows"].append(
            [
                str(lane),
                str(budgets["fixed_minimum"][str(lane)]),
                str(budgets["adaptive_minimum"][str(lane)]),
                *[percent(record[w]["fixed"]) + r"\%" for w in (7, 8)],
            ]
        )
    for item in optimum["prefix"]:
        if item["cost"] <= 21:
            out["PrefixRows"].append(
                [
                    str(item[k])
                    for k in (
                        "cost",
                        "tested",
                        "lowest_prefix_failure",
                        "prefix_feasible",
                    )
                ]
            )
    require(len(optimum["optimal"]) == 1 and optimum["minimum"] == 21, "fitted masks")
    solution = optimum["optimal"][0]
    require(
        solution["masks"] == ["00000017", "00000079", "00000037", "0000007f"]
        and solution["all_fixed_lower_bound"] == "1463/2048",
        "solution identity",
    )
    primary = []
    for m, w in product(MODES, WIDTHS):
        label = LABELS[m]
        key = m + "-" + str(w)
        item = receipt(key + ".json")
        area = Decimal(item["area_um2"])
        base = Decimal(receipt(m + "-0.json")["area_um2"])
        delta = 100 * (area / base - 1)
        require(
            (w == 32) == (delta > 3) and sum(item["by_cell"].values()) == item["cells"],
            "cost",
        )
        raw = (DATA / (key + ".json")).read_bytes()
        gate = proof["rows"][key]
        require(
            sha(raw) == gate["map_receipt"]
            and len(gate["proof"]["counterexamples"]) == 10,
            "gate correspondence",
        )
        require(
            sha(zlib.decompress((DATA / (key + ".v.z")).read_bytes())) == item["net"],
            "netlist",
        )
        symbolic = receipt("symbolic/" + key + ".json")["proof"]
        require(
            symbolic["edges"] == 20
            and symbolic["wrong_final_byte"] == "unsat"
            and symbolic["source"] == item["source"],
            "bounded circuit",
        )
        sample = coverage["panels"][key]
        cells = f"{item['cells']:,}"
        change = r"base" if w == 0 else f"{delta:+.3f}" + r"\%"
        out["CostRows"].append(
            [
                label,
                str(w),
                cells,
                f"{area:,.2f}",
                change,
                percent(sample["exact"]["tt"]["fraction"]) + r"\%",
            ]
        )
        counts = sample["programs"]
        pairs, lanes = readout(key, counts)
        require(pairs[1:] == [pairs[1]] * 3, "corner-specific counts")
        if w == 8:
            primary.append(lanes)
        out["PanelRows"].append(
            [
                label,
                str(w),
                str(pairs[0]),
                str(pairs[1]),
                str(counts["reference_tt_different_raw"]),
            ]
        )
        signature = ids["responses"]["1"][key].upper()
        for phase in ("mapped", "rtl"):
            raw = (DATA / "identity" / (key + "-" + phase + ".bin")).read_bytes()
            require(
                sha(raw) == ids["rows"][key]["samples"][phase]
                and raw[54:62][::-1].hex().upper() == signature,
                "diagnostic",
            )
        out["SignatureRows"].append(
            [
                label,
                str(w),
                r"\code{" + signature[8:] + "}",
                r"\code{" + signature[:8] + "}",
            ]
        )
    require(primary == [[510, 510, 2, 2]] * 2, "injected visibility")
    for group, name in (("all", "All"), ("earlier_support", "Earlier")):
        for w in WIDTHS:
            row = sensitivity["panels"][f"carrytile/tt/{w}/{group}"]["both_orders"]
            times = [
                f"{float(Fraction(row[k]) / 1000):.3f}"
                for k in ("visible_mean_fs", "cap_lower_fs", "cap_upper_fs")
            ]
            out["SensitivityRows"].append(
                [
                    name,
                    str(w),
                    percent(Fraction(int(row["visible"]), int(row["total"])), 3)
                    + r"\%",
                    *["$" + s + "$" for s in times],
                ]
            )
    scalars = {
        "RecordID": identity()[:16],
        "AllocationCount": f"{budgets['checked_ordered_allocations']:,}",
        "ForcedCount": str(optimum["necessary_positions"]),
        "SpecialCoverage": percent(
            min(map(Fraction, solution["conditional_coverage"].values()))
        ),
        "ShotsPerMap": "1,816",
        "FaultsPerMap": "3,632",
        "VisiblePins": str(primary[0][0]),
        "HeldPins": str(primary[0][2]),
    }
    return out, scalars


def generate():
    data, values = rows()
    for name, table in data.items():
        values[name] = "\n" + "\n".join(" & ".join(row) + r"\\" for row in table)
    return "".join(
        "\\newcommand{\\" + key + "}{" + value + "}\n" for key, value in values.items()
    ).encode("ascii")
