"""Generate the methods supplement's quantitative claims from public records."""

import csv
import hashlib
import json
import subprocess
import sys
import zlib
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NAME = "joint-observation"
PIN = "2a2de832769d422a298acf80f85e83e1213ae435"
BASE = "bench/carrytile/complement/"
FOLDER = ROOT / BASE / "records"
NAMES = ("original", "six", "eight", "universal")
INPUTS = [
    BASE + s
    for s in (
        "records/maxima.csv.z",
        "records/simultaneous.json",
        "records/simultaneous_bus.json",
        "records/simultaneous_logic.json",
        "records/simultaneous/pins.json",
        "records/simultaneous/icarus.json",
        "simultaneous.py",
        "verify_simultaneous.py",
        "simultaneous_packed.py",
        "event_simultaneous.py",
        "simultaneous.sv",
        "check_event.py",
        "read_simultaneous.py",
        "simultaneous_bus.py",
        "balanced.py",
        "test_balanced.py",
        "balanced.md",
        "margin.py",
        "verify_margin.py",
        "margin_read.py",
        "margin_gates.py",
        "records/margin.json",
    )
]
INPUTS += ["characterization/cmos5l.json", "benchmark/trace/bitproof.py"]
INPUTS += sorted(
    str(p.relative_to(ROOT)) for p in (FOLDER / "margin_gates").glob("*.json")
)
INPUTS += sorted(
    str(p.relative_to(ROOT)) for p in (FOLDER / "simultaneous").glob("*.z")
)
REFS = {
    "becker": "10.1109/EDTC.1996.494346",
    "compact": "10.1109/TVLSI.2013.2280170",
    "path": "10.1145/1837274.1837371",
    "array": "10.1016/j.tcs.2009.07.057",
    "sta": "github.com/The-OpenROAD-Project/OpenSTA",
    "pdk": "github.com/IHP-GmbH/IHP-Open-PDK",
    "iverilog": "github.com/steveicarus/iverilog",
}
ANCHORS = [
    "Missed Writes",
    "What counts as evidence",
    "Known endpoint pairs",
    "Unknown endpoint pairs",
    "Cost and transfer",
    "Two independent evaluations",
    "Choosing a preload at any width",
    "How many bytes can reach four?",
    "Checking the revised schedules",
    "Limits and reproducibility",
]


def need(ok, label):
    if not ok:
        raise ValueError(label)


def data(filename):
    return json.loads((FOLDER / filename).read_bytes())


def rowword(i):
    family, k = divmod(i, 33)
    return (1 << k) - 1 | ((0, 0xAAAAAAAA, 0xFFFFFFFF)[family] & ~((2 << k) - 1))


def pooling(menus, baseline):
    groups = defaultdict(list)
    for i in range(99):
        groups[rowword(i)].append(i)
    need(len(groups) == 94, "distinct classes")
    copies = []
    bound = []
    block = 0
    for label in NAMES:
        words = menus[label]
        seen = {}
        for arm in (0, 1):
            for i, qs in enumerate(words):
                for q in qs:
                    b = 2**32 - 1 - q if arm else q
                    a = b ^ rowword(i)
                    initial = seen.setdefault((a, b), block)
                    if block != initial:
                        copies.append((block, initial))
                    block += 1
        n = len(seen) // 2
        if label != "original":
            lower = sum(max(len(words[i]) for i in rows) for rows in groups.values())
            need(n == lower, "shared minimum")
        bound.append(n)
    need(block == 1706 and bound == [99, 182, 182, 356], "trial census")
    samples = 0
    for key, spec in baseline.items():
        blob = zlib.decompress(
            (FOLDER / "simultaneous" / (key.replace("/", "-") + ".z")).read_bytes()
        )
        need(
            hashlib.sha256(blob).hexdigest() == spec["sha256"]
            and len(blob) == block * spec["width"],
            "pin archive",
        )
        for test, old in copies:
            need(blob[test::block] == blob[old::block], "duplicate pin difference")
            samples += 8 * spec["width"]
    return bound, samples


def worked_example(menus, endpoints):
    """Recover Figure 1 from the transaction order, including both lane bytes."""
    for label, index, stored, changed in (
        ("six", 77, 0x17171727, (0x4F, 0x5F)),
        ("eight", 1605, 0xE8E8E8A3, (0x4F, 0x5B)),
    ):
        cases = [(i, q) for i, row in enumerate(menus[label]) for q in row]
        member, control = divmod(index, 8)
        arm, position = divmod(member, len(cases))
        i, q = cases[position]
        need(i == 5 and arm in (0, 1) and control == 5, "example command")
        if arm:
            q ^= 0xFFFFFFFF
        result = (q + (q ^ rowword(i))) & 255
        need(q == stored and result == 0x5F, "example low bytes")
        actual = []
        for lane in (0, 1):
            mask = 1 << endpoints[lane]
            actual.append((result & ~mask) | (q & mask))
        need(tuple(actual) == changed, "example retained values")


def read_study(module, *flags):
    """Use the independent arithmetic verifiers, never the word optimizer."""
    command = [sys.executable, "-B", "-m", "bench.carrytile.complement." + module]
    return json.loads(subprocess.check_output([*command, *flags], cwd=ROOT))


def contrast(numbers):
    tables = read_study("balanced", "--octets")
    need(
        [(r["family"], r["stop"]) for r in tables]
        == [(f, j) for f in range(3) for j in range(8)],
        "stop order",
    )
    counts = [r["candidates"] for r in tables]
    need(
        counts
        == [22, 22, 20, 18, 12, 20, 20, 0, 17, 17, 16, 19, 10, 10, 0, 0] + [0] * 8,
        "octet census",
    )
    need(
        [i for i, r in enumerate(tables) if r["opposed_bits"]] == [4, 5, 6, 12, 13]
        and [4, 5] in tables[4]["opposed_bits"],
        "bypass obstructions",
    )
    results = read_study("verify_margin")
    schedules = data("margin.json")["schedules"]
    for name, prefix, costs in (
        ("six", "Six", [190, 191, 192, 193, 194, 196]),
        ("eight", "Eight", [190, 191, 192, 193, 194, 195, 197]),
        ("universal", "All", [374, 375, 376]),
    ):
        row = results[name]
        points = row["points"]
        first, last = points[0], points[-1]
        need(
            row["no_balanced_octet"] == 4 * counts.count(0)
            and row["no_agreement"] == (20 if name == "universal" else 0)
            and first["pairs"] == numbers[prefix + "Pairs"]
            and [p["pairs"] for p in points] == costs,
            "local limits",
        )
        for i, p in enumerate(points):
            need(
                p["strong_bytes"] == first["strong_bytes"] + i == 297 + p["strong_rows"]
                and p["additional_layout_misses"]
                == numbers["Eligible"] - numbers[prefix + "Hits"],
                "joint score or coverage",
            )
        if prefix != "All":
            spec = schedules[name]
            step = spec["upgrades"][-1]
            need(
                step["extra"] == 2
                and step["row"] == 11
                and len(step["words"]) == 3
                and len(spec["primary"][11]) == 1,
                "last row",
            )
        numbers.update(
            {
                prefix + "Before": row["baseline_bytes"],
                prefix + "After": first["strong_bytes"],
                prefix + "Rows": first["strong_rows"],
                prefix + "Last": last["pairs"],
                prefix + "Limit": last["strong_bytes"],
            }
        )
    checked = read_study("margin_read")
    need(
        checked["layouts"] == 8
        and checked["decision"] == "HOLD"
        and checked["physical"] is checked["approved"] is False,
        "margin scope",
    )
    run = checked["per_layout"]
    numbers.update(
        NewScheduled=run["scheduled"],
        NewUnique=run["distinct"],
        NewBytes=checked["total_read_bytes"],
        Identities=checked["output_identities"],
    )


def generate():
    targets = zlib.decompress((FOLDER / "maxima.csv.z").read_bytes())
    need(
        hashlib.sha256(targets).hexdigest()
        == "fd88c1a941ac4e05805320cb18b5b28707937f7e096f36199dc77daf34dc3234",
        "endpoints",
    )
    panel = defaultdict(dict)
    for t in csv.DictReader(targets.decode("ascii").splitlines()):
        i = int(t["family"]) * 33 + int(t["low_ones"])
        key = (t["group"], t["mode"], t["corner"], i, int(t["initial_carry"]))
        lane = int(t["lane"])
        need(lane not in panel[key], "duplicate endpoint")
        panel[key][lane] = int(t["bits"]) if t["bits"] else None
    words = data("simultaneous.json")
    logic = data("simultaneous_logic.json")
    events = data("simultaneous/icarus.json")
    specs = data("simultaneous/pins.json")
    for d in (words, logic, events):
        need(
            d["decision"] == "HOLD" and d["physical"] is d["approved"] is False,
            "claims",
        )
    need(
        len(panel) == 4752
        and panel["transfer", "carrybase", "ff", 5, 1] == {0: 4, 1: 2},
        "example",
    )
    menus = words["representatives"]
    worked_example(menus, panel["transfer", "carrybase", "ff", 5, 1])
    shared, samples = pooling(menus, specs)
    numbers = {
        "Views": len(panel),
        "UniqueFit": shared[2],
        "UniqueAll": shared[3],
        "ReusedPins": samples,
    }
    for label, macro in zip(NAMES, ("Old", "Six", "Eight", "All"), strict=True):
        bank = menus[label]
        counts = Counter()
        for key, ends in panel.items():
            g, _, _, i, c = key
            if None in ends.values():
                counts["absent"] += 1
                continue
            mask = (1 << ends[0]) | (1 << ends[1])
            ok = []
            for copy in (False, True):
                exposed = False
                for q0 in bank[i]:
                    for q in (q0, 0xFFFFFFFF - q0):
                        answer = (
                            (1 - c) * 0xFFFFFFFF
                            if copy
                            else (q + (q ^ rowword(i)) + 1 - c) % (2**32)
                        )
                        exposed |= (q ^ answer) & mask == mask
                ok.append(exposed)
            counts["both"] += all(ok)
            counts[g] += all(ok)
            counts["branch"] += sum(ok)
            counts[tuple(ok)] += 1
        if label == "six":
            gap = [
                counts[key] for key in [(False, False), (False, True), (True, False)]
            ]
            need(gap == [84, 7, 5], "transfer miss counts")
            numbers.update(
                Misses=sum(gap),
                MissingBoth=gap[0],
                MissingSum=gap[1],
                MissingBypass=gap[2],
            )
        pairs = sum(map(len, bank))
        record = words["coverage"][label]
        need(
            pairs * 16 == record["transactions_per_layout"] and counts["absent"] == 216,
            "budget",
        )
        for cohort in ("six", "transfer"):
            need(counts[cohort] == record["counts"][cohort]["sum_copy"], "coverage")
        numbers.update(
            {
                macro + "Pairs": pairs,
                macro + "Commands": pairs * 16,
                macro + "Hits": counts["both"],
                macro + "First": counts["six"],
                macro + "Next": counts["transfer"],
                macro + "Accepted": counts["branch"],
                macro + "Floor": record["floor_four_rows"],
            }
        )
    numbers["Absent"] = sum(None in p.values() for p in panel.values())
    numbers["Eligible"] = len(panel) - numbers["Absent"]
    totals = Counter()
    physical = logic["layouts"]
    need(len(events["records"]) == len(physical) == len(specs) == 8, "layout list")
    library = json.loads((ROOT / "characterization/cmos5l.json").read_bytes())
    need(library["path"] == "ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell", "study PDK")
    for rec in events["records"]:
        for model in ("sg13cmos5l_udp.v", "sg13cmos5l_stdcell.v"):
            need(
                model in rec["compile"]
                and rec["sources"][model] == library["files"]["verilog/" + model],
                "wrong IHP cell inputs",
            )
        key = rec["group"] + "/" + rec["mode"]
        check = physical[key]
        need(
            rec["net"] == check["net"]
            and rec["probe_bits"] == specs[key]["width"] * rec["commands"],
            "chip identity",
        )
        need(rec["physical"] is False and rec["row"] is None, "event scope")
        for k in (
            "commands",
            "unique_overrides",
            "views",
            "probe_bits",
            "normal_bytes",
            "fault_bytes",
        ):
            totals[k] += rec[k]
        for name in NAMES:
            selected = check["injections"][name]
            totals[name] += selected["selected"]
            totals["distinct"] += selected["distinct_within_menu"]
            pin = check["pins"][name]
            need(
                pin["strict"] == pin["strict_hits"]
                and not pin["side_changes"]
                and not pin["paired_changes"],
                "path classification",
            )
            totals.update(pin)
    need(
        totals["distinct"] == totals["unique_overrides"]
        and totals["pin_values"] == totals["probe_bits"],
        "cross-simulator counts",
    )
    for name, macro in zip(NAMES, ("Old", "Six", "Eight", "All"), strict=True):
        need(totals[name] == numbers[macro + "Accepted"], "branch count")
    numbers.update(
        Commands=totals["commands"],
        Overrides=totals["distinct"],
        Selections=totals["views"],
        Pins=totals["probe_bits"],
        Checks=totals["checks"],
        Strict=totals["strict"],
        Flips=totals["changed_values"],
        Ordinary=totals["normal_bytes"],
        Extra=totals["fault_bytes"],
    )
    contrast(numbers)
    return "".join(
        "\\newcommand{\\sv" + k + "}{" + format(v, ",") + "}\n"
        for k, v in sorted(numbers.items())
    ).encode("ascii")
