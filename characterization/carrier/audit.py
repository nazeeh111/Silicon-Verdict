"""Check every carrier trial and recover the exact source voltages for replay."""

import argparse
import json
from collections import Counter
from itertools import product

from characterization.library import verify
from characterization.transient import integrity as i
from characterization.transient import simulator as sim
from characterization.transient import views
from manufacturing.records import digest, formatted, require, tree

from . import delivery, drive, moment, pad_audit, trace
from . import references as ref

PINS = {
    "pilot": "a70f407867eb0c01202c5cfcdd259d0da76b99d0d4932da20764510a9e7c7314",
    "ff": "2fbde963624a0ad8c78621e0d74b870c93ceb653f2e6d3c64af3e994e4bbf342",
    "tt": "2a01634073ba6a8fb880761e2fb21e82c0d487288e2c88670177d89d8a52aefe",
    "ss": "39fc72698aea45e33a070a174f13b800fca3d1c994a21a77ef67c9d098473f29",
}
PLOTS = trace.HOME / "delivery-curves.json"
SOURCES = trace.HOME / "transfer.json"
OUTPUT = {
    PLOTS: "e8a05d6d8714403e63c395ecde01c615527ceba9af36c4efc0510479729e2346",
    SOURCES: "91d5b62000607a897428c74878ec098a2318fbe193a1f8be5dc5b47674a027b7",
}
PINS_TO_PLOT = (
    "pad",
    "p2c",
    "ctrl_input",
    "ctrl_gate",
    "spine_drive",
    "mux_input",
    "mux_gate",
    "mux_drive",
    "slot_input",
    "slot_gate",
    "project",
)
EVIDENCE = "historical_carrier_simulation"


def marked(item):
    require(
        item["physical"] is item["approved"] is False and item["evidence"] == EVIDENCE,
        "misclassified carrier simulation",
    )


def recover(blob, spec, rejected=False):
    record = json.loads(blob)
    marked(record)
    deck, cols, meta = drive.generate(*spec)
    if rejected:
        # Replay the exact six-significant-digit deck of the failed pilot.
        deck = deck.replace("17156.25p", "17156.2p").replace("17306.25p", "17306.2p")
        deck = deck.replace("18618.75p", "18618.8p").replace("18768.75p", "18768.8p")
    require(
        record["network"] == meta
        and record["columns"] == cols
        and digest(deck.encode()) == record["input_sha256"],
        "changed IO circuit",
    )
    require(record.get("solver_messages", []) in ([], i.STEPS), "unknown DC recovery")
    data = sim.parse(sim.unpack(record["trace"]), cols)
    require(len(data) == record["rows"] and data[0][0] == 0, "row count")
    return data, cols, meta, bool(record.get("solver_messages"))


def rejected(raw, fetch):
    path = trace.HOME / "rejected-pulse.json"
    obj = json.loads(path.read_bytes())
    pin = obj["pin"]
    m = obj["manifest"]
    require(
        digest(path.read_bytes())
        == "955e14eb4750b33adf499de97871e36ffbd9e35e23847452670a900285011d15"
        and obj["physical"] is obj["approved"] is False
        and pin["run"] == "49243891709"
        and m["conclusion"] == "failure"
        and set(i.bind(obj))
        == {"pilot.json"}
        | {delivery.tag(*z) + ".json" for z in delivery.plan("pilot")},
        "failed pilot must stay excluded",
    )
    if raw:
        data = tree(pin["commit"], fetch)
        require(
            digest(data.pop("manifest.json")) == pin["manifest_sha256"], "rejected run"
        )
        data.pop("README.md")
        require({k: digest(b) for k, b in data.items()} == m["files"], "rejected files")
        for spec in delivery.plan("pilot"):
            tag = delivery.tag(*spec)
            rows, cols, meta, _ = recover(data[i.PREFIX + tag + ".json"], spec, True)
            sample = delivery.segment(
                rows, cols.index("pad") + 1, 3.3, 14000, meta["limit_ps"]
            )
            require(sample["highs_fs"] == [731200, 731300], "wrong rejected stimulus")
            try:
                delivery.sample(rows, cols, meta)
            except ValueError as e:
                require("wrong input pulse" in str(e), "unexpected rejection")
            else:
                raise ValueError("accepted misformatted source")


def outputs(rows, cols, meta, score, fallback):
    """Display uses a bounded subset. SPICE transfer retains every terminal point."""
    picked = [r for r in rows if r[0] * 1e12 >= 14000]
    t = [round((r[0] * 1e12 - drive.FIRST) * 1000) for r in picked]
    view = meta["corner"]
    traces = {}
    for pin in PINS_TO_PLOT:
        index = cols.index(meta["columns"][pin]) + 1
        rail = float(ref.IO[view] if pin == "pad" else sim.VIEWS[view][0])
        y = [round(r[index] * views.SCALE / rail) for r in picked]
        traces[pin] = views.simplify(t, y)
    entry = {
        "source": score["raw_sha256"],
        "traces": traces,
        "points": len(t),
        "rows": len(rows),
        "solver": fallback,
    }
    source = None
    if meta["quality"] in ("base", "fine") and score["status"] == "pair":
        idx = cols.index(meta["columns"]["project"]) + 1
        source = {
            "source": score["raw_sha256"],
            "voltage_seconds": sim.pack([[r[0], r[idx]] for r in picked]),
        }
    return entry, source


def measurements(x):
    return (x["period_fs"], *x["highs_fs"], x["low_fs"])


def compare(rows):
    contrasts = {}
    for site, pad, corner in product(("low", "high"), ref.RELEASES, moment.PREDICT):
        key = f"{site}-{pad}-{corner}"
        cases = {q: rows[delivery.tag(site, pad, corner, q)] for q in drive.SETTINGS}
        test = {q: r["stages"]["project"]["probe"] for q, r in cases.items()}
        statuses = {q: r["status"] for q, r in cases.items()}
        stable = statuses["base"] == statuses["fine"]
        change = None
        if stable and statuses["base"] == "pair":
            change = max(
                abs(x - y)
                for x, y in zip(
                    measurements(test["base"]), measurements(test["fine"]), strict=True
                )
            )
            stable = change <= 10000
        contrasts[key] = {
            "external_fs": round(1000 * moment.PREDICT[corner]),
            "status": statuses,
            "biggest_shift_fs": change,
            "stable": stable,
            "eligible": stable and statuses["base"] == "pair",
        }
    return contrasts


def load(raw=False, fetch=False, create=False):
    require(raw or not (fetch or create), "regeneration requires original traces")
    extra = pad_audit.load()["extra_models"]
    if raw:
        ref.verify(fetch)
        verify(fetch)
        drive.geometry.read(True, fetch)
        require(
            formatted(moment.study()) == moment.STORE.read_bytes(),
            "different passive location scores",
        )
    rejected(raw, fetch)
    computed = {PLOTS: {}, SOURCES: {}}
    cases, pins = {}, {}
    for group, pin in PINS.items():
        root = trace.HOME if group == "pilot" else trace.HOME / group
        stage = "transient-route" if group == "pilot" else "transient-delivery"
        require(
            digest((root / (stage + ".json")).read_bytes()) == pin, "carrier revision"
        )
        name = group + "-delivery.json"
        data, receipt = trace.archives.read(stage, [name], prefix=i.PREFIX, root=root)
        inventory = i.bind(receipt)
        r = data[name]
        i.versions(r["tools"])
        marked(r)
        require(
            r["schema"] == "sv-historical-pulse-1"
            and r["panel"] == group
            and r["design"] == drive.LOCATIONS
            and r["other"] == extra
            and r["plan"] == digest(moment.PLAN.read_bytes()),
            "carrier protocol",
        )
        if raw:
            blobs = trace.archives.raw(receipt, stage, fetch)
        keys = {delivery.tag(*spec): spec for spec in delivery.plan(group)}
        require(
            keys.keys() == r["cases"].keys()
            and not cases.keys() & keys.keys()
            and set(inventory) == {"pilot.json", name} | {k + ".json" for k in keys},
            "case coverage",
        )
        for key, spec in keys.items():
            item = r["cases"][key]
            path = key + ".json"
            require(
                item["raw_sha256"] == inventory[path]
                and set(item["stages"]) == set(PINS_TO_PLOT),
                "missing carrier probe",
            )
            cases[key] = item
            pins[key] = receipt["pin"]
            if raw:
                rows, cols, meta, fallback = recover(blobs[i.PREFIX + path], spec)
                require(
                    dict(delivery.sample(rows, cols, meta), raw_sha256=inventory[path])
                    == item,
                    "score mismatch " + path,
                )
                panel, src = outputs(rows, cols, meta, item, fallback)
                computed[PLOTS][key] = panel
                if src:
                    computed[SOURCES][key] = src
        if raw:
            print("Verified", group, len(keys), "circuits", flush=True)
    contrasts = compare(cases)
    require(len(cases) == 60 and len(contrasts) == 12, "factorial coverage")
    selected = {
        f"route-{key}-{q}"
        for key, c in contrasts.items()
        if c["eligible"]
        for q in ("base", "fine")
    }
    saved = {}
    for path, pin in OUTPUT.items():
        obj = {
            "evidence": EVIDENCE,
            "physical": False,
            "approved": False,
            "curves": computed[path],
        }
        if create and not path.exists():
            with path.open("xb") as f:
                f.write(views.encode(obj))
        blob = path.read_bytes()
        require(digest(blob) == pin, "changed display or transfer")
        stored = json.loads(blob)
        marked(stored)
        if raw and path == PLOTS:
            require(obj == stored, "inconsistent graphs")
        saved[path] = stored["curves"]
        print(path.name, digest(blob), len(blob), flush=True) if create else None
    graphs, waves = saved[PLOTS], saved[SOURCES]
    require(
        graphs.keys() == cases.keys() and waves.keys() == selected,
        "coverage of transfer set",
    )
    for k, panel in graphs.items():
        require(
            panel["source"] == cases[k]["raw_sha256"]
            and set(panel["traces"]) == set(PINS_TO_PLOT),
            "source traces",
        )
    for k, src in waves.items():
        actual = sim.unpack(src["voltage_seconds"])
        require(
            src["source"] == cases[k]["raw_sha256"]
            and len(actual) == graphs[k]["points"],
            "source replacement",
        )
        if raw:
            require(
                actual == sim.unpack(computed[SOURCES][k]["voltage_seconds"]),
                "regenerated source",
            )
    return {
        "cases": cases,
        "pins": pins,
        "plots": graphs,
        "sources": waves,
        "contrasts": contrasts,
    }


def summary(report):
    rows = report["cases"]
    outcomes = Counter(x["status"] for x in rows.values())
    total = sum(x["rows"] for x in report["plots"].values())
    comparisons = report["contrasts"]
    changes = [x["biggest_shift_fs"] for x in comparisons.values() if x["eligible"]]
    return {
        "outcomes": dict(outcomes),
        "rows": total,
        "solver_recovery": sum(x["solver"] for x in report["plots"].values()),
        "eligible": len(changes),
        "guards": sum(r["qualified"] for r in rows.values()),
        "max_movement_fs": max(changes, default=None),
        "unstable": [k for k, v in comparisons.items() if not v["stable"]],
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw", action="store_true")
    p.add_argument("--create", action="store_true")
    p.add_argument("--fetch", action="store_true")
    a = p.parse_args()
    print(summary(load(a.raw or a.fetch or a.create, a.fetch, a.create)))
