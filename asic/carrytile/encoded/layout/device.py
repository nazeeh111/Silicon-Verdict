"""Collect and validate the six public deck experiments without cloning any archive."""

import argparse
import io
import json
import lzma
import re
import struct
import zipfile
from pathlib import Path

from characterization.shuttle27 import process as decks
from characterization.shuttle27 import technology
from manufacturing import dsp_pex
from manufacturing.devices import drc, run, schematic
from manufacturing.extraction import probe
from manufacturing.panels import extract
from manufacturing.records import digest, formatted, require

from ...bypass.design import write
from ...density78 import carrier, process_check
from . import collect, delivery, process, stage

HOME = stage.HERE / "devices"
SOURCE = "595c4da6278e5d1974448e20364501c85b9019ea"
RUNS = {
    "carrytile-f0": 52409688721,
    "carrytile-f8": 52408872335,
    "carrytile-f32": 52409886382,
    "carryfliptile-f0": 52409763454,
    "carryfliptile-f8": 52409566145,
    "carryfliptile-f32": 52410009229,
}
FAILED = 52409763454
PINS = {
    "carrytile-f0": "324becef3f9c8c120c0e9423d0f427c295714ea67807ea82b840e8e8fe67e779",
    "carrytile-f8": "ab55782c0a52d28c2fd5b7a47c332dff14225e92275212b35ff5e736311dee3f",
    "carrytile-f32": "7c426c27fc031826a6b01950a859edb42abfb32aa148c6faa048e11aede79b55",
    "carryfliptile-f0": "a916b23f76e38615b257cf05bdc440b1ac0395363b36b7042fb59253fedca594",
    "carryfliptile-f8": "9bbdf35120b9a64e0651a42a631be06119fcb66980243216bee6c269a50a553a",
    "carryfliptile-f32": "abf34f0222e043c546a694fe451d1199929bdd6272a6057a8f4cd7f7e83dee72",
}
NAMES = (
    "comparison",
    "selection",
    "bare-checks",
    "filler-checks",
    "bare",
    "filler",
    "drawing",
)
NETS = NAMES[4:]
PREFIX = "carrier27/tile-edge/reports/"
ACT = "process-tile-carrier"
MAX = 128 * 1024 * 1024


def run_data(mode):
    run_id = RUNS[mode]
    path = f"runs/{run_id}"
    data = json.loads(collect.api(path))
    require(
        data["repository"]["full_name"] == delivery.REPO
        and data["head_repository"]["full_name"] == delivery.REPO
        and data["repository"]["private"] is False
        and data["head_sha"] == SOURCE
        and data["head_branch"] == "main"
        and data["path"] == ".github/workflows/reproduce.yml"
        and data["event"] == "workflow_dispatch"
        and data["html_url"] == delivery.ROOT_URL + str(run_id)
        and data["conclusion"] == "success"
        and data["run_attempt"] == (2 if run_id == FAILED else 1),
        "incomplete or unregistered run",
    )
    artifacts = json.loads(collect.api(path + "/artifacts"))["artifacts"]
    require(
        len(artifacts) == 1 and artifacts[0]["name"] == "audit-" + ACT + "-" + SOURCE,
        "unknown results",
    )
    item = artifacts[0]
    require(
        0 < item["size_in_bytes"] < 20_000_000
        and re.fullmatch("sha256:[0-9a-f]{64}", item["digest"]),
        "archive identity",
    )
    raw = collect.api(f"artifacts/{item['id']}/zip")
    require(
        digest(raw) == item["digest"][7:] and len(raw) == item["size_in_bytes"],
        "artifact hash",
    )
    saved = {}
    hashes = {}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names = {PREFIX + k + ".json" for k in NAMES}
        require(
            len(z.infolist()) == len(names) and set(z.namelist()) == names,
            "unexpected deck records",
        )
        for k in NAMES:
            name = PREFIX + k + ".json"
            require(0 < z.getinfo(name).file_size < 12_000_000, "member too large")
            body = z.read(name)
            hashes[k] = digest(body)
            if k in NETS:
                text = dsp_pex.unpack(json.loads(body))
                require(type(text) is str and text.isascii(), "unexpected network text")
                saved[k] = text.encode("ascii")
            else:
                saved[k] = body
    meta = {
        "schema": "sv-f-device-audit-1",
        "mode": mode,
        "run": run_id,
        "commit": SOURCE,
        "attempt": data["run_attempt"],
        "job_revision": collect.SOURCE,
        "artifact": item["id"],
        "received_sha256": digest(raw),
        "members": hashes,
        "received_size": len(raw),
        "created": data["created_at"],
        "completed": data["updated_at"],
        "decision": "HOLD",
        "evidence": "extraction_and_deck_checks",
        "integrated": False,
        "approved": False,
        "physical": False,
    }
    return saved, meta


def validate(mode, parts, *, full=False):
    return validate_project(mode, parts, process.context(), full=full)


def validate_project(mode, parts, view, *, full=False):
    require(set(parts) == set(NAMES), "incomplete deck evidence")
    for value in parts.values():
        require(
            not re.search(
                rb"/Users/|/private/var/|/var/folders/|github_pat_|ghp_[A-Za-z0-9]|sk-proj-|BEGIN PRIVATE KEY|TOKEN=[a-zA-Z0-9]",
                value,
            ),
            "unexpected private bytes",
        )
    doc = json.loads(parts["comparison"])
    choice = json.loads(parts["selection"])
    kit, files = view.inspect(mode)
    for item in (doc, choice):
        require(
            item["mode"] == mode
            and item["plan"] == view.stage.PLAN
            and item["inputs"] == view.LOCK
            and item["physical"] is item["integrated"] is item["approved"] is False
            and item["decision"] == "HOLD",
            "different study",
        )
    stamps = doc["streams"]
    require(
        doc["selection"] == digest(parts["selection"])
        and doc["delivery"] == digest(formatted(kit[0]))
        and doc["source"] == kit[0]["pin"]
        and doc["top"] == stage.TOP
        and stamps == choice["streams"]
        and set(stamps) == set(NETS)
        and len(set(stamps.values())) == 3
        and stamps["bare"] == kit[0]["gds_sha256"] == choice["copy"]["original"]
        and stamps["filler"] == choice["copy"]["diagnostic"]
        and doc["netlists"]
        == {k: digest(files[k]) for k in (process.PNL, process.GATES)},
        "broken geometry link",
    )
    require(
        doc["technology"] == technology.PIN
        and tuple(doc["revisions"]) == technology.REVISIONS
        and doc["klayout"] == run.TOOL
        and doc["lvs_deck"] == run.DECK
        and doc["magic"] == probe.MAGIC
        and doc["technology_scripts"] == probe.PINS
        and doc["probe"] == digest((probe.HERE / "probe.tcl").read_bytes()),
        "wrong tool or PDK",
    )
    total = process_check.endpoint(choice)
    require(
        total == choice["copy"]["layers"]["M2"]["total_nm2"], "incomplete fill sequence"
    )
    require(
        set(doc["layouts"]) == set(decks.KINDS) == {"bare", "filler"},
        "layout observations",
    )
    reference = doc["layouts"]["bare"]["inventory"]
    for label, row in doc["layouts"].items():
        require(
            parts[label + "-checks"] == formatted(row), "inconsistent separate checks"
        )
        inv = row["inventory"]
        require(
            inv == {**reference, "gds_sha256": stamps[label]}
            and inv["pnl_sha256"] == digest(files[process.PNL])
            and inv["instances"]
            == sum(inv["by_type"].values())
            == kit[0]["locations"]["total_components"]
            and inv["revision"] == technology.REVISIONS[1]
            and inv["library_sha256"] == schematic.SPICE
            and inv["cdl_sha256"] == schematic.CDL
            and inv["physical"] is inv["authorization"] is False,
            "device census or nominal geometry",
        )
        tests = row["devices"]
        require(
            set(tests) == set(schematic.FAULTS)
            and all(
                type(x["match"]) is bool
                and x["layout_devices_before_simplification"] > 0
                for x in tests.values()
            ),
            "missing LVS control",
        )
        rules = row["drc"]
        require(
            set(rules) == set(decks.DRC_KEYS)
            and rules["tool"] == run.TOOL
            and rules["gds"] == stamps[label]
            and rules["runner"] == drc.RUNNER
            and rules["main_deck"] == drc.MAIN
            and rules["checks"] == ["main", "antenna", "density", "sg13cmos5l_maximal"]
            and rules["markers"]
            == sum(sum(v.values()) for v in rules["violations"].values())
            and rules["markers_present"] is bool(rules["markers"])
            and rules["runner_exit"] == int(bool(rules["markers"])),
            "DRC coverage",
        )
    require(set(doc["networks"]) == set(NETS), "SPICE controls")
    for label, row in doc["networks"].items():
        require(
            row["text_sha256"] == digest(parts[label])
            and row["gds"] == stamps[label]
            and row["capacitors"]
            == sum(row["signs"].values())
            == row["elements"]["C"]
            > 0,
            "extracted content",
        )
    if full:
        require(
            {
                k: digest(v)
                for k, v in carrier.restore(choice, files[process.GDS]).items()
            }
            == stamps,
            "stream reconstruction",
        )
        caps = {
            k: extract.read_text(
                formatted(dsp_pex.pack(parts[k].decode("ascii"))), doc["networks"][k]
            )
            for k in NETS
        }
        require(
            doc["spelling"] == dsp_pex.scores(caps)
            and doc["numeric"] == extract.quantify(caps),
            "numeric contrast",
        )
    return doc, choice


def compress(data):
    encoder = lzma.LZMACompressor(format=lzma.FORMAT_XZ, preset=2)
    packet = []
    require(
        set(data) == set(NAMES) and sum(map(len, data.values())) <= MAX, "network size"
    )
    for item in NAMES:
        body = data[item]
        packet.append(encoder.compress(struct.pack(">I", len(body))))
        packet.append(encoder.compress(body))
    packet.append(encoder.flush())
    return b"".join(packet)


def recover(raw):
    reader = lzma.LZMADecompressor(format=lzma.FORMAT_XZ, memlimit=64 << 20)
    data = {}
    remaining = MAX
    for key in NAMES:
        require(not reader.eof, "missing member")
        prefix = reader.decompress(raw, max_length=4)
        raw = b""
        require(len(prefix) == 4 and not reader.eof, "missing size")
        size = struct.unpack(">I", prefix)[0]
        require(0 < size <= remaining, "member bound")
        data[key] = reader.decompress(b"", max_length=size)
        require(len(data[key]) == size, "truncated evidence")
        remaining -= size
    if not reader.eof:
        require(reader.decompress(b"", max_length=1) == b"", "extra member")
    require(reader.eof and not reader.unused_data, "trailing data")
    return data


def capture(mode, folder):
    require(mode in RUNS, "unknown mode")
    if (folder / (mode + ".xz")).exists() or (folder / (mode + ".json")).exists():
        return read(mode, folder)
    values, doc = run_data(mode)
    summary, sel = validate(mode, values)
    print(
        mode,
        {k: row["drc"]["markers"] for k, row in summary["layouts"].items()},
        sel["copy"]["layers"]["M2"]["reached"],
        flush=True,
    )
    blob = compress(values)
    require(values == recover(blob), "storage round trip")
    doc["archive_sha256"] = digest(blob)
    doc["content_sha256"] = {k: digest(v) for k, v in values.items()}
    require(digest(formatted(doc)) == PINS[mode], "different recompressed archive")
    write(folder, {mode + ".xz": blob, mode + ".json": formatted(doc)})
    print(
        mode,
        doc["run"],
        doc["received_size"],
        len(blob),
        doc["archive_sha256"],
        flush=True,
    )
    return summary, sel


def checked(mode, folder=HOME):
    """Return only the pinned receipt and compressed bytes."""
    require(mode in RUNS, "unknown panel")
    body = (folder / (mode + ".json")).read_bytes()
    require(digest(body) == PINS[mode], "unregistered device receipt")
    doc = json.loads(body)
    blob = (folder / (mode + ".xz")).read_bytes()
    require(
        doc["schema"] == "sv-f-device-audit-1"
        and doc["job_revision"] == collect.SOURCE
        and doc["attempt"] == (2 if RUNS[mode] == FAILED else 1)
        and body == formatted(doc)
        and doc["archive_sha256"] == digest(blob)
        and doc["run"] == RUNS[mode]
        and doc["mode"] == mode
        and doc["decision"] == "HOLD"
        and doc["commit"] == SOURCE
        and doc["physical"] is doc["integrated"] is doc["approved"] is False,
        "device packet",
    )
    return doc, blob


def headers(mode, folder=HOME):
    """Authenticate the whole packet but expand just the two small JSON reports."""
    doc, blob = checked(mode, folder)
    outputs = []
    with lzma.open(io.BytesIO(blob)) as stream:
        for key in NAMES[:2]:
            size = struct.unpack(">I", stream.read(4))[0]
            require(0 < size < 2_000_000, "large header")
            raw = stream.read(size)
            require(
                len(raw) == size
                and digest(raw) == doc["content_sha256"][key] == doc["members"][key],
                "header mismatch",
            )
            outputs.append(json.loads(raw))
    return tuple(outputs)


def read(mode, folder=HOME, *, full=False):
    doc, blob = checked(mode, folder)
    data = recover(blob)
    require(
        doc["content_sha256"] == {k: digest(v) for k, v in data.items()}
        and all(doc["members"][k] == digest(data[k]) for k in NAMES if k not in NETS),
        "member hashes",
    )
    return validate(mode, data, full=full)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=stage.MODES)
    parser.add_argument("--folder", type=Path, default=HOME)
    parser.add_argument(
        "--receive",
        action="store_true",
        help="get missing registered reports via the local GitHub CLI",
    )
    parser.add_argument(
        "--full",
        action="store_true",
        help="rebuild GDS controls and recount SPICE capacitors",
    )
    args = parser.parse_args()
    for m in (args.mode,) if args.mode else stage.MODES:
        if args.receive:
            capture(m, args.folder)
        else:
            doc, sel = read(m, args.folder, full=args.full)
            print(
                m,
                sel["copy"]["layers"]["M2"]["total_nm2"],
                doc["numeric"]["bare"]["sum_fF"],
                "HOLD",
                flush=True,
            )
