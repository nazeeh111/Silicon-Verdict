"""Reconstruct placed cell regions from both original DEF and the mapped cone identities."""

import argparse
import json
import re
import struct
import zlib
from collections import Counter, defaultdict
from io import BytesIO
from zipfile import ZipFile

from asic.accumulator.placement import CMOS, LIB, dimensions
from asic.deployment.witness import position
from characterization import library
from manufacturing.panels import bounds, vault
from manufacturing.records import TOP, digest, formatted, require

from . import design, graph

WIDTH, HEIGHT, ROW = 202080, 313740, 3780
PALETTE = ("#2159ac", "#b85023", "#007b6c", "#8253a9", "#cbd3dc")
HOME = design.HERE / "records"
SIZES = HOME / "widths.json"
PIN = "ab5129b2bb72b3e62296dd7c8f69a8fe0e9f6eed008847323a2004c4ad49817b"


RASTERS = {
    "mixed": "828db3130377f222c9abe59e6f8158c14e19c2b937aee31ca06cecd2e44203a5",
    "swapped": "42ec787c7a1f2a47ef91063b9f56cef0b39fb02e07c67c088ff6e377eb4434db",
}


def same_plot(left, right):
    """The pinned PNG contains a single IDAT. Ignore the zlib implementation."""

    def read(buf):
        size = struct.unpack(">I", buf[33:37])[0]
        require(buf[37:41] == b"IDAT" and size + 57 == len(buf), "PNG IDAT")
        require(
            zlib.crc32(buf[37 : 41 + size])
            == int.from_bytes(buf[41 + size : 45 + size], "big"),
            "PNG CRC",
        )
        return buf[:33], zlib.decompress(buf[41 : size + 41]), buf[-12:]

    return read(left) == read(right)


def registered(fetch=False):
    library.verify(fetch)
    return {
        k: w for k, (w, h) in dimensions((CMOS / LIB).read_bytes()).items() if h == ROW
    }


def model_ports(source, compare=False):
    """Infer only the scalar I/O directions from the authenticated functional models."""
    table = {}
    for kind, body in re.findall(
        r"(?ms)^module\s+(sg13cmos5l_\w+)\b(.*?)\bendmodule\b", source.decode()
    ):
        output = re.findall(r"(?m)^\s*output\s+(X|Y|L_LO|L_HI)\s*;", body)
        if not output:
            continue
        require(
            len(output) == 1 and (kind, output[0]) not in table, "ambiguous interface"
        )
        pins = [
            k.strip()
            for line in re.findall(r"(?m)^\s*input\s+([^;]+);", body)
            for k in line.split(",")
        ]
        require(
            len(set(pins)) == len(pins) and all(re.fullmatch(r"\w+", k) for k in pins),
            "pin syntax",
        )
        key = (kind, output[0])
        table[key] = frozenset(pins)
        if compare:
            require(
                table[key] == graph.net.cell(*key)[1], "model and Liberty inputs differ"
            )
    require(len(table) == 54, "standard-cell interface inventory")
    return table


def sources(mode):
    packet = vault.read(mode)
    m = packet[f"signoff/{mode}-manifest.json"]
    report = json.loads((HOME / "launch" / (mode + "-report.json")).read_bytes())
    require(digest(m) == report["run_receipt"]["manifest_sha256"], "run manifest")
    h = json.loads(m)["files"]["final/def/" + TOP + ".def"]
    with ZipFile(BytesIO(packet["signoff/records.zip"])) as f:
        placed = f.read(h)
    with ZipFile(BytesIO(packet["original/tt_submission.zip"])) as z:
        net = z.read("tt_submission/" + TOP + ".v")
        require(
            digest(z.read("tt_submission/" + TOP + ".gds")) == report["gds_sha256"],
            "geometry",
        )
    require(
        digest(placed) == h and digest(net) == report["netlist"], "wrong DEF or netlist"
    )
    return placed, net, report, packet["models/sg13cmos5l_stdcell.v"]


def reconstruction(mode, widths, compare=False):
    raw, verilog, report, model = sources(mode)
    p = HOME / mode
    experiment = json.loads((p / "result.json").read_bytes())
    paths = json.loads((p / "chains.json").read_bytes())
    graph_model = graph.Network(
        verilog.decode(), interfaces=model_ports(model, compare)
    )
    registers = position(raw, graph_model.io)
    require(
        registers == experiment["placement"]
        and experiment["release"] == report
        and digest(formatted(paths)) == experiment["graph"]
        and dict(Counter(map(str, graph_model.users.values())))
        == paths["tables"]["cell_count_by_owner"],
        "matching cone or placement data missing",
    )
    lanes = {t: v for t, v in graph_model.users.items() if v != "mask"}
    for k, v in registers.items():
        if v["index"] < 96:
            lanes[k] = graph.role(v["index"])
    text = raw.decode()
    require("DIEAREA ( 0 0 ) ( 202080 313740 ) ;" in text, "outline")
    data = text.split("\nCOMPONENTS ")[1].split("\nEND COMPONENTS")[0].splitlines()
    placed = {}
    sites = defaultdict(list)
    objects = []
    locations = {}
    for line in data[1:]:
        z = re.fullmatch(
            r"\s+- (\S+) (\w+)(?: \+ SOURCE \w+)? \+ PLACED \( (\d+) (\d+) \) (N|S|FN|FS) ;",
            line,
        )
        require(z, "component syntax " + line[:103])
        name, cell, x, y, ori = z.groups()
        require(
            name not in placed and cell == graph_model.io.kind.get(name),
            "cell mismatch " + name,
        )
        if name in registers:
            require(ori == registers[name]["orientation"], "register orientation")
        w = widths[cell]
        x, y = int(x), int(y)
        require(
            x % 480 == w % 480 == y % ROW == 0
            and 0 <= x < x + w <= WIDTH
            and 0 <= y < y + ROW <= HEIGHT,
            "bounds",
        )
        sites[y].append((x, x + w))
        placed[name] = cell
        if cell.startswith(("sg13cmos5l_decap", "sg13cmos5l_fill")):
            continue
        lane = lanes.get(name)
        idx = design.ORDER[mode][lane] if lane is not None else 4
        locations[name] = len(objects)
        objects.append(
            [
                x,
                y,
                w,
                idx,
                lane,
                registers[name]["index"] if name in registers else None,
            ]
        )
    require(
        len(placed) == int(data[0].split()[0])
        and placed == graph_model.io.kind
        and all(
            a[1] <= b[0]
            for row in sites.values()
            for a, b in zip(sorted(row), sorted(row)[1:])
        ),
        "count or overlap",
    )
    require(set(lanes) <= locations.keys() and len(registers) == 124, "missing logic")
    sequences = {}
    for tag, rows in paths["tests"].items():
        out = []
        for lane, row in enumerate(rows):
            require(row["lane"] == lane, "lane order")
            if "path" not in row:
                require(row["status"] == "unresolved", "undeclared missing path")
                out.append(None)
                continue
            seq = [row["launch_q"].split("/")[0]] + [
                dst.split("/")[0] for _, _, _, dst in row["path"]
            ]
            require(
                seq[-1] == row["capture_d"].split("/")[0]
                and all(lanes.get(k) == lane for k in seq),
                "wrong cone",
            )
            out.append([locations[k] for k in seq])
        require(
            len(out) == 8
            and [i for i, v in enumerate(out) if v] == paths["stable"][tag],
            "coverage",
        )
        sequences[tag] = out
    return {
        "geometry": report["gds_sha256"],
        "netlist": digest(verilog),
        "def": digest(raw),
        "widths": PIN,
        "layout": mode,
        "physical": False,
        "approved": False,
        "units": "nm",
        "extent": [WIDTH, HEIGHT],
        "row": ROW,
        "palette": PALETTE,
        "cells": objects,
        "paths": sequences,
        "components": len(placed),
        "logic": len(objects),
        "per_method": dict(Counter(t[3] for t in objects)),
    }


def plot(data):
    """Cell footprints on the same linear scale, no placement or edge interpolation."""

    def chunk(kind, buf):
        return (
            struct.pack(">I", len(buf))
            + kind
            + buf
            + struct.pack(">I", zlib.crc32(kind + buf))
        )

    scale = 180
    w, h = round(WIDTH / scale), round(HEIGHT / scale)
    pixels = [bytearray([248, 250, 252]) * w for _ in range(h)]
    for x, y, dx, k, _, bit in data["cells"]:
        start, stop = round(x / scale), round((x + dx) / scale) - 1
        bottom = h - round(y / scale)
        color = bytes.fromhex(PALETTE[k][1:])
        for i in range(bottom - round(ROW / scale) + 1, bottom):
            fill = bytes((17, 36, 60)) if bit is not None and i >= bottom - 4 else color
            pixels[i][start * 3 : stop * 3] = fill * (stop - start)
    require(all(len(a) == w * 3 for a in pixels), "raster")
    head = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", head)
        + chunk(b"IDAT", zlib.compress(b"".join(b"\0" + a for a in pixels), 9))
        + chunk(b"IEND", b"")
    )


def run(mode, raw=False, fetch=False, write=False):
    width = SIZES.read_bytes()
    require(digest(width) == PIN, "library pin")
    if raw or fetch:
        require(formatted(registered(fetch)) == width, "incorrect LEF")
    answer = reconstruction(mode, json.loads(width), raw or fetch)
    destination = HOME / mode / "placement.json"
    figure = design.ROOT / "paper" / (mode + "-cells.png")
    for name, data in ((destination, formatted(answer)), (figure, plot(answer))):
        if write:
            with name.open("xb") as s:
                s.write(data)
        published = name.read_bytes()
        if name == figure:
            require(
                digest(published) == RASTERS[mode] and same_plot(published, data),
                "figure drift",
            )
        else:
            require(published == data, "different placement " + str(name))
    print(
        mode,
        answer["components"],
        answer["logic"],
        answer["per_method"],
        digest(figure.read_bytes()),
        flush=True,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for arg in ("raw", "fetch", "widths", "record"):
        cli.add_argument("--" + arg, action="store_true")
    x = cli.parse_args()
    if x.widths:
        require(PIN is None, "widths already issued")
        record = formatted(registered(x.fetch))
        with SIZES.open("xb") as w:
            w.write(record)
        print("LEF", digest(record))
    else:
        for name in bounds.MATCHED:
            run(name, x.raw, x.fetch, x.record)
