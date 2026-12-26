"""Derive an offline instrument directly from the committed digital records."""

import argparse
import base64
import json
from collections import Counter
from pathlib import Path

from ....check import MODES, need, sha
from ..remap import guards, pin_record, pins, record, sequence
from ..remap.ports import check as translation

HERE = Path(__file__).resolve().parent
OUTPUT = HERE.parents[5] / "docs/fifth/index.html"
DIGESTS = {
    "four": (
        "6ef62b01cbc7095c5444a38e03a3dc3d5d0a620558cb8627ae6d1a6cb6222b8e",
        "80563a1350423f1c92e8c00807598d17adf9d943fdecc9a83a828c843dc1d549",
    ),
    "exchange4": (
        "62bd65bf28082e7c6d138d50846a494216901a8aaad4302c31751104d3e506e1",
        "bb5f5e841dd8a4b34b79089ebd80fde5255f7ef40b88b213e5d9b5253198489a",
    ),
}
CASES = (("four", 9, 11), ("exchange4", 22, 0), ("exchange4", 26, 30))


def b64(b):
    return base64.b64encode(b).decode("ascii")


def observations():
    docs = pins.forecasts()
    expected = docs["questions"]
    need(expected == [79, 57, 107, 28, 266], "question order")
    captures = {}
    columns = []
    labels = []
    reports = {}
    stats = {}
    for mode in MODES:
        print("Inspecting", mode, flush=True)
        path = record.BASE / mode
        header, raw = [(path / k).read_bytes() for k in ("index.json", "score.json")]
        need((sha(header), sha(raw)) == DIGESTS[mode], "unpinned response archive")
        original = dict(guards.read(mode, path))
        healthy = original[0, 0]
        scores = json.loads(raw)["strategies"]
        reports[mode] = {}
        for name, method in scores.items():
            steps = method["at_budget"]
            for step in steps:
                for kind in ("classes", "labels"):
                    t = step[kind]
                    need(
                        t["other_image"] == 0
                        and t["singleton"] + t["collision"] + t["unsupported"]
                        == t["total"],
                        "score partition",
                    )
            reports[mode][name] = [
                [
                    [
                        row[kind][key]
                        for key in (
                            "singleton",
                            "collision",
                            "unsupported",
                            "probes",
                            "open",
                        )
                    ]
                    for kind in ("classes", "labels")
                ]
                for row in steps
            ]
        pin_data = [
            (pin_record.BASE / mode / backend / "wire.bin").read_bytes()
            for backend in pins.ENGINES
        ]
        panel = docs["images"][mode]["panel"]
        need(
            pin_data[0] == pin_data[1] and len(pin_data[0]) == len(panel) * 1480,
            "serial coverage",
        )
        groups = pins.panels(mode)
        result = pins.grade(mode, groups, pin_data[0])
        need(all(t["ten_matches"] == 5 for t in result["trials"]), "serial projections")
        captures[mode] = b64(pin_data[0])
        a, b, doc = translation.read(mode)
        translation.verify(a, b, doc)
        perm = doc["perm"]
        for i, item in enumerate(panel):
            key = tuple(item["pair"])
            if i == 0:
                need(key == (0, 0), "missing healthy row")
                continue
            first, second = key
            need((mode, first, second) == CASES[len(labels)], "case order")
            linux = sorted(perm[t] for t in key if t)
            old = [t for t in key if t]
            labels.append({"mode": mode, "slot": i, "macos": old, "linux": linux})
            columns.append((healthy, original[key]))
        stats[mode] = {
            "wire": sha(pin_data[0]),
            "score": sha(raw),
            "ledger": len(original),
        }
    dictionary = {}
    codes = bytearray()
    counts = Counter()
    for x in range(65536):
        a = x % 256
        q = x // 256
        gold = bytes([(21 * a + 25 * q) % 256] * 8 + [a, a ^ 255])
        row = bytearray()
        n = 0
        for clean, bad in columns:
            need(guards.at(clean, x) == gold, "wrong arithmetic reference")
            value = guards.at(bad, x)
            row.extend(i ^ j for i, j in zip(gold, value, strict=True))
            n += value[:8] != gold[:8]
        codes.append(dictionary.setdefault(bytes(row), len(dictionary)))
        counts[n] += 1
    need(counts[3] == 8192 and len(dictionary) <= 256, "input inventory")
    return {
        "steps": expected,
        "captures": captures,
        "cases": labels,
        "coverage": reports,
        "stats": stats,
        "dictionary": b64(b"".join(dictionary)),
        "codes": b64(codes),
        "totals": [counts[k] for k in range(4)],
    }


def schedules():
    raw = (sequence.HERE / "sequence.json").read_bytes()
    need(
        sha(raw) == "ba5d450105182d5e357e83393f43054d72b9ec9c6d10d69057c67e0e5fe8fecf",
        "sequence identity",
    )
    truth = json.loads(raw)
    books = {}
    for name in sequence.NAMES:
        book = sequence.Dictionary(name)
        summary = truth["results"][name]
        need(
            len(book.codes) == summary["classes"]
            and sum(map(len, book.groups)) == summary["labels"],
            "class membership",
        )
        data = b"".join(b"".join(row) for row in book.codes)
        need(len(data) == summary["classes"] * 96, "word width")
        books[name] = {
            "base64": b64(data),
            "groups": book.groups,
            "stress": summary["two_accepted_substitutions"],
        }
    return {
        "books": books,
        "schedule": list(sequence.INPUTS),
        "limits": sequence.TARGETS,
    }


def slow_trials():
    """Use only studies in which both simulators and build origins agreed."""
    base = HERE.parent / "remap/edges"
    jobs = json.loads((base / "first-run.json").read_bytes())["jobs"]
    turns = {}
    for mode in MODES:
        values = set()
        for origin in ("macos", "linux"):
            for backend in pins.ENGINES:
                data = (
                    base / "returns" / origin / mode / backend / "wire.bin"
                ).read_bytes()
                need(
                    sha(data) == jobs[mode + "-" + origin]["wire"],
                    "unregistered slow stream",
                )
                values.add(data)
        need(len(values) == 1, "slow stream disagreement")
        wire = values.pop()
        need(len(wire) == 5920 * (2 + (mode == "exchange4")), "incomplete slow series")
        turns[mode] = b64(wire)
    return turns


def snapshot():
    return {**observations(), **schedules(), "slow": slow_trials()}


def render(data):
    doc = (HERE / "base.html").read_text(encoding="utf8")
    parts = {
        "STYLE": (HERE / "style.css").read_text() + (HERE / "bench.css").read_text(),
        "VIEWS": (HERE / "views.html").read_text(),
        "DATA": json.dumps(data, sort_keys=True, separators=(",", ":")).replace(
            "<", r"\u003c"
        ),
        "CODE": (HERE / "instrument.js").read_text() + (HERE / "views.js").read_text(),
    }
    for key, val in parts.items():
        needle = "@@" + key + "@@"
        need(doc.count(needle) == 1 and "</script" not in val, "unsafe fragment")
        doc = doc.replace(needle, val)
    need("@@" not in doc and 'src="' not in doc and len(doc) < 600000, "offline page")
    return doc.encode("utf8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--data", type=Path)
    opt = ap.parse_args()
    data = snapshot()
    if opt.data:
        with opt.data.open("x", encoding="ascii") as file:
            json.dump(data, file, sort_keys=True)
        print(opt.data, data["totals"], "addresses by count of exposed interventions")
    else:
        raw = render(data)
        if opt.write:
            OUTPUT.parent.mkdir(exist_ok=True, parents=True)
            OUTPUT.write_bytes(raw)
        need(OUTPUT.read_bytes() == raw, "regenerate the diagnostic viewer")
        print(OUTPUT.name, sha(raw), len(raw), "bytes, simulation only")
