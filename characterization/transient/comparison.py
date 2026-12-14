"""Reconstruct scored second-edge comparisons. Durations in ps unless suffixed."""

import argparse
import json

from manufacturing.records import digest, require

from . import integrity, views, wide

PINS = {
    "ff": "bb2d72a507b74f6de0e7b2eef77574e58ac8d8a00407f453263e8603e847f25d",
    "tt": "3b66e608059aa5365a4f448a549874a5de02545d2bdde07caf21210c611b02ad",
    "ss": "c966e6041394aeea89eabf6116983c8a2207f27ae0216b8fc849def8990b46df",
}
DISPLAY = {
    "ff": "db31feb5c8608b36d490d7f79de2e464ecaff4549d7429992c2af041a12a8a7b",
    "tt": "6441eda9eac4aca9722fa6597143d1fb04bde5eb21efa0807cf7bb7ea2f599f5",
    "ss": "99ee89ac3d0592d65b9b8312ee5b6c8e00d461bdc9cb6f4b21e37defe79882cb",
}


def audit(raw=False, fetch=False):
    reader = integrity.Replay(raw, fetch)
    result = {}
    require(set(PINS) == set(DISPLAY), "unpaired displays")
    for folder in PINS:
        view = folder[:2]
        patient = folder.endswith("-capture")
        stage = "transient-capture" if patient else "transient-sweep"
        require(
            view in wide.VIEWS and folder == view + ("-capture" if patient else ""),
            "view key",
        )
        require(
            digest((integrity.HOME / folder / (stage + ".json")).read_bytes())
            == PINS[folder]
            and digest(views.filename(view, patient).read_bytes()) == DISPLAY[folder],
            "view binding",
        )
        archive = json.loads((integrity.HOME / folder / (stage + ".json")).read_bytes())
        if raw:
            actual = views.encode(views.build(reader, view, patient))
            require(
                actual == views.filename(view, patient).read_bytes(),
                "unreproducible curve data",
            )
        curves, r = views.verify(integrity.Replay(), view, patient)
        for pair in r["verdict"]["pairs"]:
            a, b = [r["verdict"]["lanes"][str(pair[k])] for k in ("binary", "skew")]
            if not a["status"] == b["status"] == "resolved":
                require(
                    pair["order"] == "unresolved"
                    and "binary_minus_skew_ps" not in pair,
                    "scored ambiguous interval",
                )
                continue
            lo = a["last_failure_ps"] - b["first_pass_ps"]
            hi = a["first_pass_ps"] - b["last_failure_ps"]
            require(
                [lo, hi] == pair["binary_minus_skew_ps"]
                and pair["order"]
                == ("skew" if lo > 0 else "binary" if hi < 0 else "overlap")
                and pair["exceeds_50ps"] == (lo > 50 or hi < -50),
                "bound sign",
            )
            pair["loss_if_binary_ps"] = [max(lo, 0), max(hi, 0)]
            pair["loss_if_skew_ps"] = [max(-hi, 0), max(-lo, 0)]
        result[folder] = dict(
            **r,
            run=archive["pin"],
            view=view,
            patient=patient,
            displayed=curves["curves"],
        )
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw", action="store_true")
    p.add_argument("--fetch", action="store_true")
    opts = p.parse_args()
    groups = audit(opts.raw or opts.fetch, opts.fetch)
    for group, x in groups.items():
        print(group, x["request_count"], x["targets"], x["verdict"]["pairs"])
