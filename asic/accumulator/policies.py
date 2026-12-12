"""Frozen mapping and clock sensitivity panel. All modes generate the same RTL."""

import argparse
from hashlib import sha256
import json

from . import stage as reference

EXTENSION = {
    "area1": ("AREA 1", 45),
    "area2": ("AREA 2", 45),
    "area3": ("AREA 3", 45),
    "clock35": ("AREA 0", 35),
}
STRATEGY = {**reference.STRATEGY, **{k: v[0] for k, v in EXTENSION.items()}}
BASE = reference.BASE


def project(mode, *, first=False):
    if mode in reference.STRATEGY:
        return reference.project(mode, first=first)
    if mode not in EXTENSION or first:
        raise ValueError("unknown implementation")
    out = reference.project("area")
    setting = json.loads(out["src/config.json"])
    setting["SYNTH_STRATEGY"], setting["CTS_DISTANCE_BETWEEN_BUFFERS"] = EXTENSION[mode]
    out["src/config.json"] = json.dumps(setting, indent=2) + "\n"
    return out


def stamp():
    def sha(raw):
        return sha256(raw).hexdigest()

    raw = (BASE / "lock.json").read_bytes()
    if sha(raw) != "cafa15e99160c8e53ab212706a0b451ad1340afe5f1b4f600bfe31a2676128c4":
        raise ValueError("modified development lock")
    return dict(
        schema="sv-one-tile-extension-v1",
        authorized=False,
        physical=False,
        plan_sha256=sha((BASE / "extension.md").read_bytes()),
        development_lock_sha256=sha(raw),
        forecasts=json.loads(raw)["trials"],
        policies={
            k: dict(
                mapping=m,
                clock_spacing_um=step,
                rtl=sha(project(k)["src/project.v"].encode()),
                config=sha(project(k)["src/config.json"].encode()),
            )
            for k, (m, step) in EXTENSION.items()
        },
    )


def check():
    if stamp() != json.loads((BASE / "extension.json").read_bytes()):
        raise ValueError("changed extension")


def stage(mode):
    if mode in reference.STRATEGY:
        return reference.stage(mode)
    check()
    dest = reference.OUT / mode
    for name, body in project(mode).items():
        path = dest / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(body.encode())
    return dest


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=STRATEGY)
    print(stage(p.parse_args().mode))
