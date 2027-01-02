"""Recheck the transfer from the public policy exports and original measurements."""

import argparse
import csv
import hashlib
import json
from collections import defaultdict
from fractions import Fraction as F
from pathlib import Path

from . import challenge, data, guard, study
from .data import require

HERE = Path(__file__).resolve().parent
PINS = {
    "menus": "8e9bb81e3707e6dde64a10123af03bcbd641856df1c09d65a278df8c65cf2f0f",
    "predictions": "da1fc9f71fac32a6d3f127edcd34adb92e859ce936cb85cfb977003fda39bb07",
    "test": "c413ab48583c07f3469a00a5ab39aa816c54fb426b30d7a6ed1c7db020b58fb3",
}
METHODS = ("adaptive", "fixed", "greedy", "untested")


def rows(name):
    path = challenge.BASE / (name + ".csv")
    require(
        hashlib.sha256(path.read_bytes()).hexdigest() == PINS[name], "archive input"
    )
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def evaluate():
    locked = data.load(HERE / "challenge.json")
    require(
        data.digest(locked)
        == "664ced75ccdda39d4b0566fefc3c82f542309d6f9594607cd5a461278287a4f9",
        "decision change",
    )
    counts = defaultdict(list)
    actual = {}
    for row in rows("test"):
        key = tuple(int(row[k]) for k in ("dut", "vdd", "vbbn", "vbbp"))
        require(row["status"] == "ok" and key not in actual, "status")
        actual[key] = abs(F(row["vdd_current"])) / (F(row["frequency"]) ** 2)
    meta = rows("menus")
    for row in rows("predictions"):
        if row["rule"] != "ridge":
            continue
        idx, dut = int(row["id"]), int(row["dut"])
        menu = meta[idx]
        require(int(menu["id"]) == idx, "row order")
        arm = menu["panel"]
        key = f"{arm}.{idx}.{dut}"
        v = [
            actual[
                dut,
                int(menu["supply"]),
                int(menu["x" + str(i)]),
                int(menu["y" + str(i)]),
            ]
            for i in range(4)
        ]
        centers = [round(F(row["y" + str(i)]) + 10**9) for i in range(4)]
        fits = all(
            (19 * x + 1) * v[j] <= (21 * y - 1) * v[i]
            for i, x in enumerate(centers)
            for j, y in enumerate(centers)
        )
        opts = [(0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3)]
        results = {}
        for method in METHODS:
            limit, tree = locked[key][method]
            used = set()
            while tree and "test" in tree:
                u = tree["test"]
                require(u not in used and len(used) < 2, "cost")
                used.add(u)
                left, right = opts[u]
                tree = tree["branches"][0 if v[left] <= v[right] else 1]
            require(tree is not None, "transcript requires abstention")
            i = tree["choose"]
            r = max(v[i] / other for other in v)
            require(not fits or r <= F(limit), "false bound in model")
            results[method] = [str(r - 1), r > F(limit)]
        counts[arm].append((key, fits, results))
    scored = challenge.evaluate(locked)
    for name, group in counts.items():
        table = scored[name]
        require(
            len(group) == table["n"] == 340
            and sum(t[1] for t in group) == table["in_model"],
            "support",
        )
        for method in METHODS:
            q = table[method]
            losses = [F(t[2][method][0]) for t in group]
            require(
                q["mistakes"] == sum(x != 0 for x in losses)
                and q["overruns"] == sum(t[2][method][1] for t in group)
                and study.pct(sum(losses) / len(losses)) == q["mean_common_pct"]
                and study.pct(max(losses)) == q["worst_pct"],
                "scores",
            )
        table["overrun_cases"] = [t[0] for t in group if t[2]["adaptive"][1]]
        table["adaptive_vs_fixed"] = [
            sum((F(t[2]["adaptive"][0]) < F(t[2]["fixed"][0])) for t in group),
            sum((F(t[2]["adaptive"][0]) > F(t[2]["fixed"][0])) for t in group),
        ]
    return scored


def readings():
    import gzip

    table = json.loads(gzip.decompress((HERE / "cases.json.gz").read_bytes()))
    out = []
    for name, r in table.items():
        if not name.endswith(".separate"):
            continue
        a = F(r["results"]["adaptive"]["ratio"])
        m, u = F(r["meter"]["square"]), F(r["loss"]["square"])
        out.append((a * a, m, u))
    require(len(out) == 37, "meter coverage")
    return {
        "better": sum(m < a for a, m, u in out),
        "tie": sum(m == a for a, m, u in out),
        "worse": sum(m > a for a, m, u in out),
        "loss_matters": sum(u > m for a, m, u in out),
    }


def verify_devices():
    # A complete winner on every setting makes realized gains unidentifiable.
    issued = data.load(HERE / "devices.json")
    require(
        data.digest(issued)
        == "831382fc9e94f25678ba6755a6d89244a2b1b17b51538e64fe9d8ef96a311942",
        "device decisions",
    )
    obs = study.table("test")
    models = dict(study.inputs("devices"))
    require(set(models) == set(issued), "device coverage")
    for name, p in models.items():
        readings = obs[tuple(map(int, name.split(".")[1:]))]
        values = [1 / F(readings[j]["frequency"]) for j in range(6, 11)]
        require(data.digest(p) == issued[name]["model"], "different forecasts")
        require(
            all(
                study.evaluate(issued[name][method][1], p, values) == 0
                for method in METHODS
            ),
            "nonzero loss",
        )
        require(
            max(
                (20 + 19 * b) / y
                for [(_, b)], y in zip(p["lines"], values, strict=True)
            )
            <= min(
                (20 + 21 * b) / y
                for [(_, b)], y in zip(p["lines"], values, strict=True)
            ),
            "unsupported",
        )
    return len(issued)


def fallback():
    out = {}
    for key, p in study.inputs("routes"):
        if len(p["names"]) != 4:
            continue
        d = guard.plan(p)
        guard.verify(p, d)
        out[key] = d
    return out


def score_guards():
    panels = defaultdict(list)
    costs = {
        (r["dut"], r["vdd"], r["vbbn"], r["vbbp"]): abs(F(r["vdd_current"]))
        / F(r["frequency"]) ** 2
        for r in challenge.read("test")
    }
    menus = {r["id"]: r for r in challenge.read("menus")}
    for name, p in challenge.models():
        arm, k, d = name.split(".")
        menu = menus[k]
        values = [
            costs[d, menu["supply"], menu["x" + str(i)], menu["y" + str(i)]]
            for i in range(4)
        ]
        cert = guard.plan(p)
        guard.verify(p, cert)

        def bit(idx, vals=values, tests=p["tests"]):
            return int(vals[tests[idx][0]] > vals[tests[idx][1]])

        answers = [bit(t) for t in cert["tests"]]
        u = guard.final(p, cert["tests"], answers)
        selected = p["tests"][u][bit(u)]
        require(
            values[selected] / min(values) <= F(cert["fallback"]), "third trial failed"
        )
        panels[arm].append(values[selected] != min(values))
    return {
        arm: {"n": len(items), "strict_misses": sum(items)}
        for arm, items in panels.items()
    }


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--build", action="store_true")
    a.add_argument("--guard", action="store_true")
    c = a.parse_args()
    if c.guard:
        info = score_guards()
        print(info)
        out = HERE / "third.json"
    else:
        info = {
            "challenger": evaluate(),
            "device_menus": verify_devices(),
            "readings": readings(),
        }
        print(json.dumps(info, indent=2), flush=True)
        info["guard"] = fallback()
        out = HERE / "audit.json"
    if c.build:
        data.save(out, info)
    require(out.read_bytes() == data.raw(info), "audit drift")
    print(out.name, data.digest(info))
