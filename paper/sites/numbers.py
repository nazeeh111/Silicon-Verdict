"""Generate the tables from stored state histories and digital observations."""

import csv
import gzip
import hashlib
import io
import json
import zlib
from collections import Counter
from itertools import combinations
from math import comb
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PIN = "f6e7292b9823133aeb9e5a092c3ea5a6fd4ddd1e"
NAME = "shared-logic"
S = "fpga/stopped/sites/"
P = "characterization/shuttle27/expanded/"
W = P + "writes/"
O = P + "ordering/"
IMAGES = ("four", "exchange4")
MODELS = ("ideal", "cells", "routed")
B = S + "pairs/"
PAIRED = [
    *(
        B + k
        for k in (
            "plan.md",
            "reserve-plan.md",
            "distance-plan.md",
            "prefix-plan.md",
            "minimum.py",
            "minimum.json",
            "scan.cc",
            "order.cc",
            "order.json",
            "decode.py",
            "decoding.json",
            "prefix.py",
            "transfer/outcomes.json",
            "transfer.py",
            "public.py",
            "linux.json",
            "repeat.json",
            "wire-plan.md",
            "wire-inputs.csv",
            "wire_record.py",
            "wire_report.py",
            "wire_delivery.py",
            "wire_check.py",
            "wire.py",
            "cohort.py",
            "oracle.py",
            "capture.cc",
        )
    ),
    *(
        B + k
        for m in IMAGES
        for k in (
            f"transfer/{m}.csv",
            f"serial/{m}.json",
            f"serial/{m}.z",
            f"repetitions/{m}.z",
            f"recordings/{m}/index.json",
            f"recordings/{m}/columns.bin.gz",
            f"recordings/{m}/execution.json",
        )
    ),
]
INPUTS = [
    *PAIRED,
    *(
        S + k
        for k in (
            "plan.md",
            "program.json",
            "solution.md",
            "shared-plan.md",
            "echo-plan.md",
            "inversions/index.json",
            "inversions/columns.bin.gz",
            "inversions/selection.json",
            "alternatives/summary.json",
            "extension.md",
            "wire-plan.md",
            "wire-targets.json",
            "crosscheck.py",
            "capture.cc",
            "responses.py",
        )
    ),
    *(
        S + k
        for m in IMAGES
        for k in (
            f"records/{m}/held.bin",
            f"records/{m}/sites.json",
            f"records/{m}/run.json",
            f"records/{m}/serial.bin",
            f"records/{m}/post.v.gz",
            f"records/{m}/control/inputs.json",
            f"solver/{m}/proof.json",
            f"solver/{m}/inverted.txt.gz",
            f"solver/{m}/original.txt.gz",
            f"alternatives/{m}/original.txt",
            f"alternatives/{m}/remove.txt",
            f"alternatives/{m}/weaker.txt",
            f"results/{m}.json",
            f"inversions/{m}.json",
            f"serial/{m}.json",
            f"serial/{m}.bin",
        )
    ),
    *(
        P + k
        for k in (
            "panel-plan.md",
            "evidence/assembly.json",
            "evidence/routed/observed.bin",
            "independent.py",
        )
    ),
    *(
        W + k
        for k in (
            "plan.md",
            "membership.csv",
            "counts.json",
            "predictions.json",
            "certify.py",
            "records/index.json",
        )
    ),
    *(
        O + k
        for k in (
            "plan.md",
            "selection.json",
            "transfer.json",
            "strips.json",
            "records/index.json",
            "minimum.py",
            "reader.py",
            "rebuilds.json",
            "notices/50685223670.json",
            "notices/50687199037.json",
        )
    ),
    *(
        d + "records/" + m + "/" + t + k
        for m in MODELS
        for d, t in ((W, ""), (O, "panel/"), (O, "strips/"))
        for k in ("captures.bin", "run.log", "receipt.json")
    ),
]
REFS = {
    "survey": "10.1109/24.914545",
    "diversity": "10.1109/TEST.2000.894205",
    "tmr": "10.1109/TNS.2018.2877579",
    "fault": "10.3390/s21041392",
    "separate": "10.1137/0906067",
    "multiple": "10.1109/ETS.2014.6847796",
    "march": "10.1109/54.199799",
    "hamming": "10.1002/j.1538-7305.1950.tb00463.x",
    "ice": "https://prjicestorm.readthedocs.io/en/latest/overview.html",
    "mux": "https://github.com/TinyTapeout/tinytapeout-ihp-27a/tree/73ee85b216df5b258818d6c47f979b5ff3204c77",
}
ANCHORS = [
    "When eight arithmetic lanes agree and fail",
    "What each instrument can see",
    "Which register holds which bit?",
    "Agreement on a stale byte",
    "One input to detect, three to diagnose",
    "Checking the controller at its pins",
    "Two shared inversions defeat both echoes",
    "Do the wrong answers reach the serial port?",
    "Three for detection, five for identification",
    "What one damaged response costs",
    "Choosing when to stop a shared test",
    "The private write problem",
    "Why changing twenty indices is optimal",
    "Transfer to the shorter instrument",
    "Evidence and reproduction",
]


def check(ok, tag):
    if not ok:
        raise ValueError("review evidence for " + tag)


def raw(name):
    check(name in INPUTS, "input inventory")
    return (ROOT / name).read_bytes()


def read(name):
    return json.loads(raw(name + ".json"))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def rows(name, body):
    output = ["\\newcommand{\\" + name + "}{"]
    for values in body:
        output.append(" & ".join(map(str, values)) + r" \\")
    return "\n".join([*output, "}\n"])


def registers():
    p = read(S + "program")
    change = read(S + "alternatives/summary")
    tab = []
    for i, (a, q, n, m, j, v) in enumerate(p["steps"]):
        tab.append((i, a, q, j, v, f"{m:X}", n))
    check(len(tab) == 4 and sum(4 + r[-1] for r in tab) == 19, "edge count")
    for mode in IMAGES:
        folder = S + "records/" + mode + "/"
        baseline = read(folder + "run")
        proof = read(S + "solver/" + mode + "/proof")
        held = raw(folder + "held.bin")
        serial = raw(folder + "serial.bin")
        check(
            len(held) == 18 * 20
            and sha(held) == baseline["held"]
            and len(serial) == 1480
            and sha(serial) == baseline["serial"],
            "register observations",
        )
        check(
            sha(gzip.decompress(raw(folder + "post.v.gz")))
            == baseline["netlist"]
            == proof["netlist"]
            and proof["proofs"]["original"]["outcome"] == "proved"
            and proof["proofs"]["inverted"]["outcome"] == "counterexample",
            "logic proof",
        )
        histories = [
            "".join(str((held[18 * t + k // 8] >> (k % 8)) & 1) for t in range(20))
            for k in range(144)
        ]
        mapping = read(folder + "sites")
        check(
            len(mapping) == 64
            and len(set(histories)) == 101
            and len({(r["address"], r["bit"]) for r in mapping}) == 64
            and all(
                histories[r["index"]] == r["history"]
                and histories.count(r["history"]) == 1
                for r in mapping
            ),
            "unique registers",
        )
        stat = read(S + "results/" + mode)
        check(
            stat["byte_updates"] == 34 * 8 * 65536
            and (stat["shared_data"]["lut"], stat["shared_data"]["carry"]) == (34, 7),
            "recurrence",
        )
    hist = []
    for tag, key in (
        ("Full target", "original"),
        ("Delete third pulse", "remove"),
        ("Arithmetic only", "weaker"),
    ):
        one, two = [change[m][key] for m in IMAGES]
        for m in IMAGES:
            check(
                sha(raw(S + "alternatives/" + m + "/" + key + ".txt"))
                == change[m][key]["trace"],
                "alternative history",
            )
        fields = ["edges", "distinct_among_64", "identified", "serial_bytes"]
        check(
            [one[f] for f in fields] == [two[f] for f in fields], "alternate objective"
        )
        hist.append((tag, *(one[f] for f in fields)))
    check(
        [v[1:4] for v in hist] == [(19, 64, 64), (18, 48, 32), (18, 64, 40)], "programs"
    )
    return rows("RegisterSteps", tab) + rows("RegisterScores", hist)


def singles():
    p = read(S + "inversions/index")
    compressed = raw(S + "inversions/columns.bin.gz")
    data = gzip.decompress(compressed)
    n = 65536
    columns = [data[i : i + n] for i in range(0, len(data), n)]
    check(
        p["compressed"] == sha(compressed)
        and len(set(columns)) == 44
        and [sha(v) for v in columns] == p["column_hashes"],
        "response dictionary",
    )
    plan = read(S + "inversions/selection")
    total = 0
    anomaly = []
    groups = []
    proof = []
    for label, m in zip(("Original", "Exchange"), IMAGES, strict=True):
        codes = p["table"][m]
        info = read(S + "inversions/" + m)
        entries = info["cases"]
        for case, row in zip(entries, codes, strict=True):
            buf = bytearray(n * 10)
            for k, j in enumerate(row):
                buf[k::10] = columns[j]
            check(sha(buf) == case["sha256"], "observation digest")
            total += len(buf)
        stats = info["totals"]
        count = stats["unanimous"]
        check(
            count == stats["can_be_unanimous"] * 255 * 256
            and stats["neither"] == 0
            and stats["always_wrong"] == 26
            and stats["sometimes_wrong"] == 15,
            "stale pattern",
        )
        anomaly.append(
            (
                label,
                stats["can_be_unanimous"],
                f"{stats['wrong_lanes'][8]:,}",
                f"{count:,}",
                count - stats["direct"],
                stats["neither"],
            )
        )
        classes = {tuple(v[:8]) for v in codes[:-1]}
        groups.append(len(classes))
        for k, goal in enumerate(("detect", "diagnose")):
            chosen = plan["objectives"][goal]["inputs"]
            words = {
                r: bytes(columns[j][i] for j in r for i in chosen) for r in classes
            }
            if k == 0:
                h = tuple(codes[0][:8])
                check(all(words[r] != words[h] for r in classes if r != h), "detection")
            else:
                check(len(set(words.values())) == len(classes), "classification")
    check(
        groups == [33, 31]
        and sum(comb(k, 2) for k in groups) == 993
        and total == 56360960,
        "single cases",
    )
    # Derive the full distinguishing sets of the three hard pairs directly.
    occupied = set()
    codes = p["table"]["four"]
    for left, right, period in ((7, 39, 64), (1, 2, 32), (0, 1, 32)):
        different = [
            (columns[a], columns[b])
            for a, b in zip(codes[left][:8], codes[right][:8], strict=True)
            if a != b
        ]
        sep = {i for i in range(n) if any(a[i] != b[i] for a, b in different)}
        residues = sorted({i % period for i in sep})
        check(
            len(sep) == len(residues) * (n // period)
            and not occupied.intersection(sep),
            "periodic lower bound",
        )
        occupied.update(sep)
        (chosen,) = sep.intersection(plan["objectives"]["diagnose"]["inputs"])
        proof.append(
            (
                f"{left}, {right}",
                period,
                ", ".join(map(str, residues)),
                f"{len(sep):,}",
                chosen,
            )
        )
    objectives = []
    for name, k in (("Detect", "detect"), ("Diagnose", "diagnose")):
        r = plan["objectives"][k]
        check(r["minimum"] == len(r["inputs"]) and r["pairs"] in (62, 993), "objective")
        objectives.append(
            (
                name,
                r["pairs"],
                r["minimum"],
                ", ".join(map(str, r["inputs"])),
                ", ".join(str(e["input"]) for e in r["greedy"]),
                r["prefix"],
            )
        )
    check(plan["objectives"]["detect"]["single_input_choices"] == 6592, "detectors")
    return (
        rows("Unanimity", anomaly)
        + rows("HardPairs", proof)
        + rows("Selectors", objectives)
    )


def serial():
    items = []
    freeze = read(S + "wire-targets")
    totals = Counter()
    for label, mode in zip(("Original", "Exchange"), IMAGES, strict=True):
        rec = read(S + "serial/" + mode)
        data = raw(S + "serial/" + mode + ".bin")
        check(
            len(data) == 50912
            and sha(data) == rec["sha256"]
            and rec["predictions_matched"] == 172,
            "wire records",
        )
        tally = Counter()
        cases = []
        for seq, item in enumerate(rec["readouts"]):
            j, k = divmod(seq, 4)
            word = data[296 * (seq + 1) - 17 : 296 * (seq + 1) - 1]
            a = freeze["inputs"][k]
            check(
                item["case"] == j and item["a"] == a and word.hex() == item["word"],
                "received word",
            )
            result = (word[6:14] + word[:1] + word[5:6]).hex()
            check(
                freeze["predictions"][mode]["results"][j][k] == result, "pin prediction"
            )
            if k == 0:
                cases.append([])
            else:
                cases[-1].append(word)
            if j in range(1, 42):
                tally[item["class"]] += 1
                simultaneous = len(set(word[6:14])) == 1 and word[6] != 21 * a % 256
                if simultaneous:
                    check(
                        word[15] in (168, 169) and item["class"] == "rejected",
                        "stale answer accepted",
                    )
                    tally[hex(word[15])] += 1
        check(
            len(cases) == 43
            and sum(tally[k] for k in ["rejected", "clean", "arithmetic_mismatch"])
            == 164,
            "serial completeness",
        )
        totals += tally
        counts = [
            len({tuple(word[start:stop] for word in series) for series in cases[:-1]})
            for start, stop in ((6, 14), (0, 16))
        ]
        guarded = len(
            {tuple(word[6:14] + word[15:] for word in series) for series in cases[:-1]}
        )
        check(counts[1] == guarded == counts[0] + 1, "guard measurement")
        items.append(
            (
                label,
                tally["clean"],
                tally["arithmetic_mismatch"],
                tally["0xa9"],
                tally["0xa8"],
                guarded,
            )
        )
    check(
        totals
        == Counter(
            {
                "clean": 11,
                "arithmetic_mismatch": 297,
                "rejected": 20,
                "0xa9": 8,
                "0xa8": 12,
            }
        ),
        "serial outcomes",
    )
    return rows("SerialResult", items)


def recordings(prefix, names, passes):
    outputs = [raw(prefix + "records/" + m + names + "captures.bin") for m in MODELS]
    check(len(set(outputs)) == 1, "build agreement")
    data = outputs[0]
    i = 0
    for u in passes:
        j = i + u["bytes"]
        check(sha(data[i:j]) == u["sha256"], "pass digest")
        i = j
    check(i == len(data), "extra data")
    return data


def destinations():
    source = read(W + "counts")
    data = raw(W + "membership.csv")
    check(sha(data) == source["matrix_sha256"], "visibility")
    matrix = list(csv.DictReader(io.StringIO(data.decode())))
    check(
        len({(r["selector"], r["command_hex"], r["destination"]) for r in matrix})
        == len(matrix)
        == 2432,
        "membership count",
    )
    tab = []
    for label, indices in (
        ("Six small blocks", [417, 481, 544, 608, 672, 736]),
        ("Square 291", [291]),
        ("Square 355", [355]),
    ):
        group = [r for r in matrix if int(r["selector"]) in indices]
        unseen = [r for r in group if not int(r["changed_final_bytes"])]
        drop = sum(
            int(r["destination"]) == int(r["command_hex"], 16) - 128 for r in unseen
        )
        check(
            all(bool(r["extra_read_trial"]) == (r in unseen) for r in group),
            "extra queries",
        )
        full = sum(source["selectors"][str(j)]["full"] for j in indices)
        tab.append(
            (
                label,
                f"{len(group):,}",
                f"{len(group) - len(unseen):,}",
                len(unseen) - drop,
                drop,
                len(unseen),
                f"{full:,}",
            )
        )
    check(
        [v[5] for v in tab] == [0, 96, 96] and [v[4] for v in tab] == [0, 0, 5],
        "supplement",
    )
    original = raw(P + "evidence/routed/observed.bin")
    check(
        len(original) == 23808 and sha(original) == source["post_bytes"],
        "original scan",
    )
    names = ("alias_final", "complete", "minimum", "alias_complete", "alias_minimum")
    tests = read(W + "predictions")["passes"]
    fixed = recordings(W, "/", [tests[k] for k in names])
    check(
        len(fixed) == 85440
        and all(
            tests["minimum"]["counts"][v]["guards"] == 144 for v in source["selectors"]
        ),
        "fixed tests",
    )
    alias = []
    for label, key in zip(
        ("Final only", "All bytes", "Supplement"),
        ("alias_final", "alias_complete", "alias_minimum"),
        strict=True,
    ):
        x = tests[key]
        y, z = [x["counts"][v] for v in ("291", "355")]
        alias.append(
            (
                label,
                f"{x['bytes']:,}",
                y["pre_errors"],
                y["post_errors"],
                z["pre_errors"],
                z["post_errors"],
            )
        )
    check(
        [v[2:] for v in alias] == [(0, 8, 0, 0), (8, 8, 8, 0), (0, 8, 4, 0)],
        "swap evidence",
    )
    # No pre-capture observation exists under the final-only policy.
    check(
        tests["alias_final"]["counts"]["291"]["pre_bytes"]
        == tests["alias_final"]["counts"]["355"]["pre_bytes"]
        == 0,
        "absent query",
    )
    empty, sample_bytes, _, first, _, other = alias[0]
    alias[0] = (empty, sample_bytes, "---", first, "---", other)
    return rows("Membership", tab) + rows("AliasResult", alias)


def addresses():
    selection = read(O + "selection")
    bound = selection["lower_bound"]
    current = selection["initial"]["index"]
    chosen = selection["solution"]["index"]
    check(
        current == [(13 * i + 1) % 32 for i in range(48)]
        and Counter(current) == Counter(chosen),
        "frequency",
    )
    check(sum(x != y for x, y in zip(current, chosen, strict=True)) == 20, "witness")
    bad = bound["deficient_codes"]
    single = bound["singleton_trials"]
    fully = bound["fully_exposing"]
    check(
        len(bad) == 12
        and len(single) == 8
        and len(fully) == 28
        and all(
            current[i] in bad
            and current.count(current[i]) == 1
            and chosen.index(current[i]) in fully
            for i in single
        )
        and all(current[i] not in bad for i in fully),
        "bound",
    )
    rnd = selection["random"]
    check(
        rnd["seed"] == 560396
        and rnd["permutations"] == 1024
        and rnd["complete"] == 0
        and rnd["median_blind"] == 192,
        "random control",
    )
    tab = []
    for name, v in (
        ("Original", selection["initial"]),
        ("Best shuffle", rnd["best"]),
        ("Pair exchanges", selection["greedy"]),
        ("Construction", selection["solution"]),
    ):
        check(
            v["edits"] == sum(a != b for a, b in zip(current, v["index"], strict=True)),
            "cost",
        )
        tab.append((name, v["edits"], v["blind"]))
    check(
        [(v[1], v[2]) for v in tab] == [(0, 192), (48, 48), (24, 0), (20, 0)],
        "baseline check",
    )
    transfer = read(O + "transfer")["studies"]
    panel = transfer["panel"]["passes"]
    strips = transfer["strips"]["passes"]
    result = recordings(O, "/panel/", [panel[k] for k in ("selected", "selected_swap")])
    test = recordings(
        O,
        "/strips/",
        [strips[k] for k in ("initial", "initial_swap", "selected", "selected_swap")],
    )
    check(
        len(result) == 33984
        and len(test) == 22272
        and not any(panel["selected"]["missed"].values()),
        "orders",
    )
    check(
        all(not any(strips[k]["missed"].values()) for k in ("initial", "selected")),
        "transfer tie",
    )
    check(
        list(panel["selected_swap"]["changed_bytes"].values()) == [8, 8]
        and list(strips["initial_swap"]["changed_bytes"].values()) == [12, 12]
        and list(strips["selected_swap"]["changed_bytes"].values()) == [20, 20],
        "intervention",
    )
    prior = raw(P + "evidence/routed/observed.bin")
    n = 0
    final = bytearray()
    for width in [54] * 288 + [86] * 96:
        final.extend(result[n + 4 : n + 4 + width])
        n += 4 + width
    check(
        sum(a != b for a, b in zip(final, prior, strict=True)) == 388,
        "changed final words",
    )
    listing = [
        (str(i) + "--" + str(i + 11), *chosen[i : i + 12]) for i in range(0, 48, 12)
    ]
    return rows("OrderCosts", tab) + rows("OrderWitness", listing)


def pin_stream(folder, m, n):
    # Recover the final response directly from each transposed byte stream.
    packed = raw(B + folder + "/" + m + ".z")
    record = zlib.decompress(packed)
    size = int.from_bytes(record[:4], "big")
    head = json.loads(record[4 : 4 + size])
    data = record[4 + size :]
    check(len(data) == 296 * n, "paired serial bytes")
    buf = bytearray(len(data))
    for k in range(296):
        buf[k::296] = data[n * k : n * (k + 1)]
    trial = head["trial"]
    check(
        trial["wire"] == sha(buf)
        and trial["physical"] is False
        and trial["decision"] == "HOLD"
        and head["report"] == sha(raw(B + "serial/" + m + ".json")),
        "paired provenance",
    )
    return buf, trial


def paired_pins(m, result, name):
    report = read(B + "serial/" + m)
    cases = raw(B + "wire-inputs.csv")
    check(sha(cases) == report["selection"], "prospective schedule")
    tests = [
        r for r in csv.DictReader(cases.decode("ascii").splitlines()) if r["mode"] == m
    ]
    n = len(tests)
    pin, a = pin_stream("serial", m, n)
    again, b = pin_stream("repetitions", m, n)
    check(
        pin == again
        and len(a["results"]) == len(b["results"]) == report["runs"]
        and a["tools"]["compiled_test"] == b["tools"]["compiled_test"]
        and all(
            x["log"] != y["log"]
            for x, y in zip(a["results"], b["results"], strict=True)
        ),
        "repeated pins",
    )
    arms = Counter()
    addresses, labels = set(), set()
    for k, row in enumerate(tests):
        arm = row["arm"]
        arms[arm] += 1
        x, q = int(row["a"]), int(row["q"])
        data = pin[296 * (k + 1) - 17 : 296 * (k + 1) - 1]
        lanes = data[6:14]
        check(
            lanes + data[:1] + data[5:6] == bytes.fromhex(row["bytes"]),
            "ten predicted bytes",
        )
        gold = (21 * x + 25 * q) % 256
        if arm == "both":
            addresses.add((x, q))
            labels.add((row["left"], row["right"]))
            check(
                len(set(lanes)) == 1
                and lanes[0] != gold
                and data[0] == x
                and data[5] == 255 - x
                and data[15] == 161,
                "unanimous wrong capture",
            )
        else:
            check((lanes == bytes([gold]) * 8) == (arm == "neither"), "control")
    check(
        arms["both"] == result["exposures"]["both_miss"]
        and all(arms[key] == len(labels) for key in ("neither", "left", "right"))
        and report["different_predictions"] == 0
        and report["arms"]["both"]["reject_preflight"] == arms["both"]
        and n * 8 == report["frames"]
        and n * 296 == report["bytes"]
        and report["approved"] is report["physical"] is False,
        "paired outcome",
    )
    return (
        name,
        len(labels),
        len(addresses),
        f"{arms['both']:,}",
        n - arms["both"],
        report["runs"],
        f"{len(pin):,}",
    )


def paired_data(m, result, name):
    table = raw(B + "transfer/" + m + ".csv")
    check(sha(table) == result["table"], "paired outcomes")
    data = list(csv.DictReader(table.decode("ascii").splitlines()))
    manifest = read(B + f"recordings/{m}/index")
    compressed = raw(B + f"recordings/{m}/columns.bin.gz")
    check(sha(compressed) == manifest["gzip"], "paired columns")
    buf = gzip.decompress(compressed)
    width = 65536
    cols = [buf[i : i + width] for i in range(0, len(buf), width)]
    check(
        len(cols) == len(set(cols)) == manifest["columns"] and len(cols[-1]) == width,
        "lossless columns",
    )
    scenarios = manifest["rows"]
    f = [tuple(r[2:10]) for r in scenarios]
    labels = [tuple(r[:2]) for r in scenarios]
    pairs = list(combinations(range(1, 42), 2))
    check(
        len(scenarios) == 863
        and labels == [(j, 0) for j in range(43)] + pairs
        and len(data) == len(pairs) == 820,
        "paired population",
    )
    # Column equality across all inputs is exact, since the columns were deduplicated.
    classes = list(dict.fromkeys(f[:42] + f[43:]))
    c = result["arithmetic_classes"]
    check(len(classes) == c["full"], "equivalence")

    def codes(case, probes):
        return tuple(bytes(cols[j][i] for j in case) for i in probes)

    old = (6, 19, 30, 47)
    hidden = {
        case
        for case in classes
        if case not in f[:42] and codes(case, old) == codes(f[0], old)
    }
    at_probe = {
        case
        for case in classes
        if case not in f[:42] and codes(case, old[1:]) == codes(f[0], old[1:])
    }
    label, rivals = ((33, 40), (286, 755)) if m == "four" else ((12, 19), (88, 308))
    witness = f[labels.index(label)]
    check(
        at_probe == hidden == {witness}
        and sum(v != 0 for v in codes(witness, [0])[0]) == 2
        and c["new_alias_to_healthy"] == 1
        and c["new_alias_to_single"] == 12,
        "old probes return healthy",
    )
    order = read(B + "order")
    for variant, cost in (("detect", 16), ("repeat", 17)):
        more = [x + 128 for x in order[variant][:4]]
        if variant == "repeat":
            check(more == [173, 176, 181, 215], "block boundary")
        seq = order["detect"] + more
        u, v = (codes(f[j], seq) for j in rivals)
        check(
            sum(a != b for a, b in zip(u, v, strict=True)) == cost,
            "alternate continuation",
        )
    prior = Counter()
    missed = 0
    for row, key, label in zip(data, f[43:], pairs, strict=True):
        check(tuple(int(row[j]) for j in ("left", "right")) == label, "pair key")
        kind = "healthy" if key == f[0] else "single" if key in f[1:42] else "new"
        check(row["kind"] == kind, "full-period equivalence")
        prior[kind] += 1
        missed += kind != "healthy" and all(
            cols[u][6] == cols[v][6] for u, v in zip(key, f[0], strict=True)
        )
    exposures = result["exposures"]
    check(
        missed == result["pairs"]["missed"]
        and dict(prior) == result["pairs_by_equivalence"]
        and all(sum(int(r[t]) for r in data) == v for t, v in exposures.items())
        and c["distinct_pairs"] == comb(len(classes), 2),
        "transfer totals",
    )
    summary = (
        name,
        prior["healthy"],
        prior["single"],
        prior["new"],
        len(classes),
        missed,
        c["unresolved_pairs"],
    )
    echoes = (
        name,
        *(
            f"{exposures[k]:,}"
            for k in ("wrong", "unanimous", "direct_miss", "both_miss", "cancel")
        ),
    )
    return summary, echoes, classes, cols


def pairs_study():
    transfer = read(B + "transfer/outcomes")
    check(
        transfer["predictions_supported"]["all_unanimous_caught"] is False,
        "failed prediction",
    )
    table, echoes, serial_rows, classsets = [], [], [], []
    for mode, name in zip(IMAGES, ("Original", "Exchange"), strict=True):
        summary = transfer["results"][mode]
        t, u, classes, cols = paired_data(mode, summary, name)
        classsets.append((classes, cols))
        table.append(t)
        echoes.append(u)
        serial_rows.append(paired_pins(mode, summary, name))

    def hist(seq, detect):
        check(len(set(seq)) == len(seq), "distinct probes")
        bins = Counter()
        for classes, cols in classsets:
            keys = [
                tuple(bytes(cols[j][a] for j in row) for a in seq) for row in classes
            ]
            trials = (
                ((keys[0], w) for w in keys[1:]) if detect else combinations(keys, 2)
            )
            bins.update(
                sum(a != b for a, b in zip(x, y, strict=True)) for x, y in trials
            )
        return [bins[i] for i in range(len(seq) + 1)]

    certificate = read(B + "minimum")
    baseline, options = [], []
    for objective, title in (("detect", "Detect"), ("diagnose", "Identify")):
        item = certificate["objectives"][objective]
        cost = item["minimum"]
        chosen = item["inputs"]
        detect = objective == "detect"
        distances = hist(chosen, detect)
        need = item["remaining_at_minimum"]
        greedy = [r["input"] for r in item["greedy"]]
        check(
            sum(distances) == item["pairs"]
            and len(chosen) == cost
            and distances == item["distances"]
            and distances[0] == 0
            and hist(range(cost), detect)[0] == need["ascending"]
            and hist(greedy[:cost], detect)[0] == need["greedy"],
            "common coverage",
        )
        baseline.append(
            (
                title,
                f"{sum(distances):,}",
                cost,
                f"{need['ascending']:,}",
                need["greedy"],
                item["prefix_needs"],
                len(greedy),
            )
        )
        if not detect:
            options.append(item)
    check(
        sum(t[-1] for t in table) == options[0]["previous"]["unresolved"],
        "transferred ties",
    )
    options.extend(certificate["diagnosis_multicover"])
    decoding = read(B + "decoding")
    protection = []
    erasures = []
    for d, opt in enumerate(options, 1):
        seq = opt["inputs"]
        dist = hist(seq, False)
        check(
            dist == opt["distances"]
            and sum(dist) == 208380
            and not sum(dist[:d])
            and dist[d] > 0
            and len(seq) == opt["minimum"]
            and max(seq) < 256
            and all(decoding[m][d - 1]["inputs"] == seq for m in IMAGES),
            "short distance witness",
        )
        protection.append((d, len(seq), ", ".join(map(str, seq)), dist[d]))
        # Regroup the actually observed responses after each deletion. At
        # distance d each newly tied pair has a unique d-element support.
        tied = Counter()
        for classes, cols in classsets:
            words = [
                tuple(bytes(cols[j][x] for j in row) for x in seq) for row in classes
            ]
            for lost in combinations(seq, d):
                keep = [i for i, x in enumerate(seq) if x not in lost]
                groups = Counter(tuple(w[i] for i in keep) for w in words)
                count = sum(comb(q, 2) for q in groups.values())
                if count:
                    tied[lost] += count
        ((worst, multiplicity),) = tied.most_common(1)
        check(sum(tied.values()) == dist[d], "exact losses")
        check(
            (len(tied), multiplicity, worst)
            == ((5, 78, (77,)), (14, 56, (53, 94)), (19, 56, (52, 55, 95)))[d - 1],
            "independent difference supports",
        )
        erasures.append(
            (d, comb(len(seq), d), len(tied), ", ".join(map(str, worst)), multiplicity)
        )
    dec = [decoding[m][-1] for m in IMAGES]
    check(
        sum(r["erasure_trials"]["erased_2"] for r in dec) == 60192
        and sum(r["different_symbol"] for r in dec) == 4691
        and sum(r["nearest_rival"] for r in dec) == 10944
        and sum(r["unseen_symbol"] for r in dec) == 10944,
        "decoder trials",
    )
    order = read(B + "order")
    low = order["lower"]
    check(
        (len(low["detect"]), len(low["diagnose"]), low["triples"], low["fourths"] * 128)
        == (31, 44, 269, 550912),
        "prefix enumeration",
    )
    check(
        hist([31, 77, 4], True)[0] == 0 and hist([31, 77, 17, 61, 122], False)[0] == 0,
        "two shared inputs",
    )
    prefixes = []
    for key, title, a, b in (
        ("detect", "Detect first", 3, 6),
        ("diagnose", "Identify first", 4, 5),
    ):
        start = order[key]
        check(
            len(start) == len(set(start)) == 64
            and set(start) == set(order["repeat"])
            and max(start) < 128
            and min(start) >= 0
            and hist(start[:a], True)[0] == 0 < hist(start[: a - 1], True)[0]
            and hist(start[:b], False)[0] == 0 < hist(start[: b - 1], False)[0]
            and sum(hist(start[:8], False)[:2]) == 0,
            "policy first stops",
        )
        prefixes.append((title, ", ".join(map(str, start[:8])), a, b))
    return (
        rows("PairTransfer", table)
        + rows("PairEchoes", echoes)
        + rows("PairedPins", serial_rows)
        + rows("PairBudget", baseline)
        + rows("PairCodes", protection)
        + rows("LossPatterns", erasures)
        + rows("TwoOrders", prefixes)
    )


def generate():
    check(len(set(INPUTS)) == len(INPUTS), "duplicates")
    text = (
        registers()
        + singles()
        + serial()
        + pairs_study()
        + destinations()
        + addresses()
    )
    return text.encode("ascii")
