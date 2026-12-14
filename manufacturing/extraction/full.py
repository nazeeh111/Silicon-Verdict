"""Read the nine full capacitor lists as data. Accept the original ZIP or a fresh run."""

import argparse
import json
import re
import zipfile
from collections import Counter
from decimal import Decimal
from pathlib import Path

from manufacturing.records import digest, formatted, require

from .probe import HERE

MANIFEST = "1d5edc74ae958da9ede1b54fc13021580210ff485d9ed04b1ea70b341101f2a0"
VARIANTS = ("bare", "filler", "drawing")
MACROS = ("sv1", "toggle_area", "accumulator_area")
NUMBER = re.compile(r"([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?)[aAfFpPnNuUmM]?")
FILES = [name + ".json" for name in ("macro", "probe", "stack")]


def bound():
    manifests = (HERE / "manifest.json").read_bytes()
    require(digest(manifests) == MANIFEST, "wrong extraction manifest")
    doc = json.loads(manifests)
    require(
        doc["conclusion"] == "success"
        and doc["path"] == ".github/workflows/metal-pex.yml"
        and doc["head_sha"] == "2726bf4f666a42783a1d796d28482d98857821ee"
        and doc["html_url"]
        == "https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49222091259"
        and doc["files"]
        == {"audit/" + name: digest((HERE / name).read_bytes()) for name in FILES},
        "different macro study",
    )
    (receipt,) = doc["artifacts"]
    require(receipt["selected"] == 3 and receipt["id"] == 16723632006, "receipt")
    return receipt


def verify(blob, receipt):
    require(digest(blob) == receipt["spice_cap_sha256"], "network digest")
    rows = json.loads(blob)
    require(
        rows
        and rows == sorted(rows)
        and len(rows) == receipt["capacitors"] == receipt["elements"]["C"]
        and formatted(rows) == blob,
        "unmatched capacitor rows",
    )
    tokens = []
    signs = Counter()
    for entry in rows:
        parts = entry.split()
        require(len(parts) >= 3, "missing capacitor value")
        t = parts[2]
        tokens.append(t)
        match = NUMBER.fullmatch(t)
        require(match is not None, "unknown capacitor units")
        n = Decimal(match.group(1))
        signs["zero" if n == 0 else "negative" if n < 0 else "positive"] += 1
    tokens.sort()
    require(
        signs == receipt["signs"]
        and set(signs) <= {"positive", "zero", "negative"}
        and tokens[:2] + tokens[-2:] == receipt["sample_values"]
        and digest(formatted(tokens)) == receipt["values_sha256"],
        "capacitor values",
    )
    return Counter(rows), Counter(tokens)


def replay(get, repeat=False):
    bound()
    for f in FILES:
        if f == "macro.json" and repeat:
            from .repeat import check_panel

            check_panel(json.loads(get(f)))
        else:
            require(get(f) == (HERE / f).read_bytes(), "changed summary")
    doc = json.loads(get("macro.json"))
    total = 0
    results = {}
    for macro in MACROS:
        row = doc["result"][macro]
        base = None
        result = {}
        for kind in VARIANTS:
            bundle = verify(get(f"{macro}/{kind}/capacitors.json"), row[kind])
            total += row[kind]["capacitors"]
            if base is None:
                base = bundle
                continue
            counts = {}
            for field, a, b in zip(("network", "value"), base, bundle, strict=True):
                common = sum((a & b).values())
                counts[field] = [
                    sum(a.values()) - common,
                    common,
                    sum(b.values()) - common,
                ]
                require(a != b, "unexpected identical lists")
            result[kind] = counts
        print(
            "COUNT",
            macro,
            json.dumps(result, sort_keys=True, separators=(",", ":")),
            flush=True,
        )
        results[macro] = result
    print("TOTAL", total, "DIGEST", digest(formatted(results)))
    require(
        (HERE / "counts.json").read_bytes() == formatted(results),
        "multiset intersection drift",
    )
    return results


def archive(path):
    receipt = bound()
    require(
        path.stat().st_size == receipt["size_in_bytes"]
        and "sha256:" + digest(path.read_bytes()) == receipt["digest"],
        "wrong ZIP",
    )
    with zipfile.ZipFile(path) as z:
        items = [p for p in z.infolist() if not p.is_dir()]
        paths = {
            *FILES,
            *(f"{m}/{k}/capacitors.json" for m in MACROS for k in VARIANTS),
        }
        require(
            len(items) == len(paths)
            and {x.filename for x in items} == paths
            and all(0 < x.file_size < 128 * 1024**2 for x in items),
            "unexpected raw inventory",
        )
        return replay(z.read)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--archive", type=Path)
    mode.add_argument("--directory", type=Path)
    opt = parser.parse_args()
    if opt.archive:
        archive(opt.archive)
    else:
        replay(lambda name: (opt.directory / name).read_bytes(), repeat=True)
