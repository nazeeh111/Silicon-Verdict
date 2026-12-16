"""Recalculate every plotted decision from original, supplemental and unseen inputs."""

import argparse
import csv
import gzip
import io
import json
from collections import Counter
from fractions import Fraction
from hashlib import sha256
from itertools import product
from math import isclose
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs/lab/trials.js"
BASE = "benchmark/budget/records/"
NEXT = "benchmark/gain/records/"
SPLIT = "benchmark/split/records/"
SOURCES = {}


def check(cond, msg):
    if not cond:
        raise ValueError(msg)


def contents(name):
    raw = (ROOT / name).read_bytes()
    SOURCES[name] = sha256(raw).hexdigest()
    return raw


def obj(name):
    return json.loads(contents(name))


def rows(name):
    return list(csv.DictReader(io.StringIO(contents(name).decode())))


def number(text):
    return int(text) if text else None


def circuit_costs(name):
    groups = {}
    for row in rows(name):
        batch = groups.setdefault(row["task"], {})
        slot = row["method"]
        check(slot not in batch, "duplicate task slot")
        a, b = number(row["left"]), number(row["right"])
        peak = max(a, b) if a and b else None
        check(peak == number(row["target"]), "inconsistent orientation")
        batch[slot] = {
            "ideal": int(row["mapped_fs"]),
            "left": a,
            "right": b,
            "period": peak,
            "flags": int(row["mapped_limits"]),
            "rtl": row["rtl"],
            "graph": row["mapped"],
            "fpga": int(row["route_ps"]),
            "ticks": int(row["ticks"]),
        }
    return groups


def cases(name):
    extension = name == "extension"
    gain = name in ("gain", "extension")
    if extension:
        path = SPLIT + "costs.csv"
        report = obj(SPLIT + "result.json")
        plans = {"tasks": {}}
        expected = obj(SPLIT + "programs.json")
        check(
            SOURCES[SPLIT + "programs.json"] == report["sources"], "program identities"
        )
        for side in ("north", "south"):
            f = SPLIT + side + "/partners.json"
            picks = obj(f)
            check(
                picks["approved"] is picks["physical"] is False
                and report["decisions"][side] == SOURCES[f]
                and picks["ledger"] == report["sources"]
                and set(picks["cases"]) == set(expected["cohorts"][side])
                and not (plans["tasks"].keys() & picks["cases"].keys()),
                "different prospective choices",
            )
            plans["tasks"].update(picks["cases"])
        summary = report["scores"]
        series = summary["records"]
        count = 88
        check(
            summary["primary"] == "split_minus_learned"
            and len(plans["tasks"]) == count,
            "extension scope",
        )
    elif gain:
        path = NEXT + "costs.csv"
        report = obj(NEXT + "result.json")
        plans = obj(NEXT + "decisions.json")
        check(
            report["decisions"] == SOURCES[NEXT + "decisions.json"], "unknown decisions"
        )
        summary = report["scores"]
        series = summary["records"]
        count = 32
    else:
        old = name == "initial"
        path = BASE + ("outcomes.csv" if old else "blue/repeat/complete.csv")
        report = obj(BASE + ("holdout.json" if old else "blue/repeat/sensitivity.json"))
        summary = report["results"]
        series = summary["tasks"]
        count = 88
    frame = circuit_costs(path)
    check(
        report["approved"] is report["physical"] is False
        and len(series) == len(frame) == count,
        "frame identity",
    )
    if gain or name == "repeat":
        check(report["csv"] == SOURCES[path], "different cost sheet")
    result = []
    aggregate = {}
    unique = set()
    for trial in series:
        task = trial["task"]
        check(task not in unique, "reused task")
        unique.add(task)
        options = frame[task]
        check(len(options) == 9, "missing candidate")
        best = min((x["period"] for x in options.values() if x["period"]), default=None)
        complete = all(x["period"] is not None for x in options.values())
        check(
            best == trial["best_available_fs" if gain else "best_fs"]
            and trial["complete"] is complete,
            "missing or wrong best cost",
        )
        policies = {}
        exposed = plans["tasks"][task] if gain else trial["partners"]
        for rule, record in exposed.items():
            a, b = record["partners"] if gain else ("signed", record["second"])
            if extension:
                check(
                    [a, b] == expected["choices"][task]["pairs"][rule]
                    and record["mapped_fs"] == [options[v]["ideal"] for v in (a, b)],
                    "offer changed",
                )
            x, y = options[a], options[b]
            check(
                x["rtl"] != y["rtl"] and (extension or a == "signed"),
                "repeat source",
            )
            label = a if x["ideal"] <= y["ideal"] else b
            chosen = options[label]
            booked = trial["policies" if gain else "decisions"]["pair_" + rule]
            check(
                record["select" if gain else "decision"]
                == label
                == booked["choice" if gain else "selected"]
                and chosen["period"] == booked["period_fs" if gain else "target_fs"]
                and chosen["rtl"] == booked["rtl"],
                "different choice",
            )
            regret = booked["regret_pct"]
            if complete:
                amount = 100 * Fraction(chosen["period"] - best, best)
                check(isclose(float(amount), regret, abs_tol=1e-10), "bad regret")
                aggregate.setdefault(rule, []).append(amount)
            else:
                check(regret is None, "unseen task wrongly scored")
            policies[rule] = {"partner": b, "selection": label}
            if extension:
                policies[rule]["members"] = [a, b]
        result.append(
            {
                "task": task,
                "best": best if complete else None,
                "options": options,
                "policies": policies,
            }
        )
    for k, v in aggregate.items():
        policy = summary["policies"]["pair_" + k]
        target = (
            policy["conditional_mean_pct"]
            if gain
            else policy["complete_cases"]["mean_pct"]
        )
        check(isclose(float(mean(v)), target, abs_tol=1e-10), "study mean")
    return result


def transfer():
    items = rows("asic/mixed/records/contrasts.csv")
    catalog = obj("bench/mixed/catalog.json")
    out = []
    for x in items:
        fields = [number(x[k + "_fs"]) for k in ("a0", "a1", "b0", "b1")]
        gap = number(x["delta_fs"])
        if x["status"] == "complete":
            check(max(fields[:2]) - max(fields[2:]) == gap, "copy difference")
        else:
            check(gap is None and None in fields, "missing lane")
        family = x["family"]
        command = x["case"]
        case = catalog[x["layout"]]["vectors"][
            family + "-" + ("target" if command == "worst" else command)
        ]
        r = {
            k: x[k]
            for k in (
                "layout",
                "family",
                "case",
                "corner",
                "first",
                "second",
                "forecast",
                "winner",
                "status",
            )
        }
        out.append(
            dict(
                r,
                periods=fields,
                delta=gap,
                control=int(x["control_fs"]),
                cost=number(x["loss_fs"]),
                paired=number(x["pair_gap_fs"]),
                cross=number(x["cross_gap_fs"]),
                lanes=case["lanes"],
                states=case["states"],
                target=case["bit"],
                launch=case["launch"],
            )
        )
    check(
        Counter(x["status"] for x in out) == {"complete": 105, "unresolved": 15},
        "coverage",
    )
    return out


def coordinates(transfers):
    result = {}
    for layout in ("mixed", "swapped"):
        root = "asic/mixed/records/" + layout + "/"
        plate = obj(root + "placement.json")
        proof = obj(root + "result.json")
        check(
            plate["physical"] is plate["approved"] is False
            and plate["geometry"] == proof["release"]["gds_sha256"]
            and plate["layout"] == layout
            and plate["logic"] == len(plate["cells"])
            and plate["units"] == "nm",
            "unknown floorplan",
        )
        for row in transfers:
            if row["layout"] != layout or row["case"] == "worst":
                continue
            paths = plate["paths"][row["case"]]
            for lane, t in zip(row["lanes"], row["periods"], strict=True):
                steps = paths[lane]
                check((steps is None) == (t is None), "unmatched path")
                if steps:
                    check(
                        all(plate["cells"][j][4] == lane for j in steps)
                        and all(
                            plate["cells"][steps[j]][5] is not None for j in (0, -1)
                        ),
                        "ambiguous endpoint",
                    )
        result[layout] = plate
    return result


def commands():
    p = "asic/orders/"
    choices = json.loads(gzip.decompress(contents(p + "sealed.json.gz")))
    answers = obj(p + "records/answers.json")
    read = rows(p + "records/orders.csv")
    table = {(v["id"], v["forecast"]): v for v in read}
    check(
        len(table) == len(read) == 864 and answers["coverage"] == {"exact": 6036},
        "timing rows",
    )
    output = []
    for row in choices["cases"]:
        timing = []
        for place, c in product(("mixed", "swapped"), ("ff", "tt", "ss")):
            panel = [choices["paths"][place][q] for q in row["paths"][place]]
            t = [answers["results"][place][q["scripts"][c]]["fs"] for q in panel]
            timing.extend([t[::2], t[1::2]])
        plans = {}
        for policy, f in row["forecast"].items():
            x = table[row["id"], policy]
            penalties = [sum(j[i] - min(j) for j in timing) for i in (0, 1)]
            for k, s in (("original", "winner"), ("lead", "lead")):
                check(
                    f[s] == int(x[k]) and penalties[f[s]] == int(x[k + "_loss_sum_fs"]),
                    "local excess",
                )
            plans[policy] = {
                k: f[k]
                for k in ("winner", "lead", "last", "score", "tie", "headroom", "leads")
            }
        f = row["family"]
        output.append(
            {
                "id": row["id"],
                "kind": row["group"],
                "family": f,
                "states": row["command"][f],
                "bit": row["command"][f + "_bit"],
                "times": timing,
                "rules": plans,
                "headroom": int(x["headroom_fs"]),
                "signature": x["script_set"],
            }
        )
    return output


def loads():
    base = "manufacturing/loading/records/"
    result = {}
    for key in ("mixed", "swapped"):
        p = base + key
        report = obj(p + "-summary.json")
        ref = obj(p + "-exact.json")
        cert = gzip.decompress(contents(p + ".json.gz"))
        check(
            report["layout"] == ref["layout"] == key
            and report["certificate"] == sha256(cert).hexdigest()
            and report["physical"]
            is report["approved"]
            is ref["physical"]
            is ref["approved"]
            is False,
            "circuit inputs",
        )
        groups = sorted(report["groups"])
        nets = {}
        for row, exact in zip(
            rows(p + "-signals.csv"), rows(p + "-exact.csv"), strict=True
        ):
            net = row["signal"]
            check(
                net == exact["signal"]
                and net not in nets
                and all(ch in "_[]." or ch.isascii() and ch.isalnum() for ch in net),
                "net identity",
            )
            values = [
                Fraction(exact[k + "_fraction"]) for k in ("bare", "filler", "change")
            ]
            before, after, change = values
            check(
                after - before == change
                and int(row["filler_change_lo"])
                <= change
                <= int(row["filler_change_hi"]),
                "wrong change",
            )
            record = {
                "sets": [g for g in groups if int(row[g])],
                "original": exact["original"],
                "delta": float(change),
                "window": [int(row["filler_change_" + n]) for n in ("lo", "hi")],
            }
            for case, value in zip(("bare", "filler"), values[:2], strict=True):
                x, y = (int(row[case + "_" + col]) for col in ("cut", "grounded"))
                a, b = (int(row[case + "_" + col]) for col in ("lo", "hi"))
                check(x <= a <= value <= b <= y, "invalid bracket")
                record[case] = [x, y, float(value)]
            nets[net] = record
        check(len(nets) == report["selected_signals"] == ref["signals"], "net count")
        for group in groups:
            signs = Counter(
                "lower" if r["delta"] < 0 else "higher" if r["delta"] else "equal"
                for r in nets.values()
                if group in r["sets"]
            )
            check(dict(signs) == ref["groups"][group]["sign"], "incorrect direction")
        result[key] = {
            "wires": nets,
            "groups": groups,
            "unresolved": report["unresolved"],
        }
    return result


def stored():
    path = "characterization/words/"
    old = obj(path + "prior.json")
    check(old["physical"] is old["approved"] is False, "wrong evidence")
    result = {"anchors": old["comparisons"], "plan": {}, "extra": None}
    for row in obj(path + "schedule.json"):
        result["plan"].setdefault(row["corner"], {})[row["key"]] = row["ps"]
    file = path + "records/result.json"
    if (ROOT / file).is_file():
        new = obj(file)
        check(
            new["physical"] is new["approved"] is False
            and new["controls"] == SOURCES[path + "prior.json"]
            and new["schedule"] == SOURCES[path + "schedule.json"],
            "wrong registered grid",
        )
        result["extra"] = new["results"]
    return result


def pulse_checks():
    """Retain bit-level ambiguity and the denominators used by the published readers."""
    path = "characterization/aliases/records/"
    table = obj(path + "index.json")
    result = obj(path + "findings.json")
    exported = rows(path + "readback.csv")
    check(
        result["index"] == SOURCES[path + "index.json"]
        and result["csv"] == SOURCES[path + "readback.csv"]
        and result["physical"] is result["approved"] is False
        and len(exported) == 192,
        "one-tile receipt mismatch",
    )
    groups = {}
    for r in exported:
        mode, trial, key = r["mode"], r["case"], r["level"]
        who = table[mode][trial + "-" + key]
        outcome = result["layouts"][mode][trial]["points"][key]
        dest = groups.setdefault(mode, {}).setdefault(trial, {})
        if key not in dest:
            a, q = int(r["a"]), int(r["preload"])
            launch = (21 * a + 25 * q) % 256
            dest[key] = {
                "ps": int(r["period_ps"]),
                "run": r["run"],
                "a": a,
                "q": q,
                "launch": launch,
                "goal": (21 * a + 25 * launch) % 256,
                "qualified": outcome["qualified"],
                "unknown": who["differences"],
                "veto": sorted(
                    {n for report in who["controls"] for n in report["controls"]}
                ),
                "lanes": [],
            }
        item = dest[key]
        lane = int(r["lane"])
        j = lane - 6
        value = who["observed"]["bytes"][j]
        probe = who["observed"]["bit"][j]
        check(
            j == len(item["lanes"])
            and value == outcome["raw_bytes"][j]
            and str(who["run"]) == r["run"]
            and item["goal"] == int(r["expected"])
            and (str(value) if value is not None else "") == r["observed"]
            and outcome["qualified"] == who["valid"],
            "one-tile read alignment",
        )
        item["lanes"].append(
            {
                "id": lane,
                "method": r["method"],
                "value": value,
                "probe": probe,
                "bit": outcome["bit"][j],
                "byte": outcome["bytes"][j],
            }
        )
    check(sum(len(p) for g in groups.values() for p in g.values()) == 24, "pulse grid")
    prefix = "characterization/width/records/"
    width = obj(prefix + "result.json")
    primary = obj("characterization/words/records/result.json")
    check(
        width["physical"] is width["approved"] is False
        and width["comparison"]["primary"] == "supported"
        and width["comparison"]["complete"]
        and width["comparison"]["guards"] == {"half": True, "fixed": True},
        "incomplete width comparison",
    )
    old = {v["ps"]: v for v in primary["results"]["tt"]["points"].values()}
    levels = {}
    for arm in ("fixed", "half"):
        newer = {x["ps"]: x for x in width["new"][arm].values()}
        for key, row in width["comparison"]["observations"][arm].items():
            p = int(key)
            point = newer[p] if p in newer else old[p]
            check(not point["flags"], "unqualified pulse")
            records = point["measurements"]
            values = [row["bytes"][str(i)] for i in range(10, 14)]
            for m in records.values():
                check(
                    [m["reads"][str(i)] for i in range(10, 14)]
                    == [[v, v] for v in values],
                    "bad storage",
                )
            levels.setdefault(key, {})[arm] = {
                "period": p,
                "width": 850 if arm == "fixed" else p / 2,
                "values": values,
                "run": point["run"],
                "previous": p not in newer,
                "pin": {
                    k: {
                        "period": v["pin"]["period_fs"],
                        "highs": v["pin"]["highs_fs"],
                        "low": v["pin"]["low_fs"],
                        "wrong": v["wrong"],
                    }
                    for k, v in records.items()
                },
            }
    check(
        len(levels) == 7 and levels["1700"]["fixed"] == levels["1700"]["half"],
        "shared input",
    )
    return {
        "aliases": groups,
        "rail": result["rail"],
        "levels": levels,
        "conditions": result["conditions"],
        "width": {
            k: width["comparison"][k]
            for k in (
                "lane_brackets_ps",
                "residual_ps",
                "word_only_open_ps",
                "max_abs_pin_change_fs",
            )
        },
    }


def payload():
    SOURCES.clear()
    original = cases("initial")
    repeat = cases("repeat")
    changes = []
    for a, b in zip(original, repeat, strict=True):
        check(a["task"] == b["task"] and a["policies"] == b["policies"], "new cohort")
        for key in a["options"]:
            if a["options"][key] != b["options"][key]:
                changes.append([a["task"], key])
    check(changes == [["k33x49", "digits"]], "unexpected substitute")
    extension = (
        cases("extension") if (ROOT / (SPLIT + "result.json")).is_file() else None
    )
    transfers = transfer()
    extra = cases("gain") if (ROOT / (NEXT + "result.json")).is_file() else None
    return {
        "physical": False,
        "approved": False,
        "costs": repeat,
        "incomplete": changes[0],
        "gain": extra,
        **({"extension": extension} if extension else {}),
        "transfer": transfers,
        "placement": coordinates(transfers),
        "commands": commands(),
        "stored": stored(),
        "pulses": pulse_checks(),
        "loading": loads(),
        "inputs": dict(SOURCES),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    record = payload()
    x = json.dumps(
        record, allow_nan=False, separators=(",", ":"), ensure_ascii=True
    ).replace("<", "\\u003c")
    body = ("window.SV_TRIALS = " + x + ";\n").encode()
    if args.write:
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT.write_bytes(body)
    check(body == OUTPUT.read_bytes(), "regenerate the study data")
    print("Verified", len(record["inputs"]), "source files", len(body), "bytes")
