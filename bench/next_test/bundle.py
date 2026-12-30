"""Build or verify the standalone comparison desk from local sources."""

import argparse
import base64
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
TARGET = HERE.parents[1] / "docs/next-test/index.html"


def render():
    def get(filename):
        return (HERE / filename).read_text(encoding="utf8").strip()

    examples = {
        label: get(label + ".csv") + "\n"
        for label in ("menu", "partial", "cycle", "repeat", "interrupted", "pair")
    }
    reader = base64.b64encode((HERE / "check.py").read_bytes()).decode()
    modules = [get(f) for f in ("next.cjs", "remedy.cjs", "desk.cjs", "actions.js")]
    if any("</script" in text.lower() for text in [*modules, *examples.values()]):
        raise ValueError("unsafe script boundary")
    doc = get("desk.html")
    for key, value in {
        "style": get("desk.css"),
        "examples": json.dumps(examples, ensure_ascii=True, sort_keys=True),
        "reader": reader,
        "mark": (TARGET.parents[1] / "mark.svg").read_text().strip(),
        "scripts": "\n".join(modules),
    }.items():
        token = "{{" + key + "}}"
        if doc.count(token) != 1:
            raise ValueError(key)
        doc = doc.replace(token, value)
    return (doc + "\n").encode("utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true")
    args = parser.parse_args()
    raw = render()
    if args.build:
        TARGET.parent.mkdir(parents=True, exist_ok=True)
        if not TARGET.exists() or TARGET.read_bytes() != raw:
            TARGET.write_bytes(raw)
    if TARGET.read_bytes() != raw:
        raise SystemExit("Regenerate with --build")
    print("Standalone page matches its sources.", len(raw), "bytes.")
