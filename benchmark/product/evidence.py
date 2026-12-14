"""Read the public product comparison. Recompute from archived EDA files on request."""

import argparse
import csv
import io as streams
import json
import re
import subprocess

from asic.recurrence import archives

from . import acquire, asic, io, issue, rank, timing
from .sources import DATA, GROUPS, LABELS, ROOT, STORE, dump, need, put, sha

PINS = {
    "route": "3f091ba03f934c167d2f41ac1a3849a7cc7c98a0eda8ff31d0bf96c3c3859e1d",
    "screen": "2f5f1cecbc251564837001bf7e4f496b850501ed4de6dc6eb6c0930e2a2969b3",
}
PREFIX = "audit/product/records/"
STAGES = {"screen": ("logic", "mapped"), "route": ("placed",)}


def load(path):
    return json.loads(path.read_bytes())


def receipt(key, admit=False):
    stage = "products-" + key
    lock = DATA / (stage + ".json")
    if admit and key not in PINS:
        print("RECEIPT", key, sha(lock.read_bytes()), flush=True)
    else:
        need(sha(lock.read_bytes()) == PINS[key], "different archive")
    data = load(lock)
    record = archives.check(data, stage)
    names = {
        PREFIX + n
        for step in STAGES[key]
        for n in [step + ".json", *(io.filename(step, l) for l in LABELS)]
    }
    need(
        set(record["files"]) == names
        and len(names) == record["artifacts"][0]["selected"]
        and re.fullmatch(r"sha256:[a-f0-9]{64}", record["artifacts"][0]["digest"]),
        "partial artifact",
    )
    for step in STAGES[key]:
        file = step + ".json"
        need(
            sha((DATA / file).read_bytes()) == record["files"][PREFIX + file],
            "edited report " + file,
        )
    return data


def version(data, key):
    paths = [*issue.INPUTS, issue.SOURCE]
    if key == "route":
        paths.extend(
            [
                issue.BEFORE,
                DATA / "products-screen.json",
                DATA / "logic.json",
                DATA / "mapped.json",
            ]
        )
    for path in paths:
        original = subprocess.check_output(
            [
                "git",
                "show",
                data["manifest"]["head_sha"] + ":" + path.relative_to(ROOT).as_posix(),
            ],
            cwd=ROOT,
        )
        need(original == path.read_bytes(), "different tracked run input " + path.name)


def read(step, prior=None, blobs=None, forms=None):
    summary = load(DATA / (step + ".json"))
    expected = sha(issue.BEFORE.read_bytes()) if step == "placed" else None
    need(
        summary["programs"] == sha(issue.SOURCE.read_bytes())
        and summary["stage"] == step
        and summary["physical"] is summary["approved"] is False
        and summary["before"] == expected
        and sorted(summary["rows"]) == list(LABELS),
        "summary inputs",
    )
    records = summary["rows"]
    out = {}
    for label, item in records.items():
        need(item["success"] is True, "unresolved build " + label)
        if blobs is not None:
            m, files = io.decode(step, label, blobs[PREFIX + io.filename(step, label)])
            fresh = acquire.read(step, label, forms[label], m, files, prior)
            need(dump(fresh) == dump(item), "recovered report differs " + label)
        out[label] = item["observation"]
    return out


def predict(programs, logic, mapped):
    pred = {}
    for k in LABELS:
        q = logic[k]
        a = mapped[k]
        t = q["generic"]
        need(
            programs[k] == q["source"] == a["source"]
            and a["proof"] is True
            and t["transitions"]
            == sum(t["last_changes"].values())
            == q["stimuli"]
            == q["swapped"]
            == q["ice"]["all_inputs"]
            == 65536
            and t["table"] == q["ice"]["table"]
            and q["ice"]["counts"]["SB_DFF"] == 32
            and t["ticks"] == max(t["by_bit"]) == max(map(int, t["last_changes"]))
            and set(q["seeds"]) == {"1", "2", "3"}
            and sorted(s["ps"] for s in q["seeds"].values())[1] == q["route_ps"]
            and a["ideal"]["period_fs"]
            == 20000000 - min(p[0] for p in a["ideal"]["setup"]),
            "screens " + k,
        )
        pred[k] = {
            "source": q["source"],
            "ticks": t["ticks"],
            "route_ps": q["route_ps"],
            "mapped_fs": a["ideal"]["period_fs"],
            "asic": a,
            "fpga": q["ice_sha256"],
            "generic": t["fingerprint"],
        }
    need(
        len({u["ice"]["table"] for u in logic.values()}) == 1
        and pred["direct"]["generic"] != pred["booth"]["generic"],
        "product identity or Booth",
    )
    return rank.freeze(pred)


def save(path, data, create):
    if create and not path.exists():
        put(path, data)
    need(path.read_bytes() == data, "changed filed product report " + str(path))


def bind(key, raw, fetch, admit):
    rec = receipt(key, admit and raw)
    if not raw:
        return None
    version(rec, key)
    return archives.raw(rec, "products-" + key, fetch)


def prior(raw=False, fetch=False, admit=False, record=False, forms=None):
    ledger = issue.check(forms)
    files = bind("screen", raw, fetch, admit)
    fpga = read("logic", blobs=files, forms=forms)
    mapped = read("mapped", blobs=files, forms=forms)
    forecasts = predict(ledger["source"], fpga, mapped)
    save(issue.BEFORE, dump(forecasts), record and raw)
    print(
        sha(issue.BEFORE.read_bytes()),
        forecasts["choices"],
        sum(x["strict"] for x in forecasts["pairs"]),
        "cross-stage disagreements",
        flush=True,
    )
    return forecasts


def outputs(lock, placed):
    data = {}
    details = []
    groups = {m: g for g, v in GROUPS.items() for m in v}
    for k in LABELS:
        p = lock["forecasts"][k]
        need(
            placed[k]["mapped"] == p["asic"]
            and set(placed[k]["sides"]) == set(asic.SIDES),
            "placement identity",
        )
        data[k] = {}
        for s, r in placed[k]["sides"].items():
            warnings = timing.issues(r)
            need(warnings == r["issues"], "different qualification")
            scores = data[k][s] = {}
            for v in rank.VIEWS:
                view = r["views"][v]
                scores[v] = None if warnings else view["period_fs"]
                details.append(
                    {
                        "method": k,
                        "family": groups[k],
                        "orientation": s,
                        "library": v,
                        "source_sha256": p["source"],
                        "ticks": p["ticks"],
                        "fpga_ps": p["route_ps"],
                        "asic_ideal_fs": p["mapped_fs"],
                        "area_um2": p["asic"]["area_um2"],
                        "period_fs": view["period_fs"],
                        "hold_fs": view["hold_fs"],
                        "nets": r["nets"],
                        "area_cells": r["cells"],
                        "issues": " ".join(warnings),
                        "eligible": int(not warnings),
                    }
                )
    result = rank.report(lock, data)
    return result, details


def csv_data(rows):
    file = streams.StringIO()
    w = csv.DictWriter(file, list(rows[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return file.getvalue().encode()


def report(raw=False, fetch=False, admit=False, record=False, forms=None):
    lock = prior(raw, fetch, False, False, forms)
    files = bind("route", raw, fetch, admit)
    placed = read("placed", lock, files, forms)
    result, rows = outputs(lock, placed)
    result["before"] = sha(issue.BEFORE.read_bytes())
    result["routed"] = sha((DATA / "placed.json").read_bytes())
    result["receipts"] = PINS
    save(DATA / "measurements-model.csv", csv_data(rows), record and raw)
    save(DATA / "outcome.json", dump(result), record and raw)
    print(
        result["counts"]["all"]["mapped_fs_to_worse_tt"],
        result["choices"]["complete_table"],
    )
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("prior", "fetch", "raw", "record", "admit"):
        p.add_argument("--" + name, action="store_true")
    a = p.parse_args()
    if a.fetch:
        a.raw = True
    forms = issue.verified(STORE, a.fetch) if a.raw else None
    (prior if a.prior else report)(a.raw, a.fetch, a.admit, a.record, forms)
