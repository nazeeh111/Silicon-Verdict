"""Ingest complete stopped-clock traces. No default hardware adapter is installed.

The adapter must retain native, unmodified samples. It returns an aligned ASCII
CSV, a UTC timestamp and per-event environmental observations. A failed attempt
remains on disk. There is no automatic retry, exclusion or overwrite.
"""

import argparse
import gzip
import json
from pathlib import Path

from bench.model import digest, dumps, loads, names, number, require, utc

from . import protocol as p
from .scope import digital, qualify


def checked_environment(env, cfg, previous):
    names(env, "time voltage_mv temperature_c")
    t = utc(env["time"])
    cal = cfg["calibration"]
    require(
        utc(cfg["registered_utc"]) < t <= utc(cal["valid_until"]) and previous <= t,
        "trace time or calibration",
    )
    for key, unit in (("voltage_mv", "mv"), ("temperature_c", "c")):
        value = env[key]
        require(
            number(value)
            and abs(value - cfg[key]) + cal["u_" + unit] <= cfg["tolerance_" + unit],
            "environment " + key,
        )
    return t


def prefix(index):
    return f"{index:06d}"


def observe(event, plan, raw):
    cfg = plan["config"]
    clock, bank = qualify(raw, cfg, event)
    outcome = {
        "event": event,
        "clock_ps": [clock.lower_ps, clock.upper_ps],
        "rail_pj": clock.rail_pj,
    }
    if plan.get("schema") == p.SELECTOR and event[0] in ("guard", "sample"):
        from .selector import observe as selector_observe

        outcome.update(selector_observe(bank, event, plan))
    elif event[1] is not None:
        outcome.update(
            digital(bank, event, plan["predictions"]["cases"][str(event[1])])
        )
    return outcome


def entry(index, event, env, raw, previous, plan=None):
    return {
        "ordinal": index,
        "previous": previous,
        "environment": env,
        "action_sha256": digest(p.canonical(p.action(event, plan))),
        "raw_sha256": digest(raw),
    }


def envelope(plan, stamp):
    return p.canonical(
        {
            "schema": "sv-selector-observations-1"
            if plan["schema"] == p.SELECTOR
            else "sv-stopped-observations-1",
            "pretest": stamp,
            "source": plan["config"]["source"],
            "device_verified": False,
            "approved": False,
            "decision": "HOLD",
            "integration": plan["attachments"],
        }
    )


def end_record(count, previous):
    return p.canonical({"count": count, "chain": previous, "isolated": True})


def collect(pretest, stamp, out, adapter, documents=None):
    """Opt-in adapter interface. Stop on an invalid guard, witness or clock."""
    plan = p.open_plan(pretest, stamp, documents)
    cfg = plan["config"]
    require(adapter.source == cfg["source"], "source class")
    require(adapter.isolated() is True, "initial isolation")
    # No device command is issued until file creation and validation succeed.
    out.mkdir(parents=False, exist_ok=False)
    head = envelope(plan, stamp)
    p.write(out / "header.json", head)
    previous = digest(head)
    last = utc(cfg["registered_utc"])
    try:
        for i, event in enumerate(plan["events"]):
            raw, env = adapter.record(i, p.action(event, plan))
            require(type(raw) is bytes, "expected raw CSV bytes")
            stem = prefix(i)
            p.write(
                out / (stem + ".csv.gz"), gzip.compress(raw, compresslevel=6, mtime=0)
            )
            row = entry(i, event, env, raw, previous, plan)
            encoded = p.canonical(row)
            p.write(out / (stem + ".json"), encoded)
            previous = digest(encoded)
            last = checked_environment(env, cfg, last)
            observe(event, plan, raw)
    except BaseException as exc:
        p.write(
            out / "incomplete.json",
            p.canonical({"index": i, "last": previous, "error": type(exc).__name__}),
        )
        raise
    finally:
        adapter.isolate()
    require(adapter.isolated() is True, "isolation unconfirmed")
    trailer = end_record(len(plan["events"]), previous)
    p.write(out / "complete.json", trailer)
    return digest(trailer)


def replay(pretest, stamp, folder, receipt, documents=None):
    """Recalculate each outcome. The digest must identify the completion record."""
    plan = p.open_plan(pretest, stamp, documents)
    cfg = plan["config"]
    require(folder.is_dir() and not folder.is_symlink(), "capture directory")
    header = p.strict(folder / "header.json")
    require(header == envelope(plan, stamp), "source, integration or plan")
    n = len(plan["events"])
    keys = {"header.json", "complete.json"}
    keys.update(prefix(j) + suffix for j in range(n) for suffix in (".json", ".csv.gz"))
    require({f.name for f in folder.iterdir()} == keys, "incomplete or surplus capture")
    footer = p.strict(folder / "complete.json")
    require(digest(footer) == receipt, "completion digest")
    previous = digest(header)
    last = utc(cfg["registered_utc"])
    rows = []
    for i, event in enumerate(plan["events"]):
        stem = prefix(i)
        raw = gzip.decompress(p.strict(folder / (stem + ".csv.gz")))
        metadata = p.strict(folder / (stem + ".json"))
        env = loads(metadata)["environment"]
        require(
            metadata == p.canonical(entry(i, event, env, raw, previous, plan)),
            "mismatched data, order or previous record",
        )
        last = checked_environment(env, cfg, last)
        observed = observe(event, plan, raw)
        rows.append({"index": i, "environment": env, **observed})
        previous = digest(metadata)
    require(footer == end_record(n, previous), "broken completion chain")
    return plan, rows


def main():
    from .analysis import summarize

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("pretest", type=Path)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--plan-sha256", required=True)
    cli.add_argument("--receipt", required=True)
    cli.add_argument("--documents", type=Path)
    cli.add_argument("--out", type=Path)
    cli.add_argument("--rows", type=Path)
    args = cli.parse_args()
    plan, rows = replay(
        args.pretest, args.plan_sha256, args.folder, args.receipt, args.documents
    )
    summary = summarize(plan, rows)
    summary.update(plan_sha256=args.plan_sha256, record_sha256=args.receipt)
    if args.out:
        p.write(args.out, p.canonical(summary))
    else:
        print(json.dumps(summary, indent=2, allow_nan=False))
    if args.rows:
        p.write(args.rows, ("".join(dumps(row) + "\n" for row in rows)).encode("ascii"))


if __name__ == "__main__":
    main()
