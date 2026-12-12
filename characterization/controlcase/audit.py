"""Verify all reference requests, thresholds, successor masks and selected tests."""

import argparse
import json

from characterization.crossmap import audit as base
from characterization.crossmap.independent import (
    ARMS,
    FULL,
    IMAGES,
    evaluate,
    expect,
    mask_hash,
    population,
    read_net,
    sha,
    verify,
)
from characterization.paired.replay import simulate, tests
from characterization.toggle.run import prepare_query
from manufacturing.records import REPOSITORY, formatted, tree

from .paths import HERE, LANES, PLAN, ROOT

SOURCE = "a36c2b060227784146453520d9e4fad3e5236b38"
EVIDENCE = "c1ef5b133496a84cd75008063471399f88c65f45"
MANIFEST = "0e503d774b6f0aa7e03ddde1c808f8719318eb5f5037ee7beca0d84301cb239f"
RUN = "49015922425"


def reports(bank):
    measurements = bank["measurements"]
    times = {}
    queries = set()
    for k, p in bank["paths"].items():
        expect(
            sha(formatted(p)) == k and p["lane"] in LANES and p["output"] == 0,
            "unexpected reference path",
        )
        times[k] = {}
        for c in base.CORNERS:
            h = sha(prepare_query(p, c).encode())
            raw = bank["reports"][h]
            lead = base.pin_lead(raw, p)
            expect(
                measurements[h]
                == {
                    "status": "exact",
                    "required_fs": lead,
                    "report_sha256": sha(raw.encode()),
                },
                "wrong reference timing",
            )
            queries.add(h)
            lo, hi = p["timing"][c]["lead_ps"]
            expect(base.fs(lo) <= base.fs(hi), "reference interval")
            times[k][c] = (lead, base.fs(hi))
    expect(
        queries == bank["reports"].keys() == measurements.keys() and len(queries) == 18,
        "reference census",
    )
    return times


def parity(value):
    """The two least significant bits are sufficient here. Verify, never assume."""
    expect(value in (0, 1, 256, 257), "bad parity representative")
    a = population(0).before
    b = population(8).before
    return (a if value & 1 else FULL ^ a) & (b if value & 256 else FULL ^ b)


def thresholds(s, raw):
    evaluated = {m: reports(raw[m]) for m in IMAGES}
    seen = {m: set() for m in IMAGES}
    limits = {}
    for group, ceil in zip(s["groups"], s["ceilings_fs"], strict=True):
        w = group["word"]
        expect(
            w not in limits
            and group["words"] == 16384
            and group["sha256"] == mask_hash(parity(w)),
            "wrong parity class",
        )
        expected = {}
        for m in IMAGES:
            paths = raw[m]["paths"]
            keys = group[m]
            expect(
                tuple(paths[k]["lane"] for k in keys) == LANES,
                "dropped or wrong reference",
            )
            seen[m].update(keys)
            expected[m] = {}
            for j, label in enumerate(("conditional", "sdf_upper")):
                expected[m][label] = {
                    c: max(evaluated[m][k][c][j] for k in keys) for c in base.CORNERS
                }
        expect(ceil == expected, "must apply slowest reference at each corner")
        limits[w] = (group, ceil)
    expect(
        len(limits) == 4 and all(seen[m] == raw[m]["paths"].keys() for m in IMAGES),
        "reference inventory",
    )
    return limits


def compact(s, rows, previous, raw):
    expect(
        s["schema"] == "sv-fixed-references-v1"
        and s["evidence"] == "post_transfer_asic_models"
        and s["authorized"] is s["prospective"] is s["physical"] is False
        and s["unchanged_transfer_successes"] == 0
        and s["threshold_fs"] == 50_000
        and s["original_manifest"] == base.MANIFEST
        and s["plan_sha256"] == PLAN,
        "scope or original outcome",
    )
    expect(
        s["results"].keys() == ARMS.keys()
        and s["gates"].keys() == raw.keys() == IMAGES.keys(),
        "incomplete assessment",
    )
    limits = thresholds(s, raw)
    orig = {m: base.controls(m)[0] for m in IMAGES}
    expect(s["original_controls_fs"] == orig, "wrong static ceiling")
    # In the submitted computation the reference split did not divide any common
    # data case. The optional raw replay verifies this directly on the masks.
    old = base.parse((base.HERE / "scores.csv").read_bytes())
    for prev, r in zip(old, rows, strict=True):
        expect(
            all(r[k] == prev[k] for k in prev if not k.endswith("_control")),
            "changed support or pair margin",
        )
        opt = limits[r["word"] & 257][1]
        for m in IMAGES:
            for z, label in (("", "conditional"), ("sdf_", "sdf_upper")):
                shift = [orig[m][c] - opt[m][label][c] for c in base.CORNERS]
                k = m + "_" + z + "control"
                expect(
                    min(shift) <= r[k] - prev[k] <= max(shift),
                    "impossible control shift",
                )
    for arm in ARMS:
        subset = [r for r in rows if r["arm"] == arm]
        result = {
            key: base.best(subset, key)
            for key in ("joint_score", "sdf", "without_controls")
        }
        earlier = previous["results"][arm]
        result.update(
            classes=len(subset),
            unresolved=0,
            static_best_fs=earlier["joint_score"]["best"]["margin_fs"],
        )
        expect(
            result == s["results"][arm]
            and result["without_controls"] == earlier["without_controls"],
            "wrong optimum",
        )
    for m in IMAGES:
        check = s["gates"][m]
        expect(
            check["netlist_sha256"] == previous["layouts"][m]["netlist"]
            and check["trials"] == 8
            and check["byte_checks"] == 304
            and check["pin_checks"] > 0
            and check["false_pin_rejected"] is True
            and check["physical"] is False
            and check["false_pin"]
            in {p["capture_d"] for p in raw[m]["paths"].values() if p["lane"] == 0},
            "reference mutation",
        )
    return limits


def full(s, limits, refs, rows, previous, fetch, gates):
    src = tree(EVIDENCE, fetch)
    expect(
        all(
            src["audit/" + name] == (HERE / name).read_bytes()
            for name in ("scores.csv", "summary.json", "references.json")
        )
        and sha(src["manifest.json"]) == MANIFEST,
        "published evidence changed",
    )
    data = tree(base.EVIDENCE, fetch)
    expect(
        sha(data["manifest.json"]) == base.MANIFEST
        and all(
            sha(data[k]) == v
            for k, v in json.loads(data["manifest.json"])["files"].items()
        ),
        "original evidence changed",
    )
    classes = json.loads(data["audit/classes.json"])
    controls = {}
    pins = {}
    timing = {}
    for m in IMAGES:
        if fetch:
            tree(IMAGES[m], True)
        controls[m] = evaluate(m, refs[m]["paths"], controls=True)
        pins[m] = json.loads(data["audit/" + m + "-paths.json"])
        timing[m] = base.compare_reports(m, previous["layouts"][m], pins[m], data)
    for w, (group, _) in limits.items():
        for m in IMAGES:
            mask = FULL
            for k in group[m]:
                mask &= controls[m][1][k]
            expect(mask == parity(w), "reference path error")
    checked = verify(classes, pins)
    table = {(r["arm"], r["bit"], r["word"]): r for r in rows}
    benches = {m: {} for m in IMAGES}
    for g in classes:
        arm, bit = g["arm"], g["bit"]
        for cls in g["classes"]:
            w = cls["word"]
            r = table.pop((arm, bit, w))
            group, ceil = limits[w & 257]
            common = FULL
            for m in IMAGES:
                for k in cls[m]:
                    common &= checked[m][1][k]
            expect(
                common & ~parity(w & 257) == 0
                and mask_hash(common) == r["sha256"]
                and common.bit_count() == r["words"],
                "reference split changes population",
            )
            for m in IMAGES:
                for marker, label in (("", "conditional"), ("sdf_", "sdf_upper")):
                    values = base.reduce_terms(
                        m, cls[m], pins[m], timing[m], ceil[m][label]
                    )
                    for effect in ("direct", "challenger", "control"):
                        key = m + "_" + marker + effect
                        expect(r[key] == values[key], "different recomputed margin")
                optimum = s["results"][arm]["joint_score"]["best"]
                if (bit, w) == (optimum["target"], optimum["word"]):
                    benches[m][arm] = {
                        "selected": {
                            "target": bit,
                            "changing_input": 0,
                            "stimulus": optimum["input_bytes"],
                            "paths": [pins[m][k] for k in cls[m]],
                            "control_paths": [refs[m]["paths"][k] for k in group[m]],
                        }
                    }
    expect(not table, "extra row")
    for m in IMAGES:
        layout = {"comparisons": {k: benches[m][k] for k in ARMS}}
        tb, counts = tests("lead", layout)
        receipt = s["gates"][m]
        expect(
            sha(tb.encode()) == receipt["test_sha256"]
            and all(receipt[k] == v for k, v in counts.items()),
            "wrong gate test",
        )
        if gates:
            from characterization.library import verify as check_library

            check_library()
            result = simulate(
                "lead",
                layout,
                read_net(m).encode(),
                ROOT / m / "rerun",
                false_pin=receipt["false_pin"],
            )
            expect(receipt == result, "different gate behavior")


def audit(raw=False, fetch=False, gates=False):
    previous = base.audit()
    b = (HERE / "manifest.json").read_bytes()
    expect(
        sha(b) == MANIFEST and sha((HERE / "plan.md").read_bytes()) == PLAN,
        "untrusted run",
    )
    meta = json.loads(b)
    expect(
        meta["head_sha"] == SOURCE
        and meta["path"] == ".github/workflows/controlcase.yml"
        and meta["html_url"] == REPOSITORY + "/actions/runs/" + RUN
        and meta["conclusion"] == "success",
        "workflow origin",
    )
    docs = {
        k: (HERE / k).read_bytes()
        for k in ("scores.csv", "summary.json", "references.json")
    }
    expect(
        {"audit/" + k: sha(v) for k, v in docs.items()} == meta["files"],
        "archive digest",
    )
    s = json.loads(docs["summary.json"])
    expect(
        sha(docs["scores.csv"]) == s["scores_sha256"]
        and sha(docs["references.json"]) == s["references_sha256"],
        "receipt mismatch",
    )
    rows = base.parse(docs["scores.csv"])
    refs = json.loads(docs["references.json"])
    limits = compact(s, rows, previous, refs)
    if raw or fetch or gates:
        full(s, limits, refs, rows, previous, fetch, gates)
    return s, rows


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw", action="store_true")
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--gates", action="store_true")
    summary, rows = audit(**vars(p.parse_args()))
    print("PASS 36 reference requests and", len(rows), "classes. No device evidence.")
    for m in IMAGES:
        for c in base.CORNERS:
            control = summary["original_controls_fs"][m][c]
            values = [v[m]["conditional"][c] for v in summary["ceilings_fs"]]
            print(
                m,
                c,
                "fixed and conditional range in fs",
                control,
                min(values),
                max(values),
            )
    for arm, d in summary["results"].items():
        print(
            arm,
            d["joint_score"]["best"]["margin_fs"],
            "fs",
            base.tradeoff([r for r in rows if r["arm"] == arm]),
        )
