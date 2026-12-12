"""Reproduce the flat LVS failure. Isolate label scope without changing any mask polygon."""

import argparse
import json
import re
import struct
from collections import Counter
from pathlib import Path

from manufacturing.records import TOP, digest, formatted, require

from .run import DEFAULT, compare, one, setup
from .schematic import BASE, FAULTS, PORTS, sv1

ORIGINAL = "f023f8aeed2b7119b06e39db876e35f79eee7ab7e8113fbf836f4b5ae76a245f"


def without_device_text(data):
    """Keep all top-level records verbatim and omit only full layer 8/25 TEXT elements below."""
    p = 0
    current = None
    in_text = None
    kept = bytearray()
    labels = {}
    intervals = []
    ports = []
    while p < len(data):
        length, tag = struct.unpack_from(">HH", data, p)
        require(
            length >= 4 and length % 2 == 0 and p + length <= len(data),
            "invalid record",
        )
        val = data[p + 4 : p + length]
        if tag == 0x0606:
            current = val.rstrip(b"\0").decode("ascii")
        if tag == 0x0C00:
            require(in_text is None and current, "malformed text")
            in_text = p
            labels = {}
        if in_text is not None:
            require(
                tag
                in (
                    0x0C00,
                    0x0D02,
                    0x1602,
                    0x1003,
                    0x1906,
                    0x1100,
                    0x1701,
                    0x1A01,
                    0x1B05,
                )
                and tag not in labels,
                "non-text in omission",
            )
            labels[tag] = val
            if tag == 0x1100:
                layer, kind = (
                    int.from_bytes(labels[k], "big") for k in (0x0D02, 0x1602)
                )
                text = labels[0x1906].rstrip(b"\0").decode("ascii")
                if current == TOP:
                    require(
                        (layer, kind) == (50, 25) and text in PORTS,
                        "unknown macro label",
                    )
                    ports.append(text)
                    kept.extend(data[in_text : p + length])
                else:
                    require(
                        (layer, kind) == (8, 25)
                        and current.startswith("sg13cmos5l_")
                        and re.fullmatch(r"\w+", text),
                        "unexpected child text",
                    )
                    intervals.append((in_text, p + length))
                in_text = None
        else:
            kept.extend(data[p : p + length])
        if tag == 0x0700:
            current = None
        p += length
    require(
        in_text is None
        and tag == 0x0400
        and len(intervals) == 210
        and sorted(ports) == sorted(PORTS),
        "unexpected design or missing pin",
    )
    # Inserting every omitted element by its exact byte boundaries must recover the input.
    start = 0
    prev = 0
    for a, b in intervals:
        require(data[prev:a] == kept[start : start + a - prev], "non-text change")
        start += a - prev
        prev = b
    require(kept[start:] == data[prev:], "changed file suffix")
    return bytes(kept), {
        "original": digest(data),
        "diagnostic": digest(bytes(kept)),
        "removed_cell_text": len(intervals),
        "retained_ports": sorted(ports),
        "distinct_byte_positions_sha256": digest(formatted(intervals)),
    }


def port_view(path):
    from klayout import db

    x = db.LayoutVsSchematic()
    x.read(str(path))
    entries = Counter()
    examples = []
    for issue in x.each_log_entry():
        entries[str(issue.severity)] += 1
        if len(examples) < 5:
            examples.append(issue.message[:180])
    pairs = list(x.xref().each_circuit_pair())
    require(len(pairs) == 1, "not a flat extraction")
    ports = {p.upper() for p in PORTS}

    def view(c):
        pins = [p.name() for p in c.each_pin()]
        return {
            "pins": len(pins),
            "macro_names": len(ports & {s.upper() for s in pins}),
            "most_common": Counter(pins).most_common(7),
        }

    info = {
        "log_counts": dict(entries),
        "examples": examples,
        "first": view(pairs[0].first()),
        "second": view(pairs[0].second()),
    }
    print("Flat view", json.dumps(info, sort_keys=True), flush=True)
    return info


def examine(pdk):
    deck, lib = setup(pdk)
    inventory = sv1(lib)
    directory = BASE / "sv1"
    first = compare(deck, directory, "flat", "reference")
    data = {
        "deck": digest(deck.read_bytes()),
        "tool": "0.30.14",
        "pdk": inventory["revision"],
        "mode": "flat",
        "authorized": False,
        "physical": False,
        "inventory_sha256": digest(formatted(inventory)),
        "results": {"reference": first},
    }
    original = formatted(data)
    (directory / "flat.json").write_bytes(original)
    print("Original outcome", digest(original), "target", ORIGINAL, flush=True)
    require(
        not first["match"] and digest(original) == ORIGINAL,
        "different original outcome",
    )
    receipt = port_view(directory / "flat/reference/layout.lvsdb")
    # Only the diagnostic directory receives a derived GDS file. It cannot
    # be selected by any of the kit assembly or delivery paths.
    raw = (directory / "layout.gds").read_bytes()
    subset, summary = without_device_text(raw)
    summary["original_view"] = receipt
    summary["original_match"] = False
    dest = BASE / "top_labels"
    dest.mkdir(exist_ok=False)
    for name in FAULTS:
        f = name + ".cir"
        (dest / f).write_bytes((directory / f).read_bytes())
    (dest / "layout.gds").write_bytes(subset)
    require(digest(raw) == inventory["gds_sha256"], "wrong archived layout")
    temp = dict(
        inventory,
        diagnostic_only=True,
        archived_gds_sha256=inventory["gds_sha256"],
        gds_sha256=digest(subset),
    )
    (dest / "inventory.json").write_bytes(formatted(temp))
    (directory / "labels.json").write_bytes(formatted(summary))
    one("top_labels", temp, deck, "flat")
    summary["diagnostic_view"] = port_view(dest / "flat/reference/layout.lvsdb")
    summary["diagnostic_match"] = True
    summary["approved"] = False
    require((directory / "layout.gds").read_bytes() == raw, "input mutated")
    (directory / "labels.json").write_bytes(formatted(summary))
    print("Label experiment", digest(formatted(summary)), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pdk", type=Path, default=DEFAULT)
    examine(p.parse_args().pdk)
