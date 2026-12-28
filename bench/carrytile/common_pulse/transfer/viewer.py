"""Build the offline instrument reader from the checked period evidence."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

from . import sample as s

HERE = Path(__file__).resolve().parent
DESTINATION = HERE.parents[3] / "docs" / "rates" / "index.html"
PIN = "3b9e2cc4381243197ab36ee753dc812a8fadd01ced42ff3b0d5470b4af94d283"
QUANTUM = 1 << 30


def units(raw):
    q, rem = divmod(int(raw), QUANTUM)
    s.require(0 <= q <= 6 * 2**35 and rem == 0, "lossy chart scaling")
    return q


def project(test):
    def hit(v):
        if v is None:
            return None
        return [v["levels"], list(map(units, v["counts"]))]

    return [units(test["floor"]), hit(test["witness"]), hit(test["transfer"])]


def figures(data):
    # Each row has a common origin and 6 pixels per picosecond. Exact
    # endpoint labels and a spare-space column avoid subpixel judgments.
    source = s.study.table("both")
    rows = []
    small = []
    for i, r in enumerate((55, 56, 57)):
        meter = s.Meter(r, 0)
        windows = [
            meter.window(*sorted(source[idx, 0, 0]["threshold_fs"])) for idx in (1, 4)
        ]
        left = max(a for a, _ in windows)
        right = min(z for _, z in windows)
        second = meter.after(left)
        margin = right - second
        (target,) = [
            v for v in data["runs"] if v["delivery_ps"] == 0 and v["rate"] == r
        ]
        floor = units(target["sampled"][2]["floor"])
        s.require(
            (margin >= 0) == (floor >= 2**32) and left <= right, "incorrect membership"
        )
        pct = f"{100 * floor / (2**35):g}%"
        note = f"+{margin}" if margin >= 0 else str(margin).replace("-", "−")
        small.append(
            f"<tr><th>{r}</th><td>{left}</td><td>{second}</td><td>{right}</td>"
            f"<td>{note}</td><td>{pct}</td></tr>"
        )
        y = 156 + i * 140
        start = 144 + 6 * (left - 30192)
        end = 144 + 6 * (right - 30192)
        next_x = 144 + 6 * (second - 30192)
        s.require(
            144 <= start < end <= 816 and start < next_x <= 816, "drawing outside axis"
        )
        paint = "mark" if margin < 0 else "ink"
        rows.append(f"""
<g class="band">
 <text class="name" x="40" y="{y + 5}">{r}</text>
 <line x1="144" x2="816" y1="{y}" y2="{y}" class="base"/>
 <rect class="allowed" x="{start}" y="{y - 8}" width="{end - start}" height="16"/>
 <path class="limit" d="M{end} {y - 16}v32"/>
 <path d="M{start} {y - 8}v-20 M{next_x} {y + 8}v20" class="stem"/>
 <circle cx="{start}" cy="{y}" r="6" class="ink"/>
 <circle cx="{next_x}" cy="{y}" r="6" class="{paint}"/>
 <text x="{start}" y="{y - 40}" class="number" text-anchor="middle">{left:,}</text>
 <text x="{end}" y="{y - 28}" class="number" text-anchor="middle">{right:,}</text>
 <text x="{next_x}" y="{y + 48}" class="number {paint}" text-anchor="middle">{second:,}</text>
 <text class="name {paint}" x="920" y="{y + 4}" text-anchor="end">{note} ps</text>
 <text class="number" x="920" y="{y + 28}" text-anchor="end">{pct}</text>
</g>""")
    axis = []
    for j in range(8):
        x = 144 + j * 96
        axis.append(
            f'<line class="tick" x1="{x}" x2="{x}" y1="84" y2="492"/>'
            f'<text class="tick-label" x="{x}" y="520" text-anchor="middle">'
            f"{30192 + 16 * j:,}</text>"
        )
    return "".join(axis + rows), "".join(small)


def render(raw):
    s.require(sha256(raw).hexdigest() == PIN, "different sampling run")
    doc = json.loads(raw)
    s.require(
        len(doc["runs"]) == 168
        and doc["plan"] == s.PLAN
        and doc["decision"] == "HOLD"
        and doc["device_tested"] is False,
        "readout scope",
    )
    payload = [
        [
            v["rate"],
            v["delivery_ps"],
            v["g_ps"],
            *[[project(x) for x in v[key]] for key in ("sampled", "symmetric")],
        ]
        for v in doc["runs"]
    ]
    graph, table = figures(doc)
    body = (HERE / "viewer.html.in").read_text(encoding="utf-8")
    for tag, replacement in (
        ("{{RECORDS}}", json.dumps(payload, separators=(",", ":"))),
        ("{{TIMELINE}}", graph),
        ("{{FALLBACK}}", table),
    ):
        s.require(body.count(tag) == 1, "template marker " + tag)
        body = body.replace(tag, replacement)
    return body.encode("utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    body = render(s.ARCHIVE.read_bytes())
    if a.write:
        DESTINATION.parent.mkdir(parents=True, exist_ok=True)
        DESTINATION.write_bytes(body)
    s.require(DESTINATION.read_bytes() == body, "rebuild sample-rate viewer")
    print(
        "84 sample rates, two delivery bounds, three budgets, two readers",
        sha256(body).hexdigest(),
    )


if __name__ == "__main__":
    main()
