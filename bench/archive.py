"""Append-only-on-acquisition run archive. An interrupted run never verifies."""

import os

from .model import (POWER, stimulus, check_bytes, check_plan, check_setup, digest, dumps, loads, names,
                    now, number, require, schedule, sha, utc)
from .trace import pair


def inputs(plan_file, setup_file, prediction_file):
    plan, setup, frozen = [loads(path.read_bytes()) for path in
                           (plan_file, setup_file, prediction_file)]
    check_plan(plan)
    check_setup(setup, plan, frozen, sha(plan_file), sha(prediction_file))
    return plan, setup


def header(plan_file, setup_file, prediction_file):
    return dict(schema="sv-raw-v1", plan_sha256=sha(plan_file), setup_sha256=sha(setup_file),
                prediction_sha256=sha(prediction_file))


def events(plan):
    yield ["reference", "pre"]
    yield from schedule(plan)
    yield ["reference", "post"]


def inspect(path, event, record, plan, setup):
    """All derived quantities are recomputed on replay from raw observations."""
    cal = setup["calibration"]
    require(utc(cal["valid_from"]) <= utc(record["utc"]) < utc(cal["valid_until"]),
            "calibration expired or not yet valid")
    require(path.is_file() and not path.is_symlink() and record["trace_sha256"] == sha(path),
            "trace missing or hash mismatch")
    if event[0] == "reference":
        names(record, "index event utc trace_sha256")
        pair(path, cal)
        return None

    names(record, "index event utc trace_sha256 dut voltage_mv temperature_c")
    _, _, _, requested, lane = event
    errors, flags = check_bytes(record["dut"], stimulus(plan, event), lane)
    pulse = pair(path, cal, requested, energy_plan=plan if event[0] in POWER else None)
    for name, unit in [("voltage_mv", "mv"), ("temperature_c", "c")]:
        value = record[name]
        require(number(value) and abs(value - plan[name]) + cal["u_" + unit]
                <= plan["tolerance_" + unit], name + " outside qualified interval")
    return pulse, errors, flags


def trace_path(root, index):
    return root / "traces" / f"{index:08d}.csv"


def collect(root, plan_file, setup_file, frozen_file, rig):
    """Write each response before reducing it. Never append to a prior run."""
    plan, setup = inputs(plan_file, setup_file, frozen_file)
    require(setup["evidence"] == rig.evidence, "wrong rig evidence tier")
    cal = setup["calibration"]
    require(utc(cal["valid_from"]) <= utc(now()) < utc(cal["valid_until"]),
            "calibration invalid at capture")
    root.mkdir(parents=True, exist_ok=False)
    (root / "traces").mkdir()
    plan_copy, setup_copy = root / "plan.json", root / "setup.json"
    plan_copy.write_bytes(plan_file.read_bytes())
    setup_copy.write_bytes(setup_file.read_bytes())
    head = header(plan_copy, setup_copy, frozen_file)
    require(inputs(plan_copy, setup_copy, frozen_file) == (plan, setup), "inputs changed")
    with (root / "raw.jsonl").open("xb") as stream:
        chain = "0" * 64

        def write(data):
            nonlocal chain
            line = (dumps({"previous": chain, "data": data}) + "\n").encode()
            stream.write(line)
            stream.flush()
            os.fsync(stream.fileno())
            chain = digest(line)

        write(head)
        with rig:
            for index, event in enumerate(events(plan)):
                path = trace_path(root, index)
                raw = rig.observe(event, path, plan, setup)
                require(path.is_file() and not path.is_symlink(), "missing trace capture")
                record = dict(index=index, event=event, utc=now(), trace_sha256=sha(path), **raw)
                write(record)
                inspect(path, event, record, plan, setup)
        write({"sealed": index + 1})


def replay(root, frozen_file):
    """Yield observations for internal reduction only. Consume to EOF before publishing."""
    plan_file, setup_file = root / "plan.json", root / "setup.json"
    plan, setup = inputs(plan_file, setup_file, frozen_file)
    with (root / "raw.jsonl").open("rb") as stream:
        chain = "0" * 64

        def read():
            nonlocal chain
            line = stream.readline(1 << 20)
            require(line.endswith(b"\n"), "unsealed or truncated archive")
            obj = loads(line)
            names(obj, "previous data")
            require(obj["previous"] == chain and (dumps(obj) + "\n").encode() == line,
                    "bad chain or noncanonical row")
            chain = digest(line)
            return obj["data"]

        require(read() == header(plan_file, setup_file, frozen_file), "archive binding")
        previous = None
        for index, event in enumerate(events(plan)):
            row = read()
            require(type(row["index"]) is int and row["index"] == index and
                    dumps(row["event"]) == dumps(event), "schedule mismatch")
            require(previous is None or previous <= utc(row["utc"]), "time went backwards")
            previous = utc(row["utc"])
            measured = inspect(trace_path(root, index), event, row, plan, setup)
            if measured is not None:
                yield index, event, measured
        require(read() == {"sealed": index + 1} and not stream.read(1), "invalid seal")


def metadata(root, frozen_file):
    p, s = inputs(root / "plan.json", root / "setup.json", frozen_file)
    return dict(evidence=s["evidence"], prediction_sha256=s["prediction_sha256"],
                plan_sha256=s["plan_sha256"], run_sha256=sha(root / "raw.jsonl"),
                lab_id=s["lab_id"], device_id=s["device_id"], condition_id=p["condition_id"],
                voltage_mv=p["voltage_mv"], temperature_c=p["temperature_c"])
