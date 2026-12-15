"""Verify all archived signed runs and recalculate the fixed clock decisions."""

import argparse
import json
from decimal import ROUND_HALF_EVEN, Decimal

from asic.recurrence import archives
from manufacturing.records import digest, formatted, require

from . import audit, compare, intervals, probe, pulse, registers, run
from . import inputs as p

RECORD = (
    "49483819633",
    "7b5daca648764a77d01d2e5b1f44220752d14b3f",
    "b298a93e6bdfc84786f53aab8df1d932de2d7295",
    "e415eb666bc8c6c7e314102054a16f81f252323b43051fea523bfdabbc013617",
)
BINARY = "431e76eb5e9c87421d04ba53f2a5f6c8c362a91f19fdcabed8bbb7ba61acb8b9"
PREFIX = audit.PREFIX + "resistance/"
NAMES = {"execution.json"} | {
    name + "-" + stem + ".json"
    for name in probe.TREATMENTS
    for stem in (*intervals.CORNERS, "paths", "results")
}
ROOT = audit.BASE / "resistance"
RESULT = ROOT / "decisions.json"
SHA = "f33c4e4df6cc38174382a6ece6136385ab7e9f1596686bc95d41223144e1eae3"


def pin(receipt, execution):
    manifest = archives.check(receipt, probe.STAGE)
    rid, commit, head, fingerprint = RECORD
    require(
        receipt["pin"] == {"run": rid, "commit": commit, "manifest_sha256": fingerprint}
        and manifest["head_sha"] == head
        and digest(formatted(manifest)) == fingerprint
        and set(manifest["files"]) == {PREFIX + k for k in NAMES}
        and digest(formatted(execution)) == manifest["files"][PREFIX + "execution.json"]
        and digest(formatted(execution["lock"])) == probe.PIN
        and digest((p.HERE / "sensitivity.md").read_bytes()) == probe.PLAN
        and execution["sta_sha256"] == BINARY
        and set(execution["programs"])
        == {k + "/" + c for k in probe.TREATMENTS for c in intervals.CORNERS},
        "input commitments or timing tools changed",
    )


def characterize(files, execution, data):
    inputs, networks = data
    require(
        execution["lock"] == probe.provenance(inputs, networks), "treatment identities"
    )
    outputs, pairs, controls, holds = {}, {}, {}, {}

    def read(key):
        return json.loads(files[PREFIX + key + ".json"])

    for label in probe.TREATMENTS:
        reports = {c: run.unpack(read(label + "-" + c)) for c in intervals.CORNERS}
        results = read(label + "-results")
        calls = {c: execution["programs"][label + "/" + c] for c in intervals.CORNERS}
        records, gates, hold = registers.read(inputs["chip.v"], reports, calls)
        if label == "nominal":
            first = registers.nominal_fingerprint(reports)
            require(
                all(first.values()) and len(first) == 27,
                "unmatched nominal register reports",
            )
            reference = records
        delta = registers.movement(records, reference)
        controls[label] = all(not g["flagged"] for g in gates.values())
        holds[label] = hold
        print(
            label,
            "endpoint comparison",
            str(delta)[:230],
            "qualified",
            controls[label],
            flush=True,
        )
        pair, signed = intervals.analyze(label, read(label + "-paths"), results, hold)
        pairs[label] = pair
        outputs[label] = {
            "controls": gates,
            "hold_fs": hold,
            "signed": signed,
            "movement": delta,
            "limits": {k + "/" + m: z["limits_fs"] for (k, m), z in pair.items()},
        }
    return {
        "physical": False,
        "approved": False,
        "postfill_signoff": False,
        "decision": "HOLD",
        "evidence": "digital_model_sensitivity",
        "plan": probe.PLAN,
        "execution_sha256": digest(formatted(execution)),
        "scaled_response": outputs["scaled"]["movement"]["changed_slacks"] > 0,
        "registers": outputs,
        "decisions": intervals.evaluate(pairs, holds, controls),
    }


def consistent_controls(label, entry, execution, pulses):
    """Reconcile the per-view flags and floors before applying any case decision."""
    status = entry["signed"]
    missing = sum(limits is None for limits in entry["limits"].values())
    require(
        set(status) <= {"exact", "missing", "divergent"}
        and all(type(v) is int and v > 0 for v in status.values())
        and sum(status.values()) == 690
        and (missing == 0) == (status.get("exact", 0) == 690)
        and set(entry["hold_fs"]) == set(entry["controls"]) == set(intervals.CORNERS),
        "inconsistent signed population or missing corner",
    )
    for c, gate in entry["controls"].items():
        key = label + "/" + c
        call = execution["programs"][key]
        require(
            call["finished"] is True
            and call["clock_count"] == "REGISTER_CENSUS 400"
            and gate["warnings"] == call["warnings"]
            and ("tool warnings" in gate["flagged"]) == bool(gate["warnings"])
            and gate["paths"].keys() == set(compare.PATHS)
            and gate["diagnostic_sha256"].keys() == set(compare.TEXT),
            "different execution diagnostics",
        )
        raw = pulses[key].encode()
        require(
            digest(raw) == gate["diagnostic_sha256"]["pulse.rpt"]
            and pulse.valid(raw) == ("pulse.rpt" not in gate["flagged"]),
            "inconsistent width report",
        )
        for name, metrics in gate["paths"].items():
            minimum = Decimal(metrics["minimum_fs"])
            require(
                minimum.is_finite()
                and metrics["at_min"]
                and (name in gate["flagged"]) == (minimum <= 0),
                "inconsistent timing flags",
            )
            if name == "held_min.json":
                require(
                    entry["hold_fs"][c]
                    == int(minimum.to_integral_value(rounding=ROUND_HALF_EVEN)) - 1,
                    "inconsistent same-edge floor",
                )
    return all(not g["flagged"] for g in entry["controls"].values())


def crosscheck(out, execution):
    require(
        out["execution_sha256"] == digest(formatted(execution))
        and out["physical"] is out["approved"] is out["postfill_signoff"] is False
        and out["decision"] == "HOLD"
        and out["plan"] == probe.PLAN
        and out["scaled_response"]
        and set(out["registers"]) == set(probe.TREATMENTS),
        "incomplete or unclassified evidence",
    )
    design, _, _ = probe.roster()
    original = intervals.baseline()
    pairs, holds, valid = {}, {}, {}
    pulses = json.loads((ROOT / "pulses.json").read_bytes())
    require(pulses.keys() == execution["programs"].keys(), "missing pulse evidence")
    settings = {
        k + "/" + m for k, a in design["comparisons"].items() for m in a["evaluations"]
    }
    for label, entry in out["registers"].items():
        require(entry["limits"].keys() == settings, "different selection roster")
        current = {}
        holds[label] = entry["hold_fs"]
        valid[label] = consistent_controls(label, entry, execution, pulses)
        for key, arm in design["comparisons"].items():
            for method, pred in arm["evaluations"].items():
                edge = entry["limits"][key + "/" + method]
                score = (
                    None
                    if edge is None
                    else intervals.stored.model.record(
                        [pred["sdf"], edge],
                        design["duty_floor_fs"],
                        holds[label],
                        pred["order"],
                    )
                )
                current[key, method] = {"limits_fs": edge, "joint": score}
                if label == "nominal":
                    source = original[key][method]["stored"]
                    require(
                        all(source[k] == v for k, v in current[key, method].items()),
                        "original per-arm result changed",
                    )
        pairs[label] = current
    require(
        out["decisions"] == intervals.evaluate(pairs, holds, valid),
        "different decisions",
    )


def replay(raw=False, fetch=False, write=False):
    names = ["execution.json"]
    args = {"prefix": PREFIX, "root": ROOT}
    if write:
        require((raw or fetch) and not RESULT.exists(), "original inputs required")
        meta, files = archives.seal(*RECORD[:2], probe.STAGE)
        execution = json.loads(files[PREFIX + names[0]])
        pin(meta, execution)
    else:
        small, meta = archives.read(probe.STAGE, names, **args)
        execution = small[names[0]]
        pin(meta, execution)
        recorded = RESULT.read_bytes()
        require(digest(recorded) == SHA, "different result")
        report = json.loads(recorded)
        if raw or fetch:
            files = archives.raw(meta, probe.STAGE, fetch)
    if raw or fetch:
        measured = characterize(files, execution, probe.payload(fetch))
        if write:
            report = measured
        else:
            require(formatted(measured) == recorded, "raw reconstruction changed")
    crosscheck(report, execution)
    if write:
        archives.retain(meta, probe.STAGE, files, names, **args)
        with RESULT.open("xb") as stream:
            stream.write(formatted(report))
    print(digest(formatted(report)), "HOLD")
    for k, result in report["decisions"].items():
        print(
            k,
            result["success_of_6"],
            result["eligible_of_24"],
            {i: p["margin_twice_fs"] for i, p in result["fixed"].items()},
        )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("write", "raw", "fetch"):
        parser.add_argument("--" + flag, action="store_true")
    replay(**vars(parser.parse_args()))
