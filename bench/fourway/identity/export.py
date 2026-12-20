"""Build the interactive assignment and regret viewer as a standalone page."""

import argparse
import json

from manufacturing.records import digest, require

from . import decision as d

WEB = d.HERE / "view"
OUTPUT = d.HERE.parents[2] / "docs" / "identity" / "index.html"
LOCK = "47dd3983e02d0562f7fa668d8a3fc3501377fcae26302647ae116d59ff8751ae"


def render():
    data = d.SCORES.read_bytes()
    require(digest(data) == LOCK, "schedule or prices changed")
    study = json.loads(data)
    curves = {}
    for name, curve in study["curves"].items():
        curves[name] = {
            "zero": curve["zero_at"],
            "rows": [
                {
                    "seq": row["masks"],
                    "sum": row["sum_loss_fs"],
                    "worst": row["max_loss_fs"],
                }
                for row in curve["budgets"]
            ],
        }
    inputs = {
        "curves": curves,
        "physical": study["physical"],
        "decision": study["decision"],
        "vectors": study["vectors"],
    }
    require(
        inputs["physical"] is False
        and inputs["decision"] == "HOLD"
        and study["plan"] == d.PLAN
        and study["approved"] is False
        and len(curves) == 6,
        "unverified input",
    )
    body = json.dumps(inputs, sort_keys=True, separators=(",", ":"))
    require("<" not in body and "&" not in body, "unexpected contents")
    page = (WEB / "layout.html").read_text()
    for k, v in (
        ("DATA", body),
        ("STYLE", (WEB / "style.css").read_text()),
        ("SCRIPT", (WEB / "choices.js").read_text()),
    ):
        marker = "@@" + k + "@@"
        require(page.count(marker) == 1, "incorrect template")
        page = page.replace(marker, v.strip())
    return page.encode()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    args = cli.parse_args()
    body = render()
    if args.write:
        require(
            not OUTPUT.is_symlink() and not OUTPUT.parent.is_symlink(),
            "linked location",
        )
        OUTPUT.parent.mkdir(exist_ok=True)
        OUTPUT.write_bytes(body)
    require(OUTPUT.read_bytes() == body, "outdated page")
    print("6 schedule families, 46 optima, retrospective only", digest(body))


if __name__ == "__main__":
    main()
