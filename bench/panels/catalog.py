"""Extract bounded, passive test-vector menus from the verified netlists."""

import argparse
from pathlib import Path

from ..model import digest, dumps, loads, require

HOME = Path(__file__).resolve().parent
ROOT = HOME.parents[1]
OUTPUT = HOME / "catalog.json"
PIN = "a04560ef914b4829e62d340c4c80cef8f1f006ac416893479e561a2d6200084a"
MODES = ("base", "exchange", "mask")


def derive():
    from asic.deployment import targets
    from asic.product import positions, routed

    cases = targets.check()
    measurements = targets.selected(cases)
    responses = positions.replay(routed=True)
    proof = routed.read()
    out = {}
    for key in MODES:
        gates = (
            ROOT / "asic" / ("product" if key == "mask" else "deployment") / "records"
        )
        report = loads((gates / "launch" / (key + "-report.json")).read_bytes())
        require(
            report["stage"] == key
            and report["physical"] is report["approved_for_submission"] is False,
            "wrong record",
        )
        tests = {}
        if key == "mask":
            require(
                proof["proof"]["gates"] == report["netlist"], "routed state identity"
            )
            names = loads((gates / "mask-projection.json").read_bytes())["labels"]
            for batch in responses:
                for r in batch["vectors"]:
                    i, j = r["pair"]
                    tag = f"p{i}{j}-{r['launch']}-{r['bit']}"
                    require(tag not in tests, "repeat")
                    tests[tag] = {
                        "lanes": [i, 5 - i, j, 5 - j],
                        "methods": [names[i], names[j]],
                        "operands": [r["u"], r["v"]],
                        "bit": r["bit"],
                        "launch": r["launch"],
                        "witness": "first_position",
                        "predicted": None,
                    }
            evidence = positions.ROUTED_PIN
            require(len(tests) == 548, "product count")
        else:
            require(cases["gds"][key] == report["gds_sha256"], "compiler identity")
            for name, r in measurements.items():
                group = cases["arms"][name.split("-")[0]]
                tests[name] = {
                    "lanes": r["lanes"][key],
                    "methods": group["methods"],
                    "operands": r["ab"],
                    "bit": r["bit"],
                    "launch": r["launch"],
                    "witness": "selected" if name.endswith("target") else "reference",
                    "predicted": {"index": r["winner"], "margin_fs": r["score_fs"]},
                }
            require(len(tests) == 27, "DSP coverage")
            evidence = targets.PIN
        out[key] = {
            "vectors": tests,
            "gds": report["gds_sha256"],
            "netlist": report["netlist"],
            "proof": evidence,
            "process": report["process"]["PDK"],
            "physical": False,
            "authorized": False,
        }
    return out


def read(key):
    require(key in MODES, "layout")
    raw = OUTPUT.read_bytes()
    require(digest(raw) == PIN, "changed plans")
    return loads(raw)[key]


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--issue", action="store_true")
    args = cli.parse_args()
    obj = derive()
    data = (dumps(obj) + "\n").encode()
    if args.issue:
        with OUTPUT.open("xb") as f:
            f.write(data)
    require(
        OUTPUT.read_bytes() == data
        and (PIN == digest(data) or args.issue and PIN is None),
        "menu disagreement",
    )
    print("MENU", digest(data), {k: len(v["vectors"]) for k, v in obj.items()})
