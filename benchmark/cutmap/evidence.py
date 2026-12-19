"""Check the observations against the exact issued programs and raw reruns."""

import argparse
import csv
import io
import json
import math
from statistics import median

from asic.recurrence import archives

from . import contract, functional, issue
from . import fixed as f
from . import hardware as h
from .fixed import check, sha

PREFIX = "audit/cutmap/records/"
TRIALS = (
    "functional.json",
    "fpga.json",
    "fpga.csv",
    "logic.json",
    "reissue.json",
    "separate/fpga.json",
)
CONTROL = (contract.DIFF, "zero")
SIDES = ("left", "right")
SEEDS = ("11", "29", "47")


def names(stage):
    check(stage in h.STAGES, "unrecognized phase")
    return [
        stage + ".json",
        "separate/" + stage + ".json",
        *(TRIALS if stage == "prepare" else ()),
    ]


def keys(jobs, stage):
    expect = set(names(stage))
    for t, m in jobs:
        expect.add(t + "_" + m + ".json")
        if stage == "prepare":
            expect.add(h.signals.name(t, m))
    expect.add("separate/" + "_".join(CONTROL) + ".json")
    if stage == "prepare":
        expect.add("separate/" + h.signals.name(*CONTROL))
    return {PREFIX + x for x in expect}


def identity(data, report):
    alt = contract.failure(data)
    check(
        report["policy"] == f.TRACE
        and report["ledger"] == f.ISSUED
        and report["library"] == contract.infer.LIB
        and report["numpy"] == "2.3.5"
        and report["platform"] == "x86_64"
        and report["flags"]
        == {
            "fused": ["-ffp-contract=fast", "-mfma"],
            "separate": ["-ffp-contract=off"],
        },
        "reissue environment",
    )
    for (key, rec), r in zip(data["screen"].items(), report["rows"], strict=True):
        check(
            r["task"] == key
            and r["identical"] is r["graph_equal"] is r["separate_identical"] is True
            and r["source"] == sha(rec["aag"].encode())
            and len(r["regenerated"]) == 64
            and r["separate_digest"] == sha(f.clean(alt[key]))
            and not any(k.startswith("new_") for k in r),
            "reissue mismatch " + key,
        )


def role(t, m, item):
    check((item["task"], item["method"]) == (t, m), "different study item")


def logic(data, p, t, m, item, signals, flat=None, raw=None):
    row = item["row"]
    role(t, m, row)
    src = data["issued"][t]["sources"][m]
    d = p.circuits.designs
    check(
        item["success"] is True
        and item["sat"] == [h.engine.SOLVED]
        and item["source"] == sha((src["rtl"] + d.miter(t) + d.WRAP).encode())
        and item["pcf"] == sha(d.PCF.encode())
        and row["rtl_sha256"] == src["source_sha256"]
        and row["exhaustive"] == 65536
        and row["sat"] == "pass"
        and row["adders"] == src["word_addsub"]
        and all(
            type(row[k]) is int and row[k] > 0
            for k in ("lut", "depth", "gates", "ticks")
        ),
        "different FPGA input",
    )
    if flat is not None:
        check({k: str(v) for k, v in row.items()} == flat, "text export differs")
    truth = signals["network"]
    check(
        truth["all_inputs"] == 65536
        and truth["table"] == data["truth"][t]
        and truth["counts"]
        == {"SB_DFF": 24, "SB_LUT4": row["lut"], "SB_CARRY": row["carry"]}
        and len(signals["ticks"]) == 346
        and max(signals["ticks"]) == row["ticks"],
        "FPGA functional receipt",
    )
    check(
        set(signals["paths"]) == set(item["routes"]) == set(SEEDS),
        "missing timing seed",
    )
    periods = []
    for s in SEEDS:
        trace = signals["paths"][s]
        route = item["routes"][s]
        (clk,) = route["fmax"].values()
        mhz = clk["achieved"]
        check(
            len(route["sha256"]) == 64
            and math.isfinite(mhz)
            and mhz > 0
            and clk["constraint"] == 12
            and trace["ps"] == row[f"seed_{s}_ps"] == round(1e6 / mhz)
            and abs(sum(trace["fs"].values()) - 1e9 / mhz) <= 105,
            "FPGA period, segments or units",
        )
        periods.append(trace["ps"])
    check(row["route_ps"] == median(periods), "seed median")
    if raw is not None:
        check(
            h.signals.inspect(p, t, m, item, raw) == signals,
            "independent primitive, transport or segment replay",
        )
    return row


def scope(item, stage):
    check(
        item["primary"] is item["device_tested"] is item["approval"] is False
        and item["native_control"] == contract.DIGEST
        and item["stage"] == stage,
        "alternate provenance",
    )
    role(*CONTROL, item)
    return item["item"]


def fpga(data, p, values, get):
    identity(data, values["reissue.json"])
    sim = values["functional.json"]
    meta = values["fpga.json"]
    check(
        sim["checks"] == 182 * 65536
        and sim["issue"] == meta["issue"] == f.ISSUED
        and meta["evidence"] == "fpga_routing_estimate"
        and meta["device_tested"] is meta["approval"] is sim["device_tested"] is False
        and set(meta["tools"]) == {"yosys", "nextpnr-ice40"}
        and set(sim["cases"]) == set(p.TASKS),
        "wrong experiment class",
    )
    for t, source in data["issued"].items():
        check(
            sim["cases"][t] == functional.signature(source),
            "different testbench or input bytes",
        )
    sheet = csv.DictReader(io.StringIO(values["fpga.csv"].decode()))
    logic_table = values["logic.json"]
    check(set(logic_table) == {t + "_" + m for t, m in p.JOBS}, "logic inventory")
    output = {}
    for (t, m), r, line in zip(p.JOBS, meta["trials"], sheet, strict=True):
        output[t, m] = logic(
            data, p, t, m, r, logic_table[t + "_" + m], line, get(h.signals.name(t, m))
        )
    extra = scope(values["separate/fpga.json"], "fpga")
    t, m = CONTROL
    other = h.diagnostic(data)
    check(
        extra["simulation"] == functional.signature(other["issued"][t]),
        "incorrect separate simulation",
    )
    special = logic(
        other,
        p,
        t,
        m,
        extra["trial"],
        extra["logic"],
        raw=get("separate/" + h.signals.name(t, m)),
    )
    return output, special


def timing(view):
    check(
        len(view["setup_slack_fs"]) == len(view["hold_slack_fs"]) == 8
        and view["period_fs"] == 20_000_000 - min(view["setup_slack_fs"])
        and 0 < view["period_fs"] < 40_000_000
        and view["hold_fs"] == min(view["hold_slack_fs"])
        and type(view["limit_violations"]) is int
        and view["limit_violations"] >= 0,
        "timing view",
    )


def one(data, t, m, r, stage, raw, expected):
    role(t, m, r)
    check(
        r["proof"] is True
        and r["rtl"] == data["issued"][t]["sources"][m]["source_sha256"]
        and len(r["mapped"]) == 64,
        "mapped reference",
    )
    timing(r["ideal"])
    if stage == "prepare":
        check(not any(k in r for k in SIDES), "premature placement")
    else:
        check(
            {k: v for k, v in r.items() if k != stage} == expected,
            "mapped source or timing changed",
        )
        v = r[stage]
        check(
            set(v["views"]) == {"tt", "ff", "ss"}
            and v["nets"] == v["connectivity"]["nets"] > 0
            and v["connectivity"]["terminals"] >= 2 * v["nets"]
            and v["cells"] >= 24,
            "route or topology",
        )
        for corner in v["views"].values():
            timing(corner)
        check(
            {k for k, v0 in v["views"].items() if not v0["signal_annotation"]}
            == set(v["connectivity"]["sta_exceptions"]),
            "annotation differs",
        )
    if raw is not None:
        check(h.row(raw, t, m, stage) == r, "raw miter or route mismatch")


def parse(data, stage, record, files, prior=None):
    # Only expose the fixed names selected from the whole authenticated tree.
    manifest = archives.check(record, "cut-" + stage)
    with h.context(data) as p:
        check(
            set(manifest["files"]) == keys(p.JOBS, stage), "unexpected members in stage"
        )

    def get(k):
        return files[PREFIX + k] if files is not None else None

    values = {}
    for name in names(stage):
        raw = get(name) if files is not None else (h.RECORDS / name).read_bytes()
        check(sha(raw) == manifest["files"][PREFIX + name], "changed retained data")
        values[name] = raw if name.endswith(".csv") else json.loads(raw)
    panel = values[stage + ".json"]
    check(
        panel["stage"] == stage
        and panel["evidence"] == "asic_model"
        and panel["issue"] == f.ISSUED
        and panel["device_tested"] is panel["approval"] is False
        and panel["schema"] == "sv-cut-1"
        and panel["tools"]["image"] == h.engine.IMAGE,
        "ASIC environment",
    )
    if stage == "prepare":
        check(prior is panel["prediction"] is None, "preparation context")
    else:
        check(
            panel["prediction"] == sha(h.PREDICTIONS.read_bytes())
            and panel["tools"] == prior["tools"],
            "tools or predictions changed",
        )
    result = {}
    with h.context(data) as p:
        if stage == "prepare":
            result["ice"], result["other_ice"] = fpga(data, p, values, get)
        body = {}
        for (t, m), item in zip(p.JOBS, panel["panel"], strict=True):
            one(
                data,
                t,
                m,
                item,
                stage,
                get(t + "_" + m + ".json"),
                None if prior is None else prior["asic"][t, m],
            )
            body[t, m] = item
    extra = scope(values["separate/" + stage + ".json"], stage)
    alt = h.diagnostic(data)
    with h.context(alt):
        one(
            alt,
            *CONTROL,
            extra,
            stage,
            get("separate/" + "_".join(CONTROL) + ".json"),
            None if prior is None else prior["other_asic"],
        )
    result.update(asic=body, other_asic=extra, tools=panel["tools"], provenance=record)
    print(
        "Verified",
        stage,
        len(body),
        "primary and 1 diagnostic",
        "with raw replays" if files else "with hash-checked summaries",
        flush=True,
    )
    return result


def read(data, stage, prior=None, raw=False, fetch=False):
    receipt = json.loads((h.RECORDS / ("cut-" + stage + ".json")).read_bytes())
    files = archives.raw(receipt, "cut-" + stage, fetch) if raw or fetch else None
    return parse(data, stage, receipt, files, prior)


def retain(data, stage, run, rev, prior=None, fetch=False):
    key = "cut-" + stage
    if fetch:
        import re
        import subprocess

        from manufacturing.records import REPOSITORY

        check(re.fullmatch(r"[a-f0-9]{40}", rev), "invalid SHA")
        subprocess.run(
            ["git", "fetch", "--no-tags", REPOSITORY + ".git", rev], check=True
        )
    receipt, files = archives.seal(run, rev, key)
    parse(data, stage, receipt, files, prior)
    (h.RECORDS / "separate").mkdir(exist_ok=True, parents=True)
    archives.retain(receipt, key, files, names(stage), prefix=PREFIX, root=h.RECORDS)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=h.STAGES)
    cli.add_argument("--retain", nargs=2, metavar=("RUN", "COMMIT"))
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    args = cli.parse_args()
    data = issue.read()
    prior = None
    if args.stage != "prepare":
        from . import forecast

        forecast.verify(data)
        prior = read(data, "prepare")
    if args.retain:
        retain(data, args.stage, *args.retain, prior, fetch=args.fetch)
    else:
        read(data, args.stage, prior, args.raw, args.fetch)
