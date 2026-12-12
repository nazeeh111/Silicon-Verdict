"""Small controls that do not require an EDA installation."""

from copy import deepcopy
import json
from unittest import TestCase

from manufacturing.comparison import ARMS, CORNERS
from .paths import Launch, FULL, legacy, summary
from .proof import state_map
from .stage import project
from .study import pack, unpack
from .gates import levels
from .timing import query


def synthetic(leader, gap=50001):
    carry = legacy()
    panels = {k: {"census": [], "classes": []} for k in ARMS}
    table = {}
    control = {c: 200000 for c in CORNERS}
    for k, row in carry.items():
        ids = [{c: f"{k}_{i}_{c}" for c in CORNERS} for i in range(4)]
        paths = [
            dict(timing={c: {"lead_ps": [300, 420]} for c in CORNERS}) for _ in ids
        ]
        for i, query in enumerate(ids):
            for c in CORNERS:
                favored = i < 2 if leader == "direct" else i > 1
                table[query[c]] = dict(
                    status="exact", required_fs=300000 if favored else 300000 + gap
                )
        panels[k]["classes"].append(
            dict(
                questions=["carry"],
                stimulus=row["stimulus"],
                target=row["target"],
                paths=paths,
                queries=ids,
            )
        )
    return panels, control, table


class Accumulator(TestCase):
    def test_clock_only(self):
        base = project("area", first=True)
        current = project("area")
        self.assertEqual(base.keys(), current.keys())
        a, b = (json.loads(d.pop("src/config.json")) for d in (base, current))
        self.assertEqual(base, current)
        self.assertEqual({**a, "CTS_DISTANCE_BETWEEN_BUFFERS": 45}, b)
        self.assertEqual(b["CLOCK_PERIOD"], 20)
        self.assertNotIn("MAX_FANOUT_CONSTRAINT", b)

    def test_alias_and_duplicate(self):
        regs = [
            *(f"q{k}[{j}]" for k in range(15) for j in range(8)),
            "count[0]",
            "count[1]",
            "count[2]",
            "extra",
        ]

        def ff(i, n):
            return f"sg13cmos5l_dfrbpq_1 u{i} (.D(d),.Q({n}),.CLK(clk),.RESET_B(one));"

        regs[17] = "lane_2.b[1]"
        dut = "\n".join(ff(i, n) for i, n in enumerate(regs))
        self.assertEqual(state_map(dut)["u17"][0], 17)
        with self.assertRaises(ValueError):
            state_map(dut.replace("q4[0]", "q4[1]"))
        with self.assertRaises(ValueError):
            state_map(dut + ff(128, "q2[1]"))

    def test_launch(self):
        stim = Launch(0)
        start, end = stim.assignment("ui_in[0]", 2)
        self.assertEqual(start ^ end, FULL)
        self.assertEqual(start.bit_count(), 32768)
        self.assertEqual(stim.assignment("uio_in[4]", 2), (0, 0))
        self.assertEqual(stim.assignment("uio_in[5]", 2), (FULL, FULL))
        self.assertEqual(stim.assignment("q2[2]", 2), stim.assignment("lane_2.b[2]", 2))
        with self.assertRaises(ValueError):
            stim.assignment("lane_5.b[2]", 2)

    def test_conflicting_pins(self):
        row = dict(path=[["ui_in[0]", 1, "ui_in[0]", "foo/D"]], case={"ctrl/A": 1})
        self.assertEqual(dict(levels([row], 1))["ui_in[0]"], 0)
        self.assertIn("-fall_from", query(row, "tt"))
        bad = deepcopy(row)
        bad["path"][0][1] = 0
        self.assertIn("-rise_from", query(bad, "tt"))
        with self.assertRaises(ValueError):
            levels([row, bad], 1)

    def test_archives(self):
        obj = {"timing": [1, 2, 3]}
        x = pack(obj)
        self.assertEqual(unpack(x), obj)
        for k, v in (
            ("bytes", x["bytes"] - 1),
            ("sha256", "0" * 64),
            ("codec", "other"),
        ):
            with self.assertRaises(ValueError):
                unpack({**x, k: v})

    def test_static_control_and_radius(self):
        for name, data in legacy().items():
            lead = data["direction"]
            stage, controls, paths = synthetic(lead)
            self.assertTrue(
                summary(stage, controls, paths)["carry"][name]["clears_25ps"]
            )
            self.assertFalse(
                summary(*synthetic(lead, 50000))["carry"][name]["clears_25ps"]
            )
            self.assertFalse(
                summary(*synthetic(lead, 50001))["carry"][name]["sdf_clears_25ps"]
            )
            controls["tt"] = 250000
            self.assertFalse(
                summary(stage, controls, paths)["carry"][name]["clears_25ps"]
            )
            paths[f"{name}_3_ss"] = dict(status="missing")
            self.assertFalse(
                summary(stage, controls, paths)["carry"][name]["available"]
            )

    def test_missing_path_cannot_inherit_forecast_score(self):
        prior = {
            k: dict(v, score_fs=99800, clears_25ps=True) for k, v in legacy().items()
        }
        panels, c, paths = synthetic("direct")
        for entry in summary(panels, c, paths, prior)["prospective"].values():
            self.assertFalse(entry["available"])
            self.assertEqual(entry["status"], "no_joint_witness")
            self.assertEqual(
                set(entry), {"available", "status", "direction", "target", "stimulus"}
            )

    def test_no_selection_on_transfer(self):
        prior = legacy()
        panels, c, paths = synthetic("direct")
        for group in panels.values():
            group["classes"][0]["questions"].append("prospective")
        result = summary(panels, c, paths, prior)
        self.assertEqual(set(result), {"carry", "prospective"})
        panels["add_draw"]["classes"][0]["target"] = 99
        with self.assertRaises(ValueError):
            summary(panels, c, paths, prior)
