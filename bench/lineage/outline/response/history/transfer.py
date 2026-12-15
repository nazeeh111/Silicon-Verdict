"""Check whether the six fixed decisions survive a change of STA builds."""

import argparse
import json
from decimal import Decimal
from itertools import product

from asic.recurrence import archives
from manufacturing.records import digest, formatted, require

from ....stored import check as stored
from ....stored import inventory
from .. import intervals, run, study
from .. import probe as base
from . import audit, paired, textlimits
from . import probe as p

RECORD = (
    "49496130728",
    "5c342b15ea112e4e8b91ba3880a46ea76b199d62",
    "a016ef7b35ed351908474eb0fc30873f676f88fa",
    "1e686d1f4c38ce0c08c5b3d307e5d2c04d088b3d5cec980154ea5d0d86eb6dd5",
)
SCRIPTS = "cb34eb722b1e616e76e8035d92d8977a6f5137c2fa47b867ffc6ef719c5b383c"
ROOT = p.HERE / "paired-records"
OUTPUT = ROOT / "summary.json"
SAMPLES = ROOT / "samples.json"
SAMPLE_HASH = "6dd0335f7b209d905d17bce9255e335e1ae03b317dcc622e5fda6535365ecf7a"
HASH = "38866da2292dafaa315cf904b31bb168985da614defb81429994930b7771d2e9"
PREFIX = audit.original.PREFIX + "pinbuilds/"
NAMES = [v + "/execution.json" for v in p.VERSIONS]
LABELS = [v + "/" + n for v, n in product(p.VERSIONS, p.NETWORKS)]
KEYS = ("0/0", "0/25", "0/50", "250/0", "250/25", "250/50")
CORNERS = intervals.CORNERS


def check(data, meta):
    manifest = archives.check(meta, paired.STAGE)
    rid, sha, head, seal = RECORD
    require(
        meta["pin"] == {"run": rid, "commit": sha, "manifest_sha256": seal}
        and digest(formatted(manifest)) == seal
        and manifest["head_sha"] == head
        and set(manifest["files"])
        == {PREFIX + name for name in [*NAMES, *(s + ".json" for s in LABELS)]}
        and data.keys() == set(NAMES)
        and digest(formatted(paired.roster())) == SCRIPTS,
        "different timing archive",
    )
    for version in p.VERSIONS:
        name = version + "/execution.json"
        item = data[name]
        require(
            digest(formatted(item)) == manifest["files"][PREFIX + name]
            and item
            == {
                "plan": paired.PLAN,
                "physical": False,
                "decision": "HOLD",
                "approved": False,
                "inputs": base.PIN,
                "version": version,
                "image": p.p.IMAGE,
                "detailed_sta": study.BINARY,
                "query_sha256": SCRIPTS,
                "warnings": {n: {} for n in p.NETWORKS},
            },
            "execution inputs or diagnostics",
        )


def mode(key, query):
    _, script, c = query
    kind = "max" if " -path_delay max " in script else "min"
    require(
        digest(script.encode()) == key
        and c in CORNERS
        and script.count(" -path_delay " + kind + " ") == 1,
        "query changed",
    )
    return kind


def extract(files, queries):
    raw, old = archives.read(
        base.STAGE, ["execution.json"], prefix=study.PREFIX, root=study.ROOT
    )
    study.pin(old, raw["execution.json"])
    retained = json.loads(SAMPLES.read_bytes())
    reports = {}
    for label in LABELS:
        version, name = label.split("/")
        fields = run.unpack(json.loads(files[PREFIX + label + ".json"]))
        require(set(fields) == {"json", "text"}, "report pair")
        coded, text = json.loads(fields["json"]), json.loads(fields["text"])
        precise = version == "instrumented"
        require(
            coded.keys() == text.keys() == queries.keys()
            and (
                not precise
                or digest(fields["json"])
                == old["manifest"]["files"][study.PREFIX + name + "-paths.json"]
            ),
            "unmatched report count or reference JSON",
        )
        bounds, errors = {}, []
        for key, query in queries.items():
            desc, _, _ = query
            kind = mode(key, query)
            if name == "nominal" and key == retained[version + "/" + kind]["key"]:
                require(
                    formatted(retained[version + "/" + kind])
                    == formatted(
                        {
                            "key": key,
                            "text": text[key],
                            "report": coded[key],
                            "desc": desc,
                        }
                    ),
                    "changed example report",
                )
            value = textlimits.measured(
                text[key], coded[key], desc, kind, 9 if precise else 4
            )
            if precise:
                primary = stored.report(coded[key], desc, kind)
                require(primary["status"] == "exact", "missing paired observation")
                error = abs(primary["limit_fs"] - value)
                require(
                    error <= textlimits.TOL,
                    "instrumented text disagrees with archived limits",
                )
                errors.append(error)
            bounds[key] = value
        reports[label] = {
            "bounds_fs": bounds,
            "text_sha256": digest(fields["text"]),
            "json_sha256": digest(fields["json"]),
            "max_original_delta_fs": max(errors, default=None),
        }
        print(
            label, len(bounds), "matched paths", max(errors, default=None), flush=True
        )
    return reports


def distribution(query, left, right, which=None):
    shifts = {
        k: left[k] - right[k]
        for k, q in query.items()
        if not which or mode(k, q) == which
    }
    high = max(map(abs, shifts.values()))
    key = min(k for k, t in shifts.items() if abs(t) == high)
    return {
        "n": len(shifts),
        "higher": sum(t > 0 for t in shifts.values()),
        "lower": sum(t < 0 for t in shifts.values()),
        "above_1ps": sum(abs(t) > 1000 for t in shifts.values()),
        "max_abs_fs": high,
        "first_worst": key,
        "mode": mode(key, query[key]),
        "corner": query[key][2],
        "image_fs": left[key],
        "instrumented_fs": right[key],
    }


def roster(reports, design, links, query):
    """Use the same inputs and original decision test for all models."""
    history = audit.OUTPUT.read_bytes()
    require(digest(history) == audit.HASH, "hold census changed")
    recorded = json.loads(history)["minimum_hold_ps"]
    holds, cases = {}, {}
    require(set(reports) == set(LABELS), "missing STA combination")
    for label, report in reports.items():
        v, n = label.split("/")
        hold = {}
        for c in CORNERS:
            values = {Decimal(recorded[f"{n}/{c}/{v}/{o}"]) for o in p.ORDERS}
            require(len(values) == 1 and min(values) > 0, "same-edge control")
            hold[c] = int(min(values) * 1000) - 1
        bounds = report["bounds_fs"]
        require(
            bounds.keys() == query.keys()
            and all(
                type(t) is int and 0 < t < textlimits.PERIOD for t in bounds.values()
            ),
            "missing or invalid signed path",
        )
        pairs = {k: [bounds[t["min"]], bounds[t["max"]]] for k, t in links.items()}
        holds[label] = hold
        design["hold_fs"] = hold
        selection = {}
        for arm, params in design["comparisons"].items():
            require(
                set(params["chosen"])
                == set(params["evaluations"])
                == set(inventory.METHODS),
                "different selectors",
            )
            for m, choice in params["chosen"].items():
                pred = params["evaluations"][m]
                pred["forecast"] = inventory.compare(
                    [pred["sdf"]], design["duty_floor_fs"], hold, pred["order"]
                )
                comparison = stored.trial(design, arm, m, choice, pairs)
                selection[arm + "/" + m] = comparison["limits_fs"]
        require(
            len(selection) == 24 and all(selection.values()), "incomplete selection"
        )
        cases[label] = selection
    return holds, cases


def verify_intersection(summary, singles, edge):
    """Intersect independent per-build feasibility regions for each reserve and radius."""
    for key in KEYS:
        g, r = key.split("/")
        item = summary[g]["uncertainty"][r]
        views = [v[g]["uncertainty"][r] for v in singles]
        ok = all(v["passes"] for v in views)
        intersection = {}
        if ok:
            for c in CORNERS:
                a = max(v["open_fs"][c]["lower_fs"] for v in views)
                b = min(v["open_fs"][c]["upper_fs"] for v in views)
                ok = ok and a < b
                intersection[c] = {
                    "lower_fs": a,
                    "upper_fs": b,
                    "midpoint_twice_fs": a + b,
                    "half_width_twice_fs": b - a,
                }
        require(
            item["passes"] == ok and item["open_fs"] == (intersection if ok else {}),
            "different clock intersection",
        )
        if key == "0/25":
            require(
                ok == all(t["eligible"] for t in edge.values())
                and (
                    not ok
                    or all(
                        all(
                            edge[c][side] == intersection[c][side]
                            for side in ("lower_fs", "upper_fs")
                        )
                        for c in CORNERS
                    )
                ),
                "different primary edges",
            )


def decisions(names, cases, holds, design, anchors):
    floor = design["duty_floor_fs"]
    hold = {c: min(holds[n][c] for n in names) for c in CORNERS}
    outcomes = {}
    fixed = {}
    for arm, params in design["comparisons"].items():
        for method, pred in params["evaluations"].items():
            key = arm + "/" + method
            sdf, order = pred["sdf"], pred["order"]
            sta = {n: cases[n][key] for n in names}
            interval = intervals.edges(sdf, sta, floor, hold, order)
            table = inventory.compare([sdf, *sta.values()], floor, hold, order)
            separate = [
                inventory.compare([sdf, sta[n]], floor, holds[n], order) for n in names
            ]
            verify_intersection(table, separate, interval)
            outcomes[key] = intervals.limits(table, True)
            if arm == intervals.PRIMARY and method in intervals.METHODS:
                for c, edge in interval.items():
                    tag = method + "/" + c
                    point = intervals.fixed(edge, anchors[tag]["period_twice_fs"])
                    fixed[tag] = dict(
                        **point,
                        **edge,
                        width_fs=max(0, edge["upper_fs"] - edge["lower_fs"])
                        if edge["hold_fs"] > 0
                        else 0,
                        extra_pass=point["margin_twice_fs"] > 2 * textlimits.TOL,
                    )
    require(
        len(outcomes) == 24 and set(fixed) == set(anchors) and len(fixed) == 6,
        "decision counts",
    )
    return {
        "eligible_of_24": {k: sum(t[k] for t in outcomes.values()) for k in KEYS},
        "eligible": outcomes,
        "fixed": fixed,
        "success_of_6": sum(t["pass"] for t in fixed.values()),
        "extra_of_6": sum(t["extra_pass"] for t in fixed.values()),
    }


def calculate(reports, context):
    original = study.RESULT.read_bytes()
    require(digest(original) == study.SHA, "different original periods")
    anchors = json.loads(original)["decisions"]["nominal"]["fixed"]
    design, links, query = context
    holds, cases = roster(reports, design, links, query)
    stats = {}
    for n in p.NETWORKS:
        a, b = [reports[v + "/" + n]["bounds_fs"] for v in ("image", "instrumented")]
        stats[n] = {
            key: distribution(query, a, b, None if key == "all" else key)
            for key in ("min", "max", "all")
        }
    samples = SAMPLES.read_bytes()
    require(digest(samples) == SAMPLE_HASH, "sample reports changed")
    for tag, sample in json.loads(samples).items():
        version, kind = tag.split("/")
        name = "nominal"
        k = sample["key"]
        require(
            k == stats[name][kind]["first_worst"]
            and mode(k, query[k]) == kind
            and formatted(query[k][0]) == formatted(sample["desc"])
            and textlimits.measured(
                sample["text"],
                sample["report"],
                query[k][0],
                kind,
                9 if version == "instrumented" else 4,
            )
            == reports[version + "/" + name]["bounds_fs"][k],
            "sample limit mismatch",
        )
    sets = {label: [label] for label in LABELS}
    sets.update({v: [v + "/" + n for n in p.NETWORKS] for v in p.VERSIONS})
    sets["common"] = LABELS
    results = {
        k: decisions(names, cases, holds, design, anchors) for k, names in sets.items()
    }
    for tag, w in results["common"]["fixed"].items():
        rows = [results[n]["fixed"][tag] for n in LABELS]
        require(
            w["margin_twice_fs"] == min(v["margin_twice_fs"] for v in rows)
            and w["lower_fs"] == max(v["lower_fs"] for v in rows)
            and w["upper_fs"] == min(v["upper_fs"] for v in rows)
            and w["hold_fs"] == min(v["hold_fs"] for v in rows),
            "common fixed decision",
        )
    return {
        "plan": paired.PLAN,
        "source": RECORD[-1],
        "prior_hold": audit.HASH,
        "reference": study.SHA,
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "evidence": "digital_model_sensitivity",
        "models": reports,
        "changes": stats,
        "decisions": results,
    }


def replay(raw=False, fetch=False, write=False):
    args = {"prefix": PREFIX, "root": ROOT}
    if write:
        require(
            (raw or fetch) and not OUTPUT.exists(),
            "only first raw calculation can retain results",
        )
        meta, files = archives.seal(*RECORD[:2], paired.STAGE)
        data = {k: json.loads(files[PREFIX + k]) for k in NAMES}
    else:
        data, meta = archives.read(paired.STAGE, NAMES, **args)
    check(data, meta)
    context = base.roster()
    if not write:
        body = OUTPUT.read_bytes()
        require(digest(body) == HASH, "different build comparison")
        models = json.loads(body)["models"]
        if raw or fetch:
            files = archives.raw(meta, paired.STAGE, fetch)
    if raw or fetch:
        fixed, nets = base.payload(fetch)
        require(
            digest(formatted(base.provenance(fixed, nets))) == base.PIN,
            "input networks changed",
        )
        models = extract(files, context[2])
    result = calculate(models, context)
    report = formatted(result)
    if write:
        for version in p.VERSIONS:
            (ROOT / version).mkdir(exist_ok=True, parents=True)
        archives.retain(meta, paired.STAGE, files, NAMES, **args)
        with OUTPUT.open("xb") as out:
            out.write(report)
    else:
        require(body == report, "different clock decisions")
    print(digest(report), "HOLD")
    for name, entry in result["decisions"].items():
        print(name, entry["success_of_6"], entry["extra_of_6"], entry["eligible_of_24"])
    for k, x in result["decisions"]["common"]["fixed"].items():
        print(
            k,
            x["period_twice_fs"] / 2000,
            x["margin_twice_fs"] / 2000,
            x["width_fs"] / 1000,
            x["binding"],
            x["lower_sources"],
            x["upper_sources"],
        )
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for arg in ("fetch", "raw", "write"):
        cli.add_argument("--" + arg, action="store_true")
    replay(**vars(cli.parse_args()))
