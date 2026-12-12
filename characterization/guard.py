"""Transition guard from experimental layout screening to delay estimates."""

from hashlib import sha256
import json
from library import ROOT, HERE


def fingerprint(d):
    files = [
        d / p
        for p in [
            "study.gds",
            "pins.json",
            "tree.txt",
            "tracks.in",
            "design.json",
            "placed.def",
        ]
    ]
    files += [
        d.parent / "chip.v",
        d.parent / "chip.json",
        ROOT / "src/project.v",
        ROOT / "data/selection.json",
        HERE / "template.json",
        HERE / "cmos5l.json",
        HERE / "library.json",
        HERE / "artwork.py",
        HERE / "layout.py",
        HERE / "access.py",
        HERE / "route.cpp",
    ]
    return {p.name: sha256(p.read_bytes()).hexdigest() for p in files}


def strict(raw):
    def parse(pairs):
        obj = {}
        for k, v in pairs:
            if k in obj:
                raise ValueError(f"duplicate field {k}")
            obj[k] = v
        return obj

    return json.loads(raw, object_pairs_hook=parse)


def require_checks(report, expected):
    if (
        report.get("domain") != "experimental_routing"
        or report.get("foundry_signoff") is not False
    ):
        raise ValueError("wrong evidence tier")
    if (
        report.get("sha256") != expected["study.gds"]
        or report.get("inputs") != expected
    ):
        raise ValueError("stale or incomplete geometry inputs")
    for k in ("opens", "shorts", "unmapped", "screen_errors"):
        if type(report.get(k)) is not int or report[k] != 0:
            raise ValueError(f"check failed: {k}")
    checks = report.get("metal_checks", {})
    if set(checks) != {
        f"{k}_{suffix}"
        for k in (8, 19, 10, 29, 30, 49, 50)
        for suffix in ("width", "area", "space")
    }:
        raise ValueError("all metal screens required")
    for k, v in checks.items():
        if type(v) is not int or v != 0:
            raise ValueError(f"metal check failed: {k}")
    for name, value in [
        ("expected_nets", 2638),
        ("observed_clusters", 2638),
        ("probed", 8117 + 2617 * 2 + 43),
    ]:
        if type(report.get(name)) is not int or report[name] != value:
            raise ValueError(f"wrong count: {name}")


def confirm(d):
    from artwork import audit

    current = fingerprint(d)
    report = strict((d / "integrity.json").read_text())
    require_checks(report, current)
    now = audit(d)
    if any(report.get(k) != v for k, v in now.items()) or current != fingerprint(d):
        raise ValueError("conductive connectivity replay differs")
    return current
