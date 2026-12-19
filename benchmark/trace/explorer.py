"""Compact offline presentation of all fixed comparisons and source programs."""

import argparse
import json
import zlib
from base64 import b64encode
from fractions import Fraction
from pathlib import Path

from manufacturing.records import digest, require

from . import assess, blocks, issue, seal

ROOT = Path(__file__).resolve().parents[2] / "docs/carry"
RULES = ("product", "fitted", "period", "ticks", "logic_depth", "inverse_fpga", "area")
END = ("cost", "left", "right")


def layout_data(row):
    return {
        "period": {c: x["period_fs"] for c, x in row["timing"].items()},
        "hold": min(x["hold_fs"] for x in row["timing"].values()),
        "area": row["area_nm2"],
        "antenna": row["antenna"],
        "markers": row["router_markers"],
        "clean": row["clean"],
        "cap": row["signal_cap_aF"],
        "cells": row["instances"],
    }


def packed(v):
    raw = json.dumps(
        v, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode()
    obj = zlib.compressobj(level=9, wbits=31)
    body = obj.compress(raw) + obj.flush()
    require(zlib.decompress(body, 31) == raw, "source compression")
    return b64encode(body).decode()


def rank(key, v):
    m = min(v.values())
    return {
        "order": sorted(key, key=v.get),
        "rank": {t: 1 + sum(x < v[t] for x in v.values()) for t in key},
        "best": [t for t in key if v[t] == m],
    }


def generate():
    board = issue.read()
    plans = json.loads(seal.FORECAST.read_bytes())
    require(digest(seal.FORECAST.read_bytes()) == seal.LOCK, "forecast provenance")
    records = json.loads(seal.document(assess.TARGET))
    score = json.loads(assess.SCORES.read_bytes())
    require(
        digest(assess.SCORES.read_bytes()) == assess.REPORT
        and digest(seal.document(assess.TARGET)) == assess.ROUTES,
        "reported outcomes",
    )
    groups = {}
    for name, v in score["arms"].items():
        groups[name] = {}
        for key, filter_name in (("all", "all"), ("eligible", "checked")):
            actual = v[key]
            groups[name][filter_name] = {
                "ids": actual["tasks"],
                "size": actual["size"],
                "policy": {
                    p: [
                        s["optimal"],
                        float(Fraction(s["mean"])) * 100,
                        float(Fraction(s["worst"])) * 100,
                    ]
                    for p, s in actual["policy"].items()
                },
            }
    catalog = {}
    sources = {}
    for case, entry in sorted(records.items()):
        programs = entry["results"]
        original = plans["tasks"][case]
        observed = score["cases"][case]
        fields = board["tasks"][case]
        ids = [k for k in blocks.METHODS if k in programs]
        before = {}
        after = {}
        for r in RULES:
            m = "depth" if r == "logic_depth" else r
            q = {
                k: Fraction(
                    original["scores"][k] if r == "fitted" else original["proxy"][k][m]
                )
                for k in ids
            }
            pos = rank(ids, q)
            require(
                pos["order"] == original["ranking"][m]
                and pos["order"][0] == original["choices"][r],
                "forecast sort",
            )
            before[r] = {**pos, "value": {k: float(v) for k, v in q.items()}}
        for r in END:
            cost = {
                k: (
                    observed["observations"][k]["cost"]
                    if r == "cost"
                    else observed["observations"][k]["layouts"][r]["product"]
                )
                for k in ids
            }
            pos = rank(ids, cost)
            after[r] = {**pos, "value": {k: str(v) for k, v in cost.items()}}
        text = {}
        meta = {}
        for name, val in programs.items():
            t = fields["decisions"][name]["task"]
            rtl = blocks.rtl(fields["width"], fields["operation"], t["graph"])
            require(
                digest(rtl.encode()) == val["source"] == original["sources"][name],
                "RTL bytes",
            )
            text[name] = rtl
            meta[name] = {
                "sha": val["source"],
                "alias": [
                    k for k, x in fields["decisions"].items() if x["alias"] == name
                ],
                **{side: layout_data(item) for side, item in val["layouts"].items()},
            }
        sources[case] = packed(text)
        catalog[case] = {
            "arm": original["arm"],
            "op": fields["operation"],
            "n": fields["width"],
            "names": ids,
            "before": before,
            "after": after,
            "meta": meta,
            "run": entry["basis"]["run"],
            "evidence": entry["basis"]["git"],
            "flags": observed["flagged"],
            "choices": original["choices"],
            "opposing": original["disagreements"]["count"],
            "total": original["disagreements"]["total"],
        }
    require(
        len(catalog) == 24 and sum(len(z["names"]) for z in catalog.values()) == 261,
        "source coverage",
    )
    view = {
        "physical": False,
        "approved": False,
        "schema": "carry-desk-1",
        "forecasts": seal.LOCK,
        "outcomes": assess.REPORT,
        "prediction_commit": assess.batch.PUBLISHED,
        "cases": catalog,
        "groups": groups,
    }

    def js(name, obj):
        return (
            "globalThis."
            + name
            + "="
            + json.dumps(obj, sort_keys=True, allow_nan=False, separators=(",", ":"))
            + ";\n"
        ).encode()

    return {
        "data.js": js("SV_CARRY", view),
        "sources.js": js("SV_CARRY_SOURCE", sources),
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--export", action="store_true")
    o = cli.parse_args()
    for name, content in generate().items():
        path = ROOT / name
        if o.export:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as f:
                f.write(content)
        if name == "sources.js":
            # Compression can change across zlib builds. Match every decompressed payload.
            import base64

            def read(text):
                start = b"globalThis.SV_CARRY_SOURCE="
                require(
                    text.startswith(start) and text.endswith(b";\n"), "source wrapper"
                )
                data = json.loads(text[len(start) : -2])
                return {
                    k: zlib.decompress(base64.b64decode(v, validate=True), 31)
                    for k, v in data.items()
                }

            require(read(path.read_bytes()) == read(content), "source archive")
        else:
            require(path.read_bytes() == content, "score data drift")
        print(name, path.stat().st_size, "bytes", digest(path.read_bytes()))
