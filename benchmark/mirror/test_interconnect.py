"""Exact intervention and component controls, without any routed outcome inputs."""

import unittest
from unittest.mock import patch

import interconnect
import remedy

DEMO = """*NAME_MAP
*1 data
*2 g
*C_UNIT 1 PF
*R_UNIT 1 OHM
*T_UNIT 1 NS
*D_NET *1 0.1
*CONN
*P in I
*I *2:B I
*CAP
1 in 0.04
2 *1:1 0.01
3 *2:B 0.01
4 *1:1 *2:B 0.04
*RES
1 in *1:1 1.7
*END
"""


class Connectivity(unittest.TestCase):
    def test_cap_is_not_a_short(self):
        net = interconnect.graph(DEMO)
        self.assertEqual(
            net["disconnected"],
            [
                {
                    "net": "data",
                    "components": [
                        {"pins": ["g:B"], "nodes": 1},
                        {"pins": ["in"], "nodes": 2},
                    ],
                }
            ],
        )
        joined = DEMO.replace("*END", "2 *1:1 *2:B 0.13\n*END")
        self.assertFalse(interconnect.graph(joined)["disconnected"])
        self.assertEqual(interconnect.graph(joined)["terminals"], 2)

    def test_reject_invalid_inputs(self):
        for broken in (
            DEMO + DEMO,
            DEMO.replace("1.7", "-1"),
            DEMO.replace("1.7", "Inf"),
            DEMO.replace("OHM", "KOHM"),
            DEMO.replace("*I *2:B", "*P in"),
        ):
            with self.assertRaises(ValueError):
                interconnect.graph(broken)

    def test_orthogonal_design(self):
        base = (remedy.p.SV4 / "route.tcl").read_text()
        self.assertEqual(base, remedy.script("base"))
        self.assertEqual(len({remedy.script(policy) for policy in remedy.POLICIES}), 6)
        for policy in remedy.POLICIES:
            a = remedy.script(policy).splitlines()
            diffs = [
                line.split()[0]
                for line, old in zip(a, base.splitlines(), strict=True)
                if line != old
            ]
            self.assertEqual(
                diffs,
                []
                if policy == "base"
                else [
                    "global_placement"
                    if policy in ("dense", "spread")
                    else "extract_parasitics"
                ],
            )
        self.assertEqual(len(remedy.prior()), 6)

    def test_fixed_layout_drift(self):
        def fake(blob, policy, method, original):
            gate = {
                "def_sha256": "a" if policy == "thin" and method == "binary" else "b",
                "net_sha256": "z",
            }
            return {side: {"assessment": gate} for side in remedy.SIDES}

        with (
            patch.object(remedy, "reduced", fake),
            self.assertRaisesRegex(ValueError, "fixed layout"),
        ):
            remedy.summary(lambda name: b"", dict.fromkeys(remedy.METHODS), {})


if __name__ == "__main__":
    unittest.main()
