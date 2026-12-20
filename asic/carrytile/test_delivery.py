"""Adversarial tests use the original routed pins and a compact slice of their DEF."""

import json
import unittest

from asic.carryjoint import placement
from asic.carryspan import timing
from manufacturing.records import digest, formatted

from . import delivery, stage
from .logic import LOCK


class Layout(unittest.TestCase):
    def setUp(self):
        self.mode = next(iter(delivery.RUNS))
        self.info = json.loads((delivery.RECORDS / (self.mode + ".json")).read_bytes())
        self.data = self.info["registers"]
        self.placed = self.info["placement"]

    def test_controls(self):
        names = self.data["state"]
        for view, val in (("arithmetic", 0), ("bypass", 1)):
            text = timing.program(self.data, view)
            self.assertIn(
                f"set_case_analysis {val} " + timing.names([names[105]], "/Q"), text
            )
            self.assertIn(
                "set_case_analysis 1 " + timing.names([names[139]], "/Q"), text
            )
            self.assertEqual(6, text.count("report_checks -path_delay max -from "))
            self.assertIn(names[63] + "/D", text)
            self.assertNotIn(names[64] + "/D", text)
        for key, v in (
            ("state", names[:-1]),
            ("source", names[95]),
            ("tap_indices", list(reversed(stage.TAPS))),
        ):
            with self.subTest(key=key), self.assertRaises(ValueError):
                timing.program({**self.data, key: v}, "base")

    def test_provenance(self):
        for k in self.info["pin"]:
            with self.subTest(k=k), self.assertRaises(ValueError):
                delivery.verify_pin(self.mode, {**self.info["pin"], k: "other"})
        self.assertEqual(digest(stage.manifest()), LOCK)

    def test_origin_mutations(self):
        observed = dict(
            zip(self.data["state"], self.placed["state_origins_nm"], strict=True)
        )
        observed.update(self.placed["calibration_origins_nm"])
        self.assertEqual(len(observed), 285)
        kind = "sg13cmos5l_dfrbpq_1"
        components = [
            f"    - {n} {kind} + PLACED ( {x} {y} ) {o} ;"
            for n, (x, y, o) in observed.items()
        ]
        lines = [
            "UNITS DISTANCE MICRONS 1000 ;",
            "DIEAREA ( 0 0 ) ( 202080 154980 ) ;",
            f"COMPONENTS {len(observed)} ;",
            *components,
            "END COMPONENTS",
        ]
        body = "\n".join(lines)
        net = "\n".join(f"{kind} {name} ();" for name in observed).encode()

        def parse(data):
            return placement.locate(data.encode(), net, self.data, self.info["methods"])

        out = parse(body)
        for field in ("state_origins_nm", "calibration_origins_nm", "lanes"):
            self.assertEqual(formatted(self.placed[field]), formatted(out[field]))
        a, b = components[:2]
        for altered in [
            body.replace("MICRONS 1000", "MICRONS 1"),
            body.replace("202080", "202081"),
            body.replace(kind, "sg13cmos5l_buf_1", 1),
            body.replace(b, a),
            body.replace(b, b.split("+")[0] + "+" + a.split("+")[1]),
        ]:
            with self.assertRaises(ValueError):
                parse(altered)
