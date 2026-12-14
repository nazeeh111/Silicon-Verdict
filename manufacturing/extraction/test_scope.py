"""Counterexamples for scope, missing islands and positive-control substitution."""

import unittest
from copy import deepcopy

from manufacturing.records import digest, formatted

from .audit import FIXTURES, fixtures, saved
from .macro import controls
from .probe import LAYERS, box


class Extraction(unittest.TestCase):
    def test_fixture(self):
        original = saved("probe", FIXTURES)
        self.assertEqual(fixtures(original)[10], [3, 3, 82])
        for poison in ("approval", "rows", "positive", "absence", "tool", "node"):
            bad = deepcopy(original)
            grid = bad["result"]
            if poison == "approval":
                bad["authorization"] = True
            elif poison == "rows":
                grid["10-filler"]["detailed"].pop()
            elif poison == "positive":
                grid["30-drawing"] = grid["30-filler"]
            elif poison == "absence":
                grid.pop("50-bare")
            elif poison == "tool":
                bad["tool"] = "local"
            else:
                grid["126-filler"]["ext_counts"]["node"] = 2
            with self.subTest(poison=poison), self.assertRaises(ValueError):
                fixtures(bad)

    def test_stream(self):
        rectangle = (0, 0, 3000, 3000)
        islands = b"".join(box(n, 22, *rectangle) for n in LAYERS)
        bare = b"leadend"
        layout = bare[:4] + islands + bare[4:]
        record = {
            "original": digest(bare),
            "diagnostic": digest(layout),
            "insert": {
                "position": 4,
                "length": len(islands),
                "sha256": digest(islands),
            },
            "layers": {
                n: {"count": 1, "rectangles_sha256": digest(formatted([rectangle]))}
                for n in ("M2", "M3", "M4", "TM1")
            },
        }
        self.assertEqual(
            controls(record, bare, layout)["drawing"],
            bare[:4] + b"".join(box(n, 0, *rectangle) for n in LAYERS) + bare[4:],
        )
        for i in (0, 4, 18, 19, 41, 65, len(layout) - 1):
            changed = bytearray(layout)
            changed[i] ^= 1
            attack = deepcopy(record)
            attack["diagnostic"] = digest(changed)
            attack["insert"]["sha256"] = digest(changed[4:-3])
            with self.subTest(offset=i), self.assertRaises(ValueError):
                controls(attack, bare, bytes(changed))


class IndependentChecks(unittest.TestCase):
    def test_network(self):
        from fractions import Fraction as Q

        from .network import pair, reduce_graph

        # A–X (2), X–B (3) and X–ground (5). Eliminating X adds
        # 6/10 from A to B, 10/10 and 15/10 from A and B to ground.
        edges = {
            ("LOW", "x"): Q(2),
            ("HIGH", "x"): Q(3),
            ("sub", "x"): Q(5),
            ("HIGH", "LOW"): Q("1.3"),
        }
        result = reduce_graph(edges)
        self.assertEqual(result[pair("LOW", "HIGH")], Q("1.9"))
        self.assertEqual(result[pair("LOW", "sub")], Q(1))
        self.assertEqual(result[pair("HIGH", "sub")], Q("1.5"))
        with self.assertRaises(ValueError):
            reduce_graph({**edges, ("LOW", "sub"): Q(-1)})
        with self.assertRaises(ValueError):
            reduce_graph({**edges, ("y", "z"): Q(1)})

    def test_vertical(self):
        from .audit import STACK
        from .network import validate_stack

        original = saved("stack", STACK)
        validate_stack(original)
        for bad in ("missing", "offset", "value", "shape", "scope"):
            data = deepcopy(original)
            r = data["result"]
            if bad == "missing":
                r.pop("50-one")
            elif bad == "offset":
                r["10-offset"] = r["10-filler"]
            elif bad == "scope":
                data["physical"] = True
            elif bad == "shape":
                r["30-drawing"]["ext_counts"]["node"] -= 1
            else:
                row = r["50-filler"]
                row["detailed"][1] = "LOW HIGH 7.7236f"
                row["spice_cap_sha256"] = digest(formatted(row["detailed"]))
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validate_stack(data)

    def test_macro(self):
        from .audit import COUNTS, MACRO, routed

        for bad in (
            "missing",
            "miscount",
            "zero",
            "islands",
            "scope",
            "identical",
            "reversed",
        ):
            data = saved("macro", MACRO)
            counts = saved("counts", COUNTS)
            panel = data["result"]["sv1"]
            row = panel["filler"]
            if bad == "missing":
                panel.pop("drawing")
            elif bad == "miscount":
                counts["sv1"]["drawing"]["network"][1] += 1
            elif bad == "zero":
                del row["signs"]["zero"]
            elif bad == "islands":
                row["fill_terms"]["zero"] -= 1
            elif bad == "scope":
                data["decision"] = "ready"
            elif bad == "identical":
                row["values_sha256"] = panel["bare"]["values_sha256"]
            else:
                counts["sv1"]["filler"]["value"].reverse()
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                routed(data, counts)

    def test_raw(self):
        from .full import verify

        rows = ["A B 1.6f", "A B 1.6f", "B sub 0", "C sub 4.5e-7p"]
        values = sorted(s.split()[2] for s in rows)
        receipt = {
            "capacitors": 4,
            "elements": {"C": 4},
            "signs": {"zero": 1, "positive": 3},
            "spice_cap_sha256": digest(formatted(rows)),
            "sample_values": values,
            "values_sha256": digest(formatted(values)),
        }
        counts, terms = verify(formatted(rows), receipt)
        self.assertEqual(counts["A B 1.6f"], 2)
        self.assertEqual(terms["1.6f"], 2)
        for text in ["C sub -4.5e-7p", "C sub NaN", "C sub 1.6f", "C sub"]:
            data = formatted([*rows[:3], text])
            with self.subTest(text=text), self.assertRaises(ValueError):
                verify(data, {**receipt, "spice_cap_sha256": digest(data)})


class RepeatEndpoints(unittest.TestCase):
    def test_intermediate_multisets(self):
        from collections import Counter

        from .repeat import differences

        a = Counter(['cap "b" "c" 1', 'cap "b" "c" 1', 'cap "a" "z" -0.5', "node x"])
        b = Counter(['cap "c" "b" 2', 'cap "a" "z" -0.5', 'cap "a" "d" 0', "node x"])
        out = differences(a, b)
        self.assertEqual(out["caps"], [2, 1, 2])
        self.assertEqual(out["other"], [0, 1, 0])
        self.assertEqual(out["changed_sums"], 0)
        self.assertEqual(out["touched_pairs"], 2)
        self.assertEqual(out["signs"], [{"positive": 2}, {"positive": 1, "zero": 1}])
        b['cap "b" "c" 1e-24'] = 1
        self.assertEqual(differences(a, b)["changed_sums"], 1)

    def test_endpoint(self):
        from .audit import MACRO
        from .repeat import check_panel

        original = saved("macro", MACRO)
        self.assertTrue(check_panel(original)["sv1"]["bare"]["original_strict"])
        variant = deepcopy(original)
        r = variant["result"]["sv1"]["bare"]
        r["extraction_sha256"] = "5" * 64
        r["ext_counts"]["cap"] += 3
        self.assertFalse(check_panel(variant)["sv1"]["bare"]["original_strict"])
        for name, change in [
            ("spice_cap_sha256", "5" * 64),
            ("values_sha256", "4" * 64),
            ("ext_counts", {**r["ext_counts"], "node": 1}),
            ("signs", {}),
            ("diagnostic_messages", 7),
            ("sample_values", []),
            ("gds", "0" * 64),
        ]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                candidate = deepcopy(variant)
                candidate["result"]["sv1"]["bare"][name] = change
                check_panel(candidate)
