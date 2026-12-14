"""Write the offline explorer only from the frozen cohort and completed replay."""

import argparse
import hashlib
import json
import re

import checker


def payload():
    analysis = checker.doc("scores")
    initial = checker.doc("before-left")
    late = checker.doc("before-right")
    solutions = checker.doc("certificates")
    sensitivity = checker.doc("sensitivity")
    witness = checker.doc("witness")
    limits = checker.doc("margins")
    follow = checker.doc("remedy-report")
    incomplete = sensitivity["excluded_readings"]
    checker.expect(
        incomplete == [["k27x31", "signed", "right"]], "revisit fault presentation"
    )
    cases = sensitivity["complete_case"]
    physical = checker.doc("adaptive")["groups"]
    observed = {(r["task"], r["method"]): r for r in checker.rows("placements")}
    methods = list(checker.LABELS)
    checker.expect(
        initial["method_order"] == late["method_order"] == methods,
        "presentation labels",
    )
    tasks = []
    illustrated = []
    for name in checker.collation():
        group = [observed[name, k] for k in methods]
        check = solutions[name]
        prior = late["decisions"][name]
        item = {
            "id": name,
            "left": [int(r["left_tt"]) for r in group],
            "right": [int(r["right_tt"]) for r in group],
            "predicted": [int(r["corrected_fs"]) for r in group],
            "status": check["task_status"],
            "unavailable": [
                methods.index(m)
                for t, m, side in incomplete
                if side == "right" and t == name
            ],
            "attempts": [methods.index(m) for m in physical[name]["executed"]],
            "minimum": check["complete"]["minimum"],
            "stability": {
                e: [row[name]["joint_min"], row[name]["robust"]]
                for e, row in limits["records"].items()
                if name in row
            },
        }
        for invalid in item["unavailable"]:
            item["right"][invalid] = None
        checker.expect(
            (not item["unavailable"])
            == (item["status"] == "qualified_model")
            == (name in sensitivity["complete"]),
            "availability differs",
        )
        for k in ("learned", "baseline"):
            item[k] = [methods.index(m) for m in prior[k]]
        if item["learned"][0] != item["baseline"][0]:
            illustrated.append(name)
        tasks.append(item)
    checker.expect(illustrated == ["k13x23"], "decision switch")
    budget = analysis["budget"]
    data = {
        "methods": methods,
        "tasks": tasks,
        "example": illustrated[0],
        "trace": {
            "path": witness["paths"]["_159_:B"],
            "pins": witness["layout"]["pins"],
            "vias": witness["layout"]["vias"],
            "wires": witness["layout"]["wires"],
            "paths": witness["paths"],
            "report": follow["policies"],
        },
        "matched": cases,
        "margins": limits["radius_ps"],
        "stats": {
            "rules": analysis["rules"],
            "minimum": analysis["minimum_calls"],
            "first": budget["baseline"][-1]["calls"],
            "fitted": budget["learned"][-1]["calls"],
            "strict": analysis["full_unique_robust"],
            "status": analysis["status"],
            "switches": analysis["ranking_switches"],
        },
        "source": analysis["right_digest"],
        "analysis": analysis["analysis_digest"],
        "evidence": "asic_model",
        "physical": False,
        "fabrication": False,
    }
    return (
        "const SV_MIRROR = "
        + json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":"))
        + ";\n"
    ).encode()


def asset_links(folder, refresh):
    html = folder / "index.html"
    src = html.read_text()
    expected = src
    for name in ("decision.js", "data.js", "mirror.js", "trace.js", "mirror.css"):
        code = hashlib.sha256((folder / name).read_bytes()).hexdigest()[:12]
        expected, n = re.subn(
            '"' + re.escape(name) + r'(?:\?v=[a-f0-9]{12})?"',
            '"' + name + "?v=" + code + '"',
            expected,
        )
        checker.expect(n == 1, "missing asset link " + name)
    if refresh and src != expected:
        html.write_text(expected)
    checker.expect(
        html.read_text() == expected,
        "stale query keys in mirror/index.html, use --refresh-assets",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--refresh-assets", action="store_true")
    arg = parser.parse_args()
    script = checker.BASE.parents[1] / "docs/mirror/data.js"
    raw = payload()
    if arg.write:
        checker.checks("right")
        with script.open("xb") as stream:
            stream.write(raw)
    checker.expect(script.read_bytes() == raw, "stale view")
    asset_links(script.parent, arg.write or arg.refresh_assets)
    print("PASS 51 functions and 306 paired estimates in the offline view")
