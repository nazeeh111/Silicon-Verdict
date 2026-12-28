"""Rehearse two grids on both physical orders using the synthetic scope."""

import argparse
from pathlib import Path

from bench.model import digest, require
from .. import fixture, protocol
from .replay import assess


def exercise(path):
    path.mkdir(parents=True, exist_ok=False)
    result = {}
    for layout in protocol.SELECTOR_MODES:
        result[layout] = {}
        for count in (4, 3):
            cfg = fixture.settings(layout, energy=True, sample_count=1)
            if count == 3:
                cfg["sweep_ps"] = [40000, 50000, 60000]
            folder = path / f"{layout}-{count}"
            stamp, receipt = fixture.run(folder, cfg)
            evidence = assess(folder / "plan.json", stamp, folder / "raw", receipt)
            require(
                evidence["source"] == "synthetic_fixture"
                and evidence["events"] == 10 + 6 * 3 * (2 + count * 2),
                "incomplete fixture",
            )
            for key in ("10000", "10001"):
                c = evidence["cases"][key]
                direction = -1 if layout == protocol.SELECTOR_MODES[0] else 1
                sample = c["perturbation_fs"]
                require(
                    c["original_order"] == (direction if count == 4 else None)
                    and sample["0"]["shared"]["order"] == direction
                    and sample["0"]["separate"]["order"] == c["original_order"]
                    and sample["1"]["shared"]["order"] == c["original_order"],
                    "control order",
                )
            reference = evidence["cases"]["10002"]
            require(
                reference["eligibility"] == "unranked" and reference["perturbation_fs"] is None,
                "unranked reference",
            )
            protocol.write(folder / "supplement.json", protocol.canonical(evidence))
            result[layout][str(count)] = evidence
            case = evidence["cases"]["10001"]
            print(
                layout, count, evidence["events"], "events on artificial data",
                "closed", case["original_order"], "shared",
                case["perturbation_fs"]["0"]["shared"], flush=True,
            )
    data = protocol.canonical(result)
    protocol.write(path / "replay.json", data)
    print("Synthetic only", len(data), digest(data), "HOLD")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    exercise(parser.parse_args().out)
