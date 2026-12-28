"""Feed the published GDS and powered netlist into the existing 27a deck procedure."""

import argparse
import json
from types import SimpleNamespace

from manufacturing.devices.sources import GATES, GDS, PNL
from manufacturing.records import digest, formatted, require

from ...density78 import carrier
from . import delivery, inventory, stage

PLAN = stage.HERE / "process.md"
TARGET = 82


def project(mode, fetch=False):
    require(not fetch, "read delivery from current checkout")
    stage.split(mode)
    snapshot = delivery.BASE / mode
    meta = (snapshot / "delivery.json").read_bytes()
    blob = (snapshot / "delivery.tar.xz").read_bytes()
    record = json.loads(meta)
    files = delivery.recover(blob)
    identity = inventory.match(mode, record, blob, files)
    index = json.loads(inventory.LOCK.read_bytes())
    require(
        index["rows"][mode] == identity
        and index["freeze"] == delivery.FREEZE
        and formatted(record) == meta
        and record["approved"] is record["physical"] is False
        and record["decision"] == "HOLD",
        "different delivery",
    )
    delivery.audit_sources(mode, files)
    require(
        GDS == delivery.GDS
        and GATES == delivery.NET
        and digest(files[PNL]) == record["files"][PNL],
        "geometry and powered logic",
    )
    meta = {**record, "pin": record["run_data"], "net_sha256": record["files"][GATES]}
    return (meta, files[GATES], files[delivery.SDC], files[delivery.SPEF]), files


def context():
    return SimpleNamespace(
        stage=SimpleNamespace(
            TARGET=TARGET, PLAN=digest(PLAN.read_bytes()), MODES=stage.MODES
        ),
        LOCK=digest(inventory.LOCK.read_bytes()),
        inspect=project,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=stage.MODES)
    cli.add_argument(
        "--run",
        action="store_true",
        help="run the existing isolated DRC, LVS and extraction jobs",
    )
    opts = cli.parse_args()
    if opts.run:
        carrier.perform(opts.mode, False, pair=context())
    else:
        source, files = project(opts.mode)
        print(
            opts.mode,
            source[0]["pin"]["run"],
            digest(files[GDS]),
            digest(files[PNL]),
            "HOLD",
        )
