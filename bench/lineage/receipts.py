"""Authenticate each public monitor-study input before using any computed quantity."""

import json
from pathlib import Path

from manufacturing.records import digest, require, tree

BASE = Path(__file__).resolve().parent
ROOTS = {
    "exercise": BASE / "exercise",
    "devices": BASE / "monitor",
    "pulses": BASE / "pulses",
    "period": BASE / "period",
    "stored": BASE / "stored",
}
# SHA-256 digests of the individual public workflow manifests.
LOCKS = {
    "stored": (
        "4f7bdb2081656de8f6875e8121d0fdb5f891f052",
        "d09af1a4bccc0bbffd4750cb4f17bab36d71b88f257d0093f4751fd483fc1d8e",
    ),
    "devices": (
        "3571e0371f18e7414c288566f6162b95cbe3daf3",
        "b1ec901a6f747cfda56eefcfd2d98bcfc1765b070b3f5d61dc922adbd3d84288",
    ),
    "exercise": (
        "dd608f68390207c7d07ea236d6c637e6e3a1e423",
        "61543ee8c0f0cf5f3f88c3531c23de0d461db07429301b998ee7f51eb6286044",
    ),
    "period": (
        "71ab7633630736983fcda548ada88be871adc9bb",
        "af6dc09ee62d7c0076c66980d201fd456216f1397a311eeafbac50dca6d9c8cc",
    ),
    "pulses": (
        "e290d5fed7b112828c7b28600cbe031ead4b6b9a",
        "7a3e998a3829f8495acbee5d97e7d92af659a2ee5d4ca54fda507cf79d29f55a",
    ),
}


def sources(key, raw=False, fetch=False):
    commit, seal = LOCKS[key]
    body = (ROOTS[key] / (key + "-receipt.json")).read_bytes()
    require(digest(body) == seal, "changed " + key + " receipt")
    doc = json.loads(body)
    require(
        doc["conclusion"] == "success" and doc["run_attempt"] == 1,
        "uncompleted assembly",
    )
    index = doc["files"]
    if raw or fetch:
        bundle = tree(commit, fetch)
        require(
            bundle["manifest.json"] == body
            and all(digest(bundle[k]) == v for k, v in index.items()),
            "unexpected raw record",
        )
    return index


def read(index, path, name):
    raw = path.read_bytes()
    k = "audit/" + name
    require(k in index and index.pop(k) == digest(raw), "different " + name)
    return json.loads(raw)
