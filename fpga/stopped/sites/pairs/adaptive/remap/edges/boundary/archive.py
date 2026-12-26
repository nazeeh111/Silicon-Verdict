"""Recover both passive logs and Yosys witness values from the public runner."""

import argparse
import base64
import json
import zlib
from pathlib import Path

from ......check import formatted, need, sha
from . import formal, passive
from . import images as im


def pack(folder):
    pins, proof = folder / "pins", folder / "miter"
    data = {}
    for root, names in (
        (pins, ["pins.json", "iverilog.log", "verilator.log"]),
        (proof, ["formal.json", "proof.log"]),
    ):
        for name in names:
            buf = (root / name).read_bytes()
            if name == "proof.log":
                # Retain the three outcomes and full counterexample values.
                formal.assess(buf)
                start = buf.rindex(b"SAT proof finished")
                data["proof.log"] = sha(buf)
                data["answers.txt"] = (
                    "\n".join(
                        r
                        for r in buf[:start].decode("ascii").splitlines()
                        if r.startswith("SAT proof finished")
                    )
                    + "\n"
                    + buf[start:].decode("ascii")
                )
            else:
                data[name] = buf.decode("ascii")
    raw = formatted(data)
    need(len(raw) < 60000, "record too long")
    encoded = base64.b64encode(zlib.compress(raw, 9)).decode("ascii")
    return [
        f"BoundaryCopy {sha(raw)} {i} {encoded[i : i + 3200]}"
        for i in range(0, len(encoded), 3200)
    ]


def unpack(text):
    digest = None
    body = ""
    for row in text.splitlines():
        marker, value, index, block = row.split(" ")
        if digest is None:
            digest = value
        need(
            marker == "BoundaryCopy"
            and digest == value
            and str(len(body)) == index
            and 0 < len(block) <= 3200
            and len(body) < 80000,
            "chunk order",
        )
        body += block
    batched = base64.b64decode(body, validate=True)
    obj = zlib.decompressobj()
    raw = obj.decompress(batched, 60000)
    need(
        obj.eof and not obj.unused_data and len(raw) < 60000 and sha(raw) == digest,
        "truncated copy",
    )
    item = json.loads(raw)
    need(formatted(item) == raw, "noncanonical")
    return item


def verify(name, item):
    need(
        set(item)
        == {
            "proof.log",
            "answers.txt",
            "verilator.log",
            "iverilog.log",
            "pins.json",
            "formal.json",
        },
        "files",
    )
    report = json.loads(item["formal.json"])
    sim = json.loads(item["pins.json"])
    verify_log = im.manifest() | {"name": name}
    need(
        all(
            all(
                v[k] == expected and type(v[k]) is type(expected)
                for k, expected in verify_log.items()
            )
            for v in (report, sim)
        ),
        "provenance or evidence class",
    )
    tr, taps, pairs = im.envelope(name)
    samples = "operand_reads" in sim["results"]["iverilog"]
    mode, files = passive.sample_source(name) if samples else passive.source(name)
    need(
        sim["inputs"] == {k: sha(v) for k, v in files.items()}
        and set(sim["results"]) == {"verilator", "iverilog"},
        "test inputs",
    )
    for key, row in sim["results"].items():
        need(
            passive.verify(
                mode, name, item[key + ".log"].encode("ascii"), samples=samples
            )
            == row,
            "pin transcript",
        )
    need(
        report["pairs"] == [list(p) for p in pairs]
        and report["design"] == sha(formal.miter(name, tr, taps, pairs))
        and report["script"] == sha(formal.SCRIPT.encode("ascii"))
        and report["checks"] == formal.assess(item["answers.txt"].encode("ascii")),
        "formal record",
    )
    return sim["results"]["iverilog"]


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("name", choices=im.NAMES)
    ap.add_argument("root", type=Path)
    args = ap.parse_args()
    text = "\n".join(pack(args.root)) + "\n"
    print(verify(args.name, unpack(text)))
    print(text, end="", flush=True)
