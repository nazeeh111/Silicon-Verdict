"""Join the registered screen to the adjacent-integer proofs for publication."""

import argparse
import csv
import html
import io
import json

from .inspect_faces import prior
from .reader import COUNT, HERE, sha, verify

PROOFS = {
    "mixed": "4a824ed5c877bc89efa5c7319f583731118e37315988e12b86dec015a25137d1",
    "swapped": "7d4b658e3f1b62cc2a97b3dbe122781085b83f451c6c1a76d67dbf3de64d0765",
}
SITE = HERE.parents[2] / "docs" / "repeats" / "index.html"
REPORT = HERE / "thresholds.csv"
FIELDS = (
    "assignment",
    "common_ppm",
    "separate_ppm",
    "stable_through",
    "first_possible",
    "word",
    "extra_share_numerator",
    "extra_share_denominator",
    "cost_lower_numerator",
    "cost_lower_denominator",
    "old_stable_through",
    "old_reversal",
    "resolved_integers",
    "physical",
)


def percent(k):
    # First reversal share rounded upward in 0.0001 percentage points.
    u = (k * 1_000_000 + COUNT + k - 1) // (COUNT + k)
    return f"{u // 10000}.{u % 10000:04d}%"


def joined(mode):
    source, _ = prior(mode, HERE)
    raw = (HERE / (mode + "-turnover.json")).read_bytes()
    verify(sha(raw) == PROOFS[mode], "altered correction")
    answers = json.loads(raw)
    verify(
        answers["decision"] == "HOLD"
        and answers["physical"] is answers["approved"] is False,
        "different evidence class",
    )
    corners = {
        (z["common_ppm"], z["differential_ppm"]): z for z in answers["correction"]
    }
    cells = []
    for row in source["conditions"]:
        r = row["common_ppm"]
        d = row["differential_ppm"]
        lo = row["strict_through"]
        hi = row["reversed_at"]
        w = row["repeated_word"]
        count = row["open_integers"]
        if count:
            joint = corners.pop((r, d))
            a, b = joint["strict_through"], joint["first_reverse"]
            end = b["repeats"]
            verify(
                lo <= a["repeats"] < end <= hi
                and a["repeats"] + 1 == end
                and a["lower"] > 0 > b["upper"]
                and joint["retained_word"] == w,
                "ambiguous transition",
            )
            cost, scale = -b["upper"], b["scale"]
        else:
            end = hi
            verify(
                (lo is None and w is None and end == 0)
                or (lo is not None and lo + 1 == end and row["strict_lower"] > 0),
                "unresolved old range",
            )
            cost, scale = (
                -row["reversed_upper"],
                source["score_scale"] * row["precision"],
            )
        verify(
            cost > 0 and scale > 0 and (w is None or 0 <= w < COUNT),
            "zero margin or wrong word",
        )
        cells.append(
            dict(
                zip(
                    FIELDS,
                    (
                        mode,
                        r,
                        d,
                        end - 1 if end else None,
                        end,
                        w,
                        end,
                        COUNT + end,
                        cost,
                        scale,
                        lo,
                        hi,
                        count,
                        False,
                    ),
                    strict=True,
                )
            )
        )
    verify(not corners, "unreferenced proof")
    return cells


def census():
    cells = joined("mixed") + joined("swapped")
    verify(
        len(cells) == 30 and sum(row["resolved_integers"] for row in cells) == 659,
        "coverage",
    )
    for record in cells:
        # Expanding an admissible box cannot eliminate an earlier witness.
        for other in cells:
            if (
                record["assignment"] == other["assignment"]
                and record["common_ppm"] <= other["common_ppm"]
                and record["separate_ppm"] <= other["separate_ppm"]
            ):
                verify(
                    record["first_possible"] >= other["first_possible"],
                    "nonmonotone family",
                )
    return cells


def spreadsheet(cells):
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(cells)
    return stream.getvalue().encode("ascii")


def round_down(numerator, denominator):
    n = numerator * 10**6 // denominator
    verify(n > 0, "reported cost underflow")
    return f"{n // 10**6}.{n % 10**6:06d}"


def compact(row):
    n = row["first_possible"]
    return {
        "m": row["assignment"],
        "r": row["common_ppm"],
        "d": row["separate_ppm"],
        "k": n,
        "w": row["word"],
        "share": percent(n),
        "advantage": round_down(
            row["cost_lower_numerator"], row["cost_lower_denominator"]
        ),
        "old": row["old_stable_through"],
        "limit": row["old_reversal"],
    }


def markup(cells):
    body = []
    for r in sorted({v["common_ppm"] for v in cells}):
        for d in sorted({v["separate_ppm"] for v in cells}):
            left, right = [
                v for v in cells if v["common_ppm"] == r and v["separate_ppm"] == d
            ]
            tags = [
                f'<tr data-r="{r}" data-d="{d}"><th scope="row">{r:,}</th><td>{d}</td>'
            ]
            for row in (left, right):
                n = row["first_possible"]
                tags.append(f"<td>{n:,}</td><td>{html.escape(percent(n))}</td>")
            tags.append("</tr>")
            body.append("".join(tags))
    return "\n".join(body)


def render(cells):
    src = HERE / "plot"
    text = (src / "layout.html").read_text()
    data = json.dumps(list(map(compact, cells)), separators=(",", ":"), sort_keys=True)
    for key, value in (
        ("STYLE", (src / "view.css").read_text()),
        ("RECORDS", data),
        ("SCRIPT", (src / "view.js").read_text()),
        ("TABLE", markup(cells)),
    ):
        mark = "@@" + key + "@@"
        verify(text.count(mark) == 1, "missing page item")
        text = text.replace(mark, value.strip())
    return text.encode("utf-8")


def publish(save, mode):
    cells = census()
    outputs = [(REPORT, spreadsheet(cells))]
    if mode == "all":
        outputs.append((SITE, render(cells)))
    for path, body in outputs:
        if save:
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_bytes(body)
        verify(path.read_bytes() == body, "different publication " + path.name)
        print(sha(body), path.name)
    print("30 paired thresholds and 659 resolved counts. HOLD")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    cli.add_argument("--mode", choices=("data", "all"), default="all")
    args = cli.parse_args()
    publish(args.write, args.mode)
