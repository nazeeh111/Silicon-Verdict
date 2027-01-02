"""Locate the minimum conflicting measurements in both adaptive overruns."""

import argparse
from fractions import Fraction as Q
from pathlib import Path

from . import challenge, data, diagnose, study
from .data import require

HERE = Path(__file__).resolve().parent


def review():
    audit = data.load(HERE / "audit.json")
    issued = data.load(HERE / "challenge.json")
    models = dict(challenge.models())
    target = audit["challenger"]["reference"]["overrun_cases"]
    menus = {r["id"]: r for r in challenge.read("menus")}
    costs = {
        (r["dut"], r["vdd"], r["vbbn"], r["vbbp"]): abs(Q(r["vdd_current"]))
        / Q(r["frequency"]) ** 2
        for r in challenge.read("test")
    }
    results = {}
    for name in target:
        _, k, d = name.split(".")
        menu = menus[k]
        actual = [
            costs[d, menu["supply"], menu["x" + str(i)], menu["y" + str(i)]]
            for i in range(4)
        ]
        p = models[name]
        labels = p["names"]
        ys = {i: str(y / min(actual)) for i, y in zip(labels, actual, strict=True)}
        report = diagnose.analyze(p, ys, 0)
        require(report["result"] == "HOLD", "unexplained overrun")
        r, node = issued[name]["adaptive"]
        miss = study.evaluate(node, p, actual)
        require(miss > Q(r) - 1, "not an overrun")
        observed = set()
        history = []
        while "test" in node:
            i, j = p["tests"][node["test"]][:2]
            observed.update([labels[i], labels[j]])
            reply = int(actual[i] > actual[j])
            history.append([labels[i], labels[j], "LR"[reply]])
            node = node["branches"][reply]
        action = labels[node["choose"]]
        meters = {i: ys[i] for i in observed}
        results[name] = {
            "model": p,
            "relative_cost": ys,
            "trajectory": history,
            "forecast_choice": action,
            "recorded_best": labels[actual.index(min(actual))],
            "conditional_excess_pct": study.pct(Q(r) - 1),
            "realized_excess_pct": study.pct(miss),
            "full": report,
            "tested_options_only": diagnose.analyze(p, meters, 0) if meters else None,
        }
    return results


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--build", action="store_true")
    doc = review()
    out = HERE / "conflicts.json"
    if cli.parse_args().build:
        data.save(out, doc)
    require(out.read_bytes() == data.raw(doc), "different conflicts")
    for key, r in doc.items():
        print(
            key,
            r["trajectory"],
            r["forecast_choice"],
            r["recorded_best"],
            r["conditional_excess_pct"],
            r["realized_excess_pct"],
            r["full"]["first_compatible_ppm"],
            r["full"]["smallest_conflicts"],
            r["tested_options_only"],
        )
