"""Recompute and seal all choices before viewing a placement."""

import argparse

from . import evidence, issue
from . import fixed as f
from . import hardware as h
from .fixed import check, sha

SELECTORS = ("ticks", "depth", "lut", "fpga_ps", "ideal_fs", "mapped_gates")
CONVENTIONAL = f.LABELS[:4]


def inputs():
    # Keep the computation and libraries pinned while allowing unrelated
    # documentation and additional manual experiments in the same project.
    files = set(h.net_check.binding.ROUTING[2:])
    files.update(
        "benchmark/mirror/" + k + ".py"
        for k in ("binding", "interconnect", "net_check")
    )
    files.update(
        "benchmark/unmapped/" + k + ".py" for k in ("primitives", "rewrite", "signals")
    )
    paths = [f.ROOT / p for p in sorted(files)]
    paths.extend(
        f.HERE / k
        for k in (
            "__init__.py",
            "fixed.py",
            "experts.py",
            "functional.py",
            "hardware.py",
            "issue.py",
            "contract.py",
            "truth.py",
            "infer.py",
            "run.sh",
            "requirements-linux.txt",
            "evidence.py",
            "forecast.py",
            "rounding/linux.json",
            "rounding/witness.json",
            "rounding/README.md",
            "plan.md",
            "upstream/source.json",
            "issue.json.gz",
        )
    )
    paths.extend(
        [f.ROOT / "asic/recurrence/archives.py", f.ROOT / "manufacturing/records.py"]
    )
    return {str(k.relative_to(f.ROOT)): sha(k.read_bytes()) for k in paths}


def order(values):
    check(
        set(values) == set(f.LABELS)
        and all(type(v) is int and v > 0 for v in values.values()),
        "cost or menu",
    )
    return [
        [k for k in f.LABELS if values[k] == v] for v in sorted(set(values.values()))
    ]


def values(ice, model):
    return {
        "ticks": ice["ticks"],
        "depth": ice["depth"],
        "lut": ice["lut"],
        "fpga_ps": ice["route_ps"],
        "ideal_fs": model["ideal"]["period_fs"],
        "mapped_gates": ice["gates"],
    }


def ranked(fields):
    orders = {k: order({m: r[k] for m, r in fields.items()}) for k in SELECTORS}
    return {
        "values": fields,
        "orders_with_ties": orders,
        "choice": {k: v[0][0] for k, v in orders.items()},
    }


def forecast(data, receipts):
    rows = {}
    for t in data["issued"]:
        z = {m: values(receipts["ice"][t, m], receipts["asic"][t, m]) for m in f.LABELS}
        rows[t] = ranked(z)
        rows[t]["inputs"] = {
            m: {
                "rtl": receipts["asic"][t, m]["rtl"],
                "mapped": receipts["asic"][t, m]["mapped"],
                "generic_cone": receipts["ice"][t, m]["cone_sha256"],
                "ice_netlist": receipts["ice"][t, m]["netlist_sha256"],
            }
            for m in f.LABELS
        }
        rows[t]["upstream"] = {
            m: {k: r[k] for k in ("depth", "units", "gates")}
            for m, r in data["screen"][t]["covers"].items()
        }
    t, m = evidence.CONTROL
    other = receipts["other_asic"]
    other_ice = receipts["other_ice"]
    extra = {
        "task": t,
        "label": m,
        "primary": False,
        "values": values(other_ice, other),
        "rtl": other["rtl"],
        "mapped": other["mapped"],
        "generic_cone": other_ice["cone_sha256"],
        "ice_netlist": other_ice["netlist_sha256"],
    }
    return {
        "schema": "sv-cut-orders-1",
        "plan": f.PLAN,
        "issue": f.ISSUED,
        "source": inputs(),
        "acquisition": receipts["provenance"]["pin"],
        "draw": data["draw"],
        "tie_order": list(f.LABELS),
        "primary": ["quantized", "zero"],
        "trial": "worst of two TT extracted register periods per method",
        "predictions": {
            "sample_lower_mean_regret_for_quantized": True,
            "sample_strict_ideal_to_routed_reversal": True,
        },
        "disturbance_fs_per_period": 25000,
        "orders": rows,
        "separate": extra,
        "physical": False,
        "approved": False,
    }


def verify(data, save=False, preparation=None):
    if preparation is None:
        preparation = evidence.read(data, "prepare")
    result = forecast(data, preparation)
    raw = f.clean(result)
    if save:
        check(
            not any((h.RECORDS / (s + ".json")).exists() for s in evidence.SIDES),
            "cannot issue after placement",
        )
        with h.PREDICTIONS.open("xb") as w:
            w.write(raw)
    check(h.PREDICTIONS.read_bytes() == raw, "different selection or acquisition")
    print("Forecast", sha(raw), len(result["orders"]), "tasks", flush=True)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    verify(issue.read(), args.write)
