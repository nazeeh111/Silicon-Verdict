"""Build the offline compiler explorer from authenticated tables and test witnesses."""

import argparse
import csv
import gzip
import io
import json
import sys
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from asic.deployment import recount
from asic.product import positions
from benchmark.product.sources import need
from scripts import stimulus_tables

WEB = ROOT / "docs/compiler"
SOURCES = {}
FPGA = "fpga/product-evidence/linux-x64/frames.jsonl"
DSP = "benchmark/unmapped/records/"
INT = "asic/deployment/records/"
PROD = "benchmark/product/records/"
TEST = "asic/product/records/"
FIELDS = (
    "mapped_fs",
    "ticks",
    "depth",
    "lut",
    "route_ps",
    "left_tt",
    "right_tt",
    "target",
    "mapped_limits",
    "gates",
    "carry",
)


def read(name):
    data = (ROOT / name).read_bytes()
    SOURCES[name] = sha256(data).hexdigest()
    if name.endswith(".jsonl"):
        return [json.loads(s) for s in data.splitlines()]
    if name.endswith(".csv"):
        return list(csv.DictReader(io.StringIO(data.decode())))
    if name.endswith(".gz"):
        data = gzip.decompress(data)
    obj = json.loads(data)
    if isinstance(obj, dict):
        need(
            all(
                obj.get(k, False) is False
                for k in (
                    "physical",
                    "approved",
                    "device_tested",
                    "approved_for_submission",
                )
            ),
            "only pre-silicon inputs",
        )
    return obj


def emit(path, data, write):
    body = (
        "globalThis.SV_"
        + path.upper()
        + " = "
        + json.dumps(data, allow_nan=False, separators=(",", ":"), sort_keys=True)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        + ";\n"
    ).encode()
    dst = WEB / (path + ".js")
    if write:
        WEB.mkdir(exist_ok=True)
        dst.write_bytes(body)
    need(body == dst.read_bytes(), "different explorer data " + path)
    print(dst.relative_to(ROOT), len(body), sha256(body).hexdigest())


def filters():
    observed = read(DSP + "observed.json")
    ledger = read(DSP + "issued.json")
    frame = read(DSP + "frame.json")
    need(observed["evidence"] == "simulated_design_estimates", "forecast class")
    groups = {k: frame[k] for k in ("sample", "stress")}
    methods = ledger["methods"]
    table = {}
    for r in read(DSP + "outcomes.csv"):
        k, m = r["task"], r["method"]
        entry = table.setdefault(k, {"items": {}, "policies": {}})
        need(
            k in groups[r["cohort"]]
            and r["complete"] == "True"
            and m not in entry["items"],
            "unverified DSP",
        )
        inputs = ledger["programs"][k][m]
        row = {j: int(r[j]) for j in FIELDS}
        need(
            row["target"] == max(row["left_tt"], row["right_tt"])
            and inputs["source"] == r["rtl"],
            "outcome identity",
        )
        entry["items"][m] = dict(row, rtl=r["rtl"], ops=inputs["ops"])
    for p in read(DSP + "choices.csv"):
        task = table[p["task"]]
        metric = p["policy"]
        best = min(d["target"] for d in task["items"].values())
        chosen = (
            metric
            if metric in methods
            else min(methods, key=lambda k: task["items"][k][metric])
        )
        need(
            metric not in task["policies"]
            and chosen == p["selected"]
            and int(p["best_available_fs"]) == best
            and int(p["selected_fs"]) == task["items"][chosen]["target"],
            "selection drift",
        )
        task["policies"][metric] = chosen
    need(
        len(table) == 32
        and all(
            len(t["items"]) == 9 and len(t["policies"]) == 14 for t in table.values()
        ),
        "DSP inventory",
    )
    need(
        all(
            SOURCES[DSP + name] == observed["outputs"][name]
            for name in ("choices.csv", "outcomes.csv")
        ),
        "different tables",
    )
    contrasts = {
        k: {
            m: v["complete_cases"]
            for m, v in observed["groups"][k]["learned_minus"].items()
        }
        for k in groups
    }
    return {
        "methods": methods,
        "groups": groups,
        "tasks": table,
        "contrasts": contrasts,
    }


def integration():
    recount.check()
    answers = read(INT + "comparison.json")
    prior = read(INT + "isolated.json")
    rows = read(INT + "changes.csv")
    output = {}
    for k, q in prior["questions"].items():
        d = answers["comparisons"][k]
        output[k] = dict(
            q,
            rows=[r for r in rows if r["arm"] == k],
            sensitivity=d["radius_25_ps"],
            margin=d["least_separation_fs"],
        )
    checks = {}
    for key in ("base", "exchange"):
        data = read(INT + key + "/study.json")
        report = read(INT + "launch/" + key + "-report.json")
        markers = read("asic/deployment/silicon-checks/" + key + "/drc.json")
        need(
            markers["gds"] == data["gds"] == report["gds_sha256"]
            and markers["decision"] == "HOLD",
            "different circuit",
        )
        checks[key] = {
            "coverage": data["coverage"],
            "gds": data["gds"],
            "markers": markers["markers"],
            "setup": report["setup_slack_ns"],
            "hold": report["hold_slack_ns"],
        }
    return {"cases": output, "checks": checks}


def multiplier():
    data = read(PROD + "outcome.json")
    scope = read(PROD + "host-order.json")["rows"]
    warnings = read(TEST + "mapped-warnings.json")["records"]
    rows = {}
    for r in read(PROD + "measurements-model.csv"):
        name = r["method"]
        view = r["orientation"] + "_" + r["library"]
        item = rows.setdefault(
            name,
            {
                "ticks": int(r["ticks"]),
                "fpga_ps": int(r["fpga_ps"]),
                "family": r["family"],
                "ideal": int(r["asic_ideal_fs"]),
                "limits": len(warnings[name]["warnings"]),
                "seeds": {h: scope[name][h]["original"] for h in ("macos", "linux")},
                "source": r["source_sha256"],
            },
        )
        need(
            view not in item and int(r["period_fs"]) == data["times_fs"][view][name],
            "placement identity",
        )
        item[view] = int(r["period_fs"])
    for k, item in rows.items():
        need(
            item["fpga_ps"] == sorted(item["seeds"]["linux"])[1]
            and max(item["left_tt"], item["right_tt"])
            == data["times_fs"]["worse_tt"][k],
            "wrong product",
        )
    pairs = [
        {k: d[k] for k in ("a", "b", "sample", "stable_25ps")}
        for d in data["ordered_pairs"]
    ]
    need(
        len(rows) == 22
        and len(pairs) == 231
        and sum(r["limits"] for r in rows.values()) == 272,
        "product census",
    )
    return {"methods": rows, "pairs": pairs}


def capture_stage(stem, expected, pin):
    projection = read(TEST + stem + "-projection.json")
    filename = TEST + stem + "-pins.json.gz"
    cases = read(filename)
    need(
        sha256(gzip.decompress((ROOT / filename).read_bytes())).hexdigest() == pin,
        "pin corpus",
    )
    grid = []
    for i, r in enumerate(projection["grid"]):
        need(i == r["launch"] * 16 + r["bit"], "position")
        grid.append(
            [
                r["changes"],
                r["strict"]["all"],
                r["cofactor"]["all"],
                *[r["strict"][k] for k in ("pair01", "pair02", "pair12")],
            ]
        )
    evidence = {}
    for c in cases:
        for row in c["vectors"]:
            i = row["launch"] * 16 + row["bit"]
            a, b = row["pair"]
            k = i * 3 + a + b - 1
            probes = [len(p["path"]) for p in row["rows"]]
            need(
                k not in evidence and grid[i][3 + (k % 3)] and len(probes) == 4,
                "witness",
            )
            evidence[k] = [row["u"], row["v"], row["mask"], row["q2"], *probes]
    need(
        len(grid) == 256
        and len(evidence) == sum(int(n > 0) for r in grid for n in r[3:]) == expected,
        "probe count",
    )
    return {
        "grid": grid,
        "labels": projection["labels"],
        "examples": evidence,
        "pin_file": filename,
        "trials": len(evidence),
    }


def capture():
    mapped = capture_stage("mapped", 549, positions.PIN)
    routed = capture_stage("mask", 548, positions.ROUTED_PIN)
    need(mapped["labels"] == routed["labels"], "different method pairs")
    changes = []
    for i, (before, after) in enumerate(
        zip(mapped["grid"], routed["grid"], strict=True)
    ):
        need(before[0] == after[0], "changed function")
        if before[1] != after[1]:
            changes.append([i, before[1], after[1]])
    need(changes == [[17, 0, 24576], [204, 788, 0]], "coverage changes")
    registered = read("bench/panels/catalog.json")["mask"]["vectors"]
    need(len(registered) == routed["trials"], "incorrect menu")
    for tag, trial in registered.items():
        index = trial["launch"] * 16 + trial["bit"]
        first, second = trial["lanes"][::2]
        pos = 3 * index + first + second - 1
        need(
            tag == f"p{first}{second}-{trial['launch']}-{trial['bit']}"
            and routed["examples"][pos][:2] == trial["operands"],
            "wrong command",
        )
    packet = read(FPGA)[10]
    need(
        packet["evidence"] == "fpga_simulation"
        and packet["request_hex"].lower() == "d40a620301000344",
        "UART transcript",
    )
    return {
        "mapped": mapped,
        "routed": routed,
        "changes": changes,
        "packet": packet,
    }


def build(write=False):
    SOURCES.clear()
    data = {
        "filters": filters(),
        "panels": integration(),
        "products": multiplier(),
        "capture": capture(),
        "transfer": stimulus_tables.timing(read),
        "plans": stimulus_tables.plans(read),
        "physical": False,
        "measured": False,
        "evidence": "pre_silicon",
        "sources": SOURCES,
    }
    emit("choices", data, write)
    return data


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    a = cli.parse_args()
    build(a.write)
