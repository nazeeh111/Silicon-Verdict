"""Retain lossless records and check the four independent process runs.

The download is restricted to the registered public builds. The default
review path is entirely offline and decodes one layout at a time.
"""

import argparse
import io
import json
import re
import zipfile
from pathlib import Path

from manufacturing import dsp_pex
from manufacturing.records import digest, formatted, require

from ..bypass.design import write
from ..encoded.layout import collect, device
from . import delivery, process, stage

RUNS = {
    "carrytile-b112": 52510389396,
    "carryfliptile-b112": 52510411462,
    "carrytile-b108": 52510428845,
    "carryfliptile-b108": 52510448599,
}
REV = "fb662ee6e69b3ab5e1fb3c53ed1eeddbc299e1b3"
ROOT = stage.HERE / "devices"
REVIEW = stage.HERE / "process-records.json"


def verified_run(mode):
    run = RUNS[mode]
    endpoint = f"runs/{run}"
    row = json.loads(collect.api(endpoint))
    require(
        row["repository"]["full_name"]
        == row["head_repository"]["full_name"]
        == delivery.base.REPO
        and row["repository"]["private"] is False
        and row["head_sha"] == REV
        and row["head_branch"] == "main"
        and row["event"] == "workflow_dispatch"
        and row["conclusion"] == "success"
        and row["run_attempt"] == 1
        and row["path"] == ".github/workflows/reproduce.yml"
        and row["html_url"] == delivery.base.ROOT_URL + str(run),
        "unregistered check",
    )
    (artifact,) = json.loads(collect.api(endpoint + "/artifacts"))["artifacts"]
    require(
        artifact["name"] == "audit-process-tile-carrier-" + REV
        and re.fullmatch("sha256:[0-9a-f]{64}", artifact["digest"])
        and 0 < artifact["size_in_bytes"] <= 40_000_000,
        "process archive",
    )
    raw = collect.api(f"artifacts/{artifact['id']}/zip")
    require(
        len(raw) == artifact["size_in_bytes"]
        and "sha256:" + digest(raw) == artifact["digest"],
        "external receipt digest",
    )
    return raw, {
        "run": run,
        "artifact": artifact["id"],
        "revision": REV,
        "attempt": row["run_attempt"],
        "archive_sha256": digest(raw),
        "archive_bytes": len(raw),
        "source": delivery.FREEZE,
        "completed": row["updated_at"],
    }


def verify_packet(mode, meta, packet, *, full=False):
    require(
        meta["schema"] == "sv-direct-device-summary-1"
        and meta["mode"] == mode
        and mode in RUNS
        and meta["approved"] is meta["physical"] is False
        and meta["decision"] == "HOLD"
        and meta["measurements"] == 0
        and digest(packet) == meta["packet"],
        "incorrect process packet",
    )
    values = device.recover(packet)
    require(
        {k: digest(v) for k, v in values.items()} == meta["networks"], "process content"
    )
    doc, choice = device.validate_project(mode, values, process.context(), full=full)
    require(
        set(meta["members"]) == set(device.NAMES)
        and all(
            meta["members"][k] == digest(values[k])
            for k in device.NAMES
            if k not in device.NETS
        ),
        "incomplete process observations",
    )
    return values, doc, choice


def archive(mode, raw):
    prefix = "ui/direct-process/" + mode
    members = {device.PREFIX + k + ".json": k for k in device.NAMES}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        require(
            sorted(z.namelist()) == sorted([*members, prefix + ".xz", prefix + ".json"])
            and all(
                0 < r.file_size <= device.MAX
                and not r.flag_bits & 1
                and r.compress_type in (0, 8)
                for r in z.infolist()
            ),
            "process ZIP inventory",
        )
        packet = z.read(prefix + ".xz")
        meta = json.loads(z.read(prefix + ".json"))
        values, _, _ = verify_packet(mode, meta, packet)
        for name, k in members.items():
            body = z.read(name)
            require(digest(body) == meta["members"][k], "source member checksum")
            if k in device.NETS:
                body = dsp_pex.unpack(json.loads(body)).encode("ascii")
            require(values[k] == body, "circuit or report text changed")
    return packet, meta


def check(mode, folder=ROOT, *, fetch=False, full=False):
    p = folder / (mode + ".xz")
    r = folder / (mode + ".json")
    if fetch and not (p.exists() or r.exists()):
        raw, origin = verified_run(mode)
        packet, meta = archive(mode, raw)
        del raw
        write(
            folder,
            {p.name: packet, r.name: formatted({"source": origin, "record": meta})},
        )
    note = json.loads(r.read_bytes())
    origin = note["source"]
    require(
        formatted(note) == r.read_bytes()
        and origin["revision"] == REV
        and origin["run"] == RUNS[mode]
        and origin["attempt"] == 1
        and origin["source"] == delivery.FREEZE
        and type(origin["artifact"]) is int
        and origin["artifact"] > 0
        and 0 < origin["archive_bytes"] <= 40_000_000
        and re.fullmatch("[a-f0-9]{64}", origin["archive_sha256"]),
        "run linkage",
    )
    values, doc, choice = verify_packet(mode, note["record"], p.read_bytes(), full=full)
    print(
        mode,
        sum(map(len, values.values())),
        "original bytes",
        p.stat().st_size,
        "compressed bytes",
        flush=True,
    )
    for k, row in doc["layouts"].items():
        print(
            k,
            "markers",
            row["drc"]["markers"],
            row["drc"]["violations"],
            {name: v["match"] for name, v in row["devices"].items()},
            flush=True,
        )
    return doc, choice


def manifest(folder):
    result = {}
    for mode, run in RUNS.items():
        doc = json.loads((folder / (mode + ".json")).read_bytes())
        result[mode] = {
            "run": run,
            "receipt": digest(formatted(doc)),
            "packet": digest((folder / (mode + ".xz")).read_bytes()),
            "members": doc["record"]["members"],
        }
    return formatted(
        {
            "schema": "sv-direct-deck-index-1",
            "source": REV,
            "freeze": delivery.FREEZE,
            "plan": digest(process.PLAN.read_bytes()),
            "approved": False,
            "integrated": False,
            "decision": "HOLD",
            "physical": False,
            "measurements": 0,
            "records": result,
        }
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--mode", choices=RUNS)
    cli.add_argument(
        "--full",
        action="store_true",
        help="reconstruct all layouts and recount extracted capacitors",
    )
    cli.add_argument(
        "--fetch",
        action="store_true",
        help="download and compare the first public jobs",
    )
    cli.add_argument("--out", type=Path)
    cli.add_argument("--index", action="store_true")
    args = cli.parse_args()
    require(not args.fetch or args.out is not None, "set an explicit storage path")
    require(
        not args.index or (args.mode is None and not args.out),
        "check every archive before indexing",
    )
    path = args.out or ROOT
    for mode in [args.mode] if args.mode else RUNS:
        check(mode, path, fetch=args.fetch, full=args.full)
    if args.index:
        write(stage.HERE, {REVIEW.name: manifest(path)})
    if not args.mode and not args.out:
        require(manifest(path) == REVIEW.read_bytes(), "archive identity")
