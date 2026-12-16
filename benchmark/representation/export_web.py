"""Build the self-contained explorer inputs from verified diagnostic tables."""

import argparse
import json
import re
from pathlib import Path

import independent as audit

PUBLIC = Path(__file__).resolve().parents[2] / "docs/representation"


def payload():
    data = audit.data("programs")
    groups = {k: data[k] for k in ("sample", "stress")}
    first = audit.data("map")["observations"]
    points = audit.phase_tables(first)
    detail = audit.diagnostic("task-results")
    results = audit.diagnostic("results")
    check = audit.check
    check(
        results["evidence_sha256"] == audit.filehash(audit.REPAIRED / "evidence.json")
        and results["detail_sha256"]
        == audit.filehash(audit.REPAIRED / "task-results.json"),
        "recovery identities",
    )
    pred = audit.data("forecast")["decisions"]
    check(
        audit.filehash(audit.DATA / "forecast.json") == audit.BEFORE,
        "different selections",
    )
    rows = {}
    for task in data["sample"] + data["stress"]:
        if task in detail["excluded"]:
            rows[task] = {
                "issues": [
                    k + " " + ", ".join(items)
                    for k, items in detail["excluded"][task].items()
                ]
            }
            continue
        winner = pred[task]["pick"]["ideal"]
        check(
            pred[task]["pick"]["calibrated"] == winner,
            "display assumes the registered null",
        )
        views = {}
        for corner in audit.C:
            matrix = []
            for m in audit.M:
                key = task + "_" + m
                both = []
                for side in audit.LR:
                    periods = []
                    for changed in audit.V:
                        row = points[changed + "-" + side][key]
                        check(not row["issues"], "invalid layout in visualization")
                        periods.append(audit.period(row["routed"]["views"][corner]))
                    check(all(periods), "missing period")
                    both.append(periods)
                check(
                    max(max(q) for q in both)
                    == detail["qualified"][task][corner]["cost_fs"][m],
                    "period mismatch",
                )
                matrix.append(both)
            views[corner] = matrix
        rows[task] = {"pick": audit.M.index(winner), "views": views}
    return {
        "schema": 1,
        "diagnostic_only": True,
        "physical": False,
        "approved": False,
        "official": "withheld",
        "sha256": results["evidence_sha256"],
        "rows": rows,
        "methods": list(audit.M),
        "groups": groups,
    }


def main(update):
    bundle = payload()
    script = PUBLIC / "data.js"
    page = PUBLIC / "index.html"
    body = (
        "window.SVPresentations="
        + json.dumps(bundle, sort_keys=True, separators=(",", ":"), allow_nan=False)
        + ";\n"
    )
    if update:
        script.write_text(body)
    audit.check(script.read_text() == body, "exported routing data changed")
    html = page.read_text()
    for key in ["../research.css", "plot.css", "data.js", "compare.js"]:
        target = key + "?v=" + audit.filehash(PUBLIC / key)[:12]
        html, n = re.subn(re.escape(key) + r"\?v=[a-f0-9]{12}", target, html)
        audit.check(n == 1, "ambiguous link " + key)
    if update:
        page.write_text(html)
    audit.check(
        page.read_text() == html and "REVISION" not in html,
        "changed assets or missing revision",
    )
    print(len(bundle["rows"]), "filters.", audit.filehash(script), "diagnostics only")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--update", action="store_true")
    main(cli.parse_args().update)
