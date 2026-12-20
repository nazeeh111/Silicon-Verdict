"""Publish the exact order, schedule edits and reference digests as one offline page."""

import argparse
import base64
import html
import json
from pathlib import Path

from . import evidence, program
from . import verify as v
from .spread import certificate as c
from .spread import evidence as timing

HERE = Path(__file__).resolve().parent
DEST = v.ROOT / "docs" / "preload" / "index.html"
WEB = HERE / "view"
NAMES = {
    "full": "Always write all three",
    "binary": "Ascending words",
    "gray": "Gray code",
    "shuffled": "Seeded shuffle",
    "filter": "Keep the filter input",
    "greedy": "Greedy next word",
    "optimum": "Certified minimum",
}


def read(path):
    return json.loads(path.read_bytes())


def payload():
    evidence.verify()
    timing.verify()
    order, old = v.audit()
    v.require(v.package(old) == (HERE / "costs.json").read_bytes(), "base cost changed")
    proof = read(c.HERE / "summary.json")
    v.require(
        proof["plan"] == c.ISSUE
        and proof["parent_witness"] == v.WITNESS
        and proof["decision"] == "HOLD"
        and proof["physical"] is False
        and proof["unresolved"] == 0,
        "wrong scope",
    )
    words = {}
    for row in proof["word_reports"]:
        w = row["word"]
        prices, edits = c.source(w)
        v.require(
            v.digest(prices) == row["price_sha256"]
            and v.digest(edits.encode("ascii")) == row["edits_sha256"],
            "changed witness",
        )
        paths = c.decode(edits)
        v.require(len(paths) == row["saturation"] and w not in words, "unexpected word")
        words[w] = {
            "word": w,
            "lines": row["lines"],
            "changes": paths,
            "peak": row["total_saved"],
        }
    v.require(set(words) == set(c.WORDS) and len(proof["cells"]) == 49, "population")
    examples = []
    for key, path in (
        ("uniform", HERE / "uniform.json"),
        ("fewest", c.HERE / "fewest-gate.json"),
        ("most", c.HERE / "most-gate.json"),
    ):
        item = read(path)
        v.require(
            item["source"] == program.SOURCE
            and item["physical"] is False
            and item["approved"] is False,
            "different outputs",
        )
        examples.append(
            {
                "label": key,
                "word": item.get("repeated", 0),
                "k": item.get("extra", 0),
                "order": item["ordered_words"],
                "command": item["command_bytes"],
                "reply": item["reply_bytes"],
                "reads": item["read_bytes"],
                "edges": item["edges"],
            }
        )
    return {
        "next": base64.b64encode(v.encode(order)).decode("ascii"),
        "words": words,
        "examples": examples,
        "results": proof["cells"],
        "edges": old["uniform"]["cyclic_edges"],
        "physical": False,
    }


def table():
    doc = read(HERE / "baselines.json")
    v.require(
        doc["physical"] is doc["approved"] is False
        and set(doc["controls"]) == set(NAMES),
        "different controls",
    )
    tags = []
    for key, name in NAMES.items():
        row = doc["controls"][key]
        n, m = row["data_writes"], row["cyclic_edges"]
        v.require(
            m == n + 3 * v.N and row["stopped_bytes"] == 4194336, "different metric"
        )
        tags.append(
            f'<tr><th scope="row">{html.escape(name)}</th><td>{n:,}</td><td>{m:,}</td></tr>'
        )
    return "\n".join(tags)


def render():
    raw = json.dumps(payload(), sort_keys=True, separators=(",", ":"))
    v.require("<" not in raw and "&" not in raw, "unsafe embedded values")
    page = (WEB / "layout.html").read_text()
    for key, value in {
        "STYLE": (WEB / "style.css").read_text(),
        "SCRIPT": (WEB / "view.js").read_text(),
        "DATA": raw,
        "TABLE": table(),
    }.items():
        mark = "@@" + key + "@@"
        v.require(page.count(mark) == 1, "missing template token")
        page = page.replace(mark, value.strip())
    return page.encode("utf-8")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    body = render()
    if args.write:
        v.require(not DEST.is_symlink() and not DEST.parent.is_symlink(), "linked file")
        DEST.parent.mkdir(exist_ok=True)
        DEST.write_bytes(body)
    v.require(DEST.read_bytes() == body, "different web view")
    print(v.digest(body), "preload explorer, no devices")


if __name__ == "__main__":
    main()
