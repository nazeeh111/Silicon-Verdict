"""Rebuild the selected diagnostic and check the process reports at that same hash."""

import argparse
from pathlib import Path

from asic.recurrence import archives
from characterization.shuttle27 import process, technology
from manufacturing import dsp_pex
from manufacturing.devices import schematic
from manufacturing.panels import extract
from manufacturing.records import digest, formatted, require

from . import propose as p

SOURCE = "c8e274aff29836f167793a9f80fe96da96e940f9"
ROOT = p.HERE / "records"
PIN = "147376c1f97d207a1365c73f02a31ace9a119a5b9a3af063fb3669722421847d"
BODY = ("sweeps.json", "checks.json", "summary.json")


def confirm(checks, previous, gds):
    """Compare with the marker-free control. Its RDB has no failing categories."""
    devices = checks["devices"]
    require(
        set(devices) == set(schematic.FAULTS)
        and all(
            type(v["match"]) is bool and v["layout_devices_before_simplification"] > 0
            for v in devices.values()
        )
        and {k: v["match"] for k, v in devices.items()}
        == {"reference": True, "flipflop": False, "width": False},
        "LVS coverage",
    )
    rules = checks["rules"]
    old = previous["drc"]["filler"]
    bare = previous["drc"]["bare"]
    require(
        set(rules) == set(process.DRC_KEYS)
        and gds not in {old["gds"], bare["gds"]}
        and formatted(rules) == formatted({**old, "gds": gds})
        and rules["markers"] == rules["runner_exit"] == 0
        and rules["markers_present"] is False
        and rules["violations"] == {}
        and rules["marker_sha256"] == digest(formatted([]))
        and all(
            rules[k] == bare[k]
            for k in ("runner", "main_deck", "protocol", "tool", "checks")
        ),
        "missing rules or substituted layout",
    )
    return devices, rules


def restore(raw=False, fetch=False, admit=False, solve=False):
    entries, receipt = archives.read(p.STAGE, BODY, root=ROOT, prefix=p.PREFIX)
    h = digest((ROOT / (p.STAGE + ".json")).read_bytes())
    require(
        h == PIN or (admit and PIN is None and (raw or fetch)),
        "unrecognized extraction",
    )
    manifest = receipt["manifest"]
    require(
        manifest["head_sha"] == SOURCE
        and set(manifest["files"])
        == {
            p.PREFIX + name
            for name in (*BODY, "bare.json", "filler.json", "drawing.json")
        },
        "workflow scope",
    )
    data = p.initial()
    swept = entries["sweeps.json"]
    if solve:
        require(
            formatted(p.solve(*data[4:])) == formatted(swept),
            "different choice during replay",
        )
    header, streams = p.reconstruct(swept, data)
    summary = entries["summary.json"]
    require(
        formatted(
            {
                k: v
                for k, v in summary.items()
                if k not in ("networks", "numeric", "spelling")
            }
        )
        == formatted(header)
        and summary["decision"] == "HOLD"
        and summary["physical"]
        is summary["approved"]
        is summary["integrated"]
        is False,
        "source binding or evidence class",
    )
    accepted = next(t for t in header["selection"] if t["edge_nm"] == header["edge_nm"])
    index = header["selection"].index(accepted)
    require(
        accepted["meets"]
        and all(not t["meets"] for t in header["selection"][index + 1 :])
        and header["geometry"]["layers"]["M2"]["rectangles_sha256"]
        == accepted["set_sha256"],
        "wrong choice",
    )
    previous = data[2]
    checks = entries["checks.json"]
    inventory = {
        **previous["inventory"],
        "gds_sha256": digest(streams["filler"]),
        "revision": technology.REVISIONS[1],
    }
    require(
        formatted(checks["inventory"]) == formatted(inventory), "schematic mutation"
    )
    devices, rules = confirm(checks, previous, digest(streams["filler"]))
    records = summary["networks"]
    require(
        set(records) == set(streams)
        and all(
            digest(streams[k]) == r["gds"]
            and sum(r["signs"].values()) == r["capacitors"] == r["elements"]["C"] > 0
            for k, r in records.items()
        ),
        "network binding",
    )
    artifacts = None
    if raw or fetch:
        artifacts = archives.raw(receipt, p.STAGE, fetch)
        values = {
            k: extract.read_text(artifacts[p.PREFIX + k + ".json"], row)
            for k, row in records.items()
        }
        require(
            dsp_pex.scores(values) == summary["spelling"]
            and extract.quantify(values) == summary["numeric"],
            "capacitor multiset mismatch",
        )
    print(
        "PERIMETER",
        h,
        accepted["edge_nm"],
        accepted["combined_nm2"],
        rules["violations"],
        {k: v["match"] for k, v in devices.items()},
        "HOLD",
        flush=True,
    )
    return summary, receipt, streams, artifacts


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--out", type=Path, help="new .gds file for a diagnostic copy only"
    )
    for flag in ("raw", "fetch", "admit", "solve"):
        cli.add_argument("--" + flag, action="store_true")
    a = cli.parse_args()
    _, _, streams, _ = restore(a.raw, a.fetch, a.admit, a.solve)
    if a.out:
        require(a.out.suffix == ".gds" and not a.admit, "output type")
        with a.out.open("xb") as out:
            out.write(streams["filler"])
        require(a.out.read_bytes() == streams["filler"], "round trip")


if __name__ == "__main__":
    main()
