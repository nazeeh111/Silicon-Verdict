"""Preserve each exploratory 27a rerun and test its paired bare control."""

import argparse
import io
import json
import lzma
import struct
import zipfile
from pathlib import Path

from manufacturing import dsp_pex
from manufacturing.devices import drc, run
from manufacturing.panels import extract
from manufacturing.records import digest, formatted, require

from ...bypass.design import write
from . import collect, delivery, device, edge, edge_deck, survey

SOURCE = "b00afce4cd0db81f719b48edaaf0bb09b9ac38f0"
JOBS = {
    "carryfliptile-f8": (
        52427388249,
        18105193895,
        8457857,
        "155cb033ef01c78435c92a834dcd7362a610246fd1b76d94ee39167cbc62d1cd",
    ),
    "carryfliptile-f32": (
        52427435712,
        18105938514,
        8429723,
        "65cbf1284f5b5f0fb1d2e3375241d6e51fec51b2700f92c3f2bf77747309e2aa",
    ),
}
RECEIPTS = {
    "carryfliptile-f8": "1e00791fd7e355ce95a7818b9231d1b7f15885a7e9843363a7ec8827990921fe",
    "carryfliptile-f32": "e8cce1b1ad0b2f9c6e1cbd4056fd609dfe481d0bf63a190b5811744a796a4d55",
}
HOME = edge.OUT / "checks"
FIELDS = ("identity", "networks", "bare-checks", "filler-checks", *device.NETS)
SAME = b"same as the original bare SPICE under the pinned receipt\n"


def receive(mode):
    return receive_job(SOURCE, *JOBS[mode])


def receive_job(revision, number, artifact, size, h):
    entry = json.loads(collect.api(f"runs/{number}"))
    require(
        entry["head_sha"] == revision
        and entry["head_branch"] == "main"
        and entry["repository"]["full_name"]
        == entry["head_repository"]["full_name"]
        == delivery.REPO
        and entry["path"] == ".github/workflows/reproduce.yml"
        and entry["html_url"] == delivery.ROOT_URL + str(number)
        and entry["event"] == "workflow_dispatch"
        and entry["run_attempt"] == 1
        and entry["conclusion"] == "success",
        "unrecognized job",
    )
    source = collect.api(f"artifacts/{artifact}/zip")
    require(len(source) == size and digest(source) == h, "artifact digest")
    rows = {}
    hashes = {}
    with zipfile.ZipFile(io.BytesIO(source)) as z:
        allowed = {device.PREFIX + k + ".json" for k in FIELDS}
        require(set(z.namelist()) == allowed and len(z.infolist()) == 7, "file list")
        for k in FIELDS:
            name = device.PREFIX + k + ".json"
            require(0 < z.getinfo(name).file_size < 12_000_000, "archive member")
            raw = z.read(name)
            hashes[k] = digest(raw)
            if k in device.NETS:
                raw = dsp_pex.unpack(json.loads(raw)).encode("ascii")
            rows[k] = raw
    return rows, hashes


def compact(items):
    """Store the same frame format as the first study using this field order."""
    return device.compress(
        dict(zip(device.NAMES, (items[k] for k in FIELDS), strict=True))
    )


def expand(blob):
    items = device.recover(blob)
    return dict(zip(FIELDS, (items[k] for k in device.NAMES), strict=True))


def verify_headers(mode, records, *, expensive=False):
    ident = json.loads(records["identity"])
    original, _ = device.headers(mode)
    doc = json.loads(records["networks"])
    require(
        ident["mode"] == mode
        and ident["selection_sha256"] == edge_deck.LOCK[mode]
        and ident["source_receipt"] == device.PINS[mode]
        and ident["streams"]
        == json.loads((edge.OUT / (mode + ".json")).read_bytes())["streams"]
        and doc["identity"] == digest(records["identity"])
        and ident["netlists"] == original["netlists"]
        and all(
            r["decision"] == "HOLD"
            and r["physical"] is r["approved"] is r["integrated"] is False
            for r in (ident, doc)
        ),
        "identity",
    )
    if expensive:
        fresh, _, _ = edge_deck.identity(mode)
        require(formatted(fresh) == records["identity"], "different deck inputs")
    check_layout_rows(records, ident, original)
    return doc


def check_layout_rows(records, ident, original):
    for kind in ("bare", "filler"):
        row = json.loads(records[kind + "-checks"])
        inv = row["inventory"]
        stamp = ident["streams"][kind]
        rules = row["drc"]
        require(
            inv == {**original["layouts"]["bare"]["inventory"], "gds_sha256": stamp}
            and set(row["devices"]) == set(survey.EXPECTED)
            and all(
                type(t["match"]) is bool
                and t["layout_devices_before_simplification"] > 0
                for t in row["devices"].values()
            ),
            "netlist or LVS tests",
        )
        require(
            rules["tool"] == run.TOOL
            and rules["gds"] == stamp
            and rules["runner"] == drc.RUNNER
            and rules["main_deck"] == drc.MAIN
            and rules["checks"] == ["main", "antenna", "density", "sg13cmos5l_maximal"]
            and rules["markers"]
            == sum(sum(a.values()) for a in rules["violations"].values())
            and rules["runner_exit"] == int(bool(rules["markers"])),
            "DRC checks",
        )


def verify_data(mode, rows, *, full=False):
    doc = verify_headers(mode, rows, expensive=full)
    entry, _ = device.checked(mode)
    return verify_networks(rows, doc, entry["content_sha256"]["bare"], full=full)


def verify_networks(rows, doc, bare_sha, *, full):
    for k in device.NETS:
        net = doc["networks"][k]
        require(
            digest(rows[k]) == net["text_sha256"]
            and net["gds"] == json.loads(rows["identity"])["streams"][k]
            and net["capacitors"]
            == net["elements"]["C"]
            == sum(net["signs"].values())
            > 0,
            "SPICE file mismatch",
        )
    same = digest(rows["bare"]) == bare_sha
    if full:
        nets = {
            k: extract.read_text(
                formatted(dsp_pex.pack(rows[k].decode("ascii"))), doc["networks"][k]
            )
            for k in device.NETS
        }
        require(
            dsp_pex.scores(nets) == doc["spelling"]
            and extract.quantify(nets) == doc["numeric"],
            "network contrast",
        )
    return same


def metadata(mode, rows, payload, hashes, shared):
    run_id, artifact, size, h = JOBS[mode]
    return {
        "schema": "sv-boundary-archive-1",
        "mode": mode,
        "revision": SOURCE,
        "run": run_id,
        "artifact": artifact,
        "attempt": 1,
        "received_sha256": h,
        "received_bytes": size,
        "member_sha256": hashes,
        "content_sha256": {k: digest(v) for k, v in rows.items()},
        "shared_bare": shared,
        "archive_sha256": digest(payload),
        "decision": "HOLD",
        "physical": False,
        "approved": False,
        "integrated": False,
    }


def collect_one(mode, folder):
    if (folder / (mode + ".xz")).exists() or (folder / (mode + ".json")).exists():
        return replay(mode, folder)
    rows, hashes = receive(mode)
    shared = verify_data(mode, rows)
    short = dict(rows)
    if shared:
        short["bare"] = SAME
    payload = compact(short)
    require(expand(payload) == short, "lossless archive")
    report = metadata(mode, rows, payload, hashes, shared)
    require(digest(formatted(report)) == RECEIPTS[mode], "different archive identity")
    write(folder, {mode + ".xz": payload, mode + ".json": formatted(report)})
    print(mode, len(payload), shared, digest(formatted(report)), flush=True)


def checked(mode, folder):
    require(mode in JOBS, "unknown study")
    body = (folder / (mode + ".json")).read_bytes()
    require(digest(body) == RECEIPTS[mode], "receipt digest")
    report = json.loads(body)
    blob = (folder / (mode + ".xz")).read_bytes()
    require(
        body == formatted(report)
        and report["mode"] == mode
        and digest(blob) == report["archive_sha256"]
        and report["decision"] == "HOLD"
        and report["physical"] is report["approved"] is report["integrated"] is False,
        "archived selection",
    )
    return report, blob


def headers(mode, folder=HOME):
    report, blob = checked(mode, folder)
    rows = {}
    with lzma.open(io.BytesIO(blob)) as f:
        for name in FIELDS[:4]:
            size = struct.unpack(">I", f.read(4))[0]
            require(0 < size < 2_000_000, "header size")
            raw = f.read(size)
            require(
                digest(raw)
                == report["content_sha256"][name]
                == report["member_sha256"][name],
                "header",
            )
            rows[name] = raw
    verify_headers(mode, rows)
    return {k: json.loads(v) for k, v in rows.items()}


def replay(mode, folder=HOME, *, full=False):
    receipt, payload = checked(mode, folder)
    rows = expand(payload)
    headers(mode, folder)
    if rows["bare"] == SAME:
        _, old = device.checked(mode)
        rows["bare"] = device.recover(old)["bare"]
    shared = verify_data(mode, rows, full=full)
    require(
        receipt == metadata(mode, rows, payload, receipt["member_sha256"], shared),
        "receipt",
    )
    net = json.loads(rows["networks"])
    print(
        mode,
        "bare SPICE identical",
        shared,
        "sums fF",
        {k: v["sum_fF"] for k, v in net["numeric"].items()},
        "HOLD",
        flush=True,
    )
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=HOME)
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--receive", action="store_true")
    parser.add_argument("--mode", choices=edge.MODES)
    opts = parser.parse_args()
    for m in (opts.mode,) if opts.mode else edge.MODES:
        if opts.receive:
            collect_one(m, opts.folder)
        if not opts.receive or opts.full:
            replay(m, opts.folder, full=opts.full)
