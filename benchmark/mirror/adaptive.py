"""Run the router lazily using the already committed two-view forecasts."""

import argparse
import json
import traceback
from concurrent.futures import ThreadPoolExecutor

import analysis_lock
import binding
import budget
import engine
import predict
import programs as p
from programs import METHODS, OUT, encoded, require

PLAN = "a8e28a4192e650cbdd04f206485150adc0231b74224a8ca6a7106d7b460abb98"
SEAL = "6a4b442da754cbf25cf485914ff6904e762929722c318b67e070515643baa6c0"


def dispatch(left, orders, get):
    """Only acquire a label when requested. Isolate each strategy's local history."""
    cache = {}
    answer = {}
    for policy in ("baseline", "learned"):
        requested = []

        def lookup(m, asked=requested):
            require(m not in asked, "duplicate charge")
            asked.append(m)
            if m not in cache:
                cache[m] = get(m)
            return cache[m]

        trial = budget.visit(left, lookup, orders[policy], len(left))
        known = {m: cache[m] for m in requested}
        require(
            trial["completed"] == requested and budget.check(left, trial, known) == 0,
            "incomplete decision",
        )
        answer[policy] = trial
    answer["executed"] = list(cache)
    answer["observed_fs"] = cache
    return answer


def plan(data, t):
    first = {m: data["features"][t][m]["left_tt"] for m in METHODS}
    orders = data["decisions"][t]
    return first, orders


def run_task(t, lock):
    left, orders = plan(lock, t)
    checks = {}

    def get(m):
        require(m in METHODS and t in p.TASKS, "invalid job")
        target = OUT / (t + "_" + m + ".json")
        require(not target.exists(), "unplanned route reuse")
        ok = engine.operate((t, m), "right")
        require(ok, "failed acquisition")
        blob = target.read_bytes()
        row = engine.read(blob, t, m, "right")
        side = row.pop("right")
        require(row == engine.prior[t, m] and side["eligible"], "unavailable result")
        checks[m] = {
            "extra_checks": predict.qualifying(side),
            "fingerprint": binding.sha(encoded(side)),
        }
        print("QUERY", t, m, flush=True)
        return side["views"]["tt"]["period_fs"]

    try:
        trial = dispatch(left, orders, get)
    except (ValueError, KeyError, RuntimeError, OSError, AssertionError):
        print("INCOMPLETE", t, traceback.format_exc()[-1500:], flush=True)
        return None
    require(set(checks) == set(trial["executed"]), "query footprint")
    return {**trial, "checks": checks}


def run(repeat):
    require(
        analysis_lock.check() == SEAL and p.hashfile(p.BASE / "adaptive.md") == PLAN,
        "plan changed",
    )
    engine.guard("right")
    if not repeat:
        require(
            not any(
                (p.DATA / name).exists()
                for name in (
                    "right.json",
                    "right-run.json",
                    "scores.json",
                    "certificates.json",
                )
            ),
            "known complete data, use --repeat",
        )
    p.flow.pdk(False)
    prepared = json.loads((p.DATA / "prepare.json").read_bytes())
    require(engine.versions() == prepared["tools"], "wrong tool versions")
    engine.prior = {(row["task"], row["method"]): row for row in prepared["panel"]}
    lock = json.loads((p.DATA / "before-right.json").read_bytes())
    OUT.mkdir(parents=True, exist_ok=False)
    with p.tool_context(), ThreadPoolExecutor(max_workers=3) as executor:
        runs = dict(
            zip(
                p.TASKS, executor.map(lambda t: run_task(t, lock), p.TASKS), strict=True
            )
        )
    require(all(runs.values()), "missing group")
    actual = {f"{t}_{m}.json" for t, row in runs.items() for m in row["executed"]}
    require({f.name for f in OUT.iterdir()} == actual, "unrequested output")
    out = {
        "schema": "mirror-adaptive-1",
        "evidence": "asic_model",
        "device_tested": False,
        "manufacture": False,
        "seal": SEAL,
        "plan": PLAN,
        "groups": runs,
        "tools": prepared["tools"],
    }
    blob = encoded(out)
    (OUT / "adaptive.json").write_bytes(blob)
    print(
        "COMPLETED",
        len(runs),
        "groups",
        len(actual),
        "new routes",
        binding.sha(blob),
        flush=True,
    )
    if repeat:
        require(
            (p.DATA / "adaptive.json").read_bytes() == blob,
            "changed on-demand outcomes",
        )


if __name__ == "__main__":
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument(
        "--repeat", action="store_true", help="reproduce a previously disclosed run"
    )
    run(arg.parse_args().repeat)
