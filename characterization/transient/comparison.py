"""Reconstruct scored second-edge comparisons. Durations in ps unless suffixed."""

import argparse
import json

from manufacturing.records import digest, require

from . import integrity, sampling, views, wide

PINS = {
    "tt-capture": "fbb49a2040306d08674013d73d5fee6481a56ea30dd58186b5140cec1d868f31",
    "ss-capture": "fba68aa72b3c7c45959742aa98fdb9e73089cad44a0706d5b7ae692865892a9d",
    "ff-capture": "0b0f3dba19f59c9153a5d69a839257d5d36ce4b77ba4f456255575a451c505b5",
    "ff": "bb2d72a507b74f6de0e7b2eef77574e58ac8d8a00407f453263e8603e847f25d",
    "tt": "3b66e608059aa5365a4f448a549874a5de02545d2bdde07caf21210c611b02ad",
    "ss": "c966e6041394aeea89eabf6116983c8a2207f27ae0216b8fc849def8990b46df",
}
DISPLAY = {
    "tt-capture": "22b65b991f42c07842460f065cdceade4c55f349d8a0116b0240749609845609",
    "ss-capture": "aa2577456d0b66d89d30eb0674dd7a3ce63bf398b44ca90022f48bbf191ed662",
    "ff-capture": "d770a02a80f0dc1f53504c5a678c680dafa6bc4e936f3386181d13f42eec7b54",
    "ff": "db31feb5c8608b36d490d7f79de2e464ecaff4549d7429992c2af041a12a8a7b",
    "tt": "6441eda9eac4aca9722fa6597143d1fb04bde5eb21efa0807cf7bb7ea2f599f5",
    "ss": "99ee89ac3d0592d65b9b8312ee5b6c8e00d461bdc9cb6f4b21e37defe79882cb",
}


def audit(raw=False, fetch=False):
    reader = integrity.Replay(raw, fetch)
    result = {}
    require(set(PINS) == set(DISPLAY), "unpaired displays")
    for folder, pin in PINS.items():
        view = folder[:2]
        patient = folder.endswith("-capture")
        stage = "transient-capture" if patient else "transient-sweep"
        require(
            view in wide.VIEWS and folder == view + ("-capture" if patient else ""),
            "view key",
        )
        require(
            digest((integrity.HOME / folder / (stage + ".json")).read_bytes()) == pin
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
        sensitivity = sampling.replay(folder, raw, fetch)
        require(
            not sensitivity["summary"]["blocked"],
            "grid-sensitive measurements cannot support a comparison",
        )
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
            sampling=sensitivity["summary"],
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
