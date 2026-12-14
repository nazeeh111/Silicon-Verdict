"""Capture the original schedule's first rejected query and keep its group unresolved.

No additional query is requested after an unavailable reading. A future run may
compare to the first raw receipts, including failed results, *after* routing.
"""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor

import adaptive
import analysis_lock
import binding
import engine
import predict
import programs as p
from programs import DATA, OUT, encoded, require


class NoReading(Exception):
    """A routed combination was returned but did not meet the locked criterion."""


def observe(left, orders, read):
    checks = {}
    observed = {}

    def get(m):
        require(m not in checks, "repeated execution")
        side = read(m)
        checks[m] = {
            "extra_checks": predict.qualifying(side),
            "eligible": side["eligible"],
            "fingerprint": binding.sha(encoded(side)),
        }
        if not side["eligible"]:
            raise NoReading(m)
        value = side["views"]["tt"]["period_fs"]
        observed[m] = value
        return value

    try:
        result = adaptive.dispatch(left, orders, get)
    except NoReading as e:
        # The original caller discarded both policies. Recover attempted calls only.
        require(list(checks)[-1] == e.args[0], "wrong abort")
        return {
            "baseline": None,
            "learned": None,
            "executed": list(checks),
            "observed_fs": observed,
            "checks": checks,
            "unavailable": e.args[0],
        }
    require(
        result["executed"] == list(checks) and result["observed_fs"] == observed,
        "order drift",
    )
    return {**result, "checks": checks, "unavailable": None}


def route(t, lock):
    def get(m):
        target = OUT / f"{t}_{m}.json"
        require(not target.exists() and (t, m) in engine.prior, "invalid request")
        require(engine.operate((t, m), "right"), "route execution failed")
        row = engine.read(target.read_bytes(), t, m, "right")
        side = row.pop("right")
        require(row == engine.prior[t, m], "preparation mismatch")
        print("QUERY" if side["eligible"] else "REJECT", t, m, flush=True)
        return side

    return observe(*adaptive.plan(lock, t), get)


def report(rows, versions):
    return {
        "schema": "mirror-adaptive-2",
        "evidence": "asic_model",
        "device_tested": False,
        "manufacture": False,
        "seal": adaptive.SEAL,
        "plan": adaptive.PLAN,
        "groups": rows,
        "tools": versions,
    }


def acquire(repeat):
    require(
        analysis_lock.check() == adaptive.SEAL
        and p.hashfile(p.BASE / "adaptive.md") == adaptive.PLAN,
        "wrong forecast or plan",
    )
    engine.guard("right")
    p.flow.pdk(False)
    v = engine.versions()
    source = json.loads((DATA / "prepare.json").read_bytes())
    require(v == source["tools"], "versions")
    engine.prior = {(r["task"], r["method"]): r for r in source["panel"]}
    lock = json.loads((DATA / "before-right.json").read_bytes())
    OUT.mkdir(exist_ok=False, parents=True)
    with p.tool_context(), ThreadPoolExecutor(max_workers=3) as pool:
        rows = dict(
            zip(p.TASKS, pool.map(lambda t: route(t, lock), p.TASKS), strict=True)
        )
    actual = {f"{t}_{m}.json" for t, row in rows.items() for m in row["executed"]}
    require({f.name for f in OUT.iterdir()} == actual, "unexpected file")
    blob = encoded(report(rows, v))
    (OUT / "adaptive.json").write_bytes(blob)
    stopped = [t for t, row in rows.items() if row["unavailable"]]
    print("RECORDED", len(actual), "attempts", stopped, "unresolved", binding.sha(blob))
    if repeat:
        require(
            blob == (DATA / "adaptive.json").read_bytes(),
            "drift in grouped query results",
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--repeat", action="store_true")
    acquire(cli.parse_args().repeat)
