"""Small independent, exact, tied and malformed capacitive fixtures."""

import copy
import itertools
import unittest
from fractions import Fraction as Q

from . import forms


def tiny():
    return {
        "floating": ["a", "b", "c", "lonely"],
        "diagonal": [5, 10, 3, 0],
        "mutual": [[0, 1, 3], [1, 2, 3]],
        "sources": {"X": [5, [[0, 2]]], "Y": [8, [[1, 4]]]},
        "direct": [[0, 1, 3]],
    }


class TestForms(unittest.TestCase):
    def test_short_chain(self):
        model = tiny()
        result = forms.derive(model)
        for x, y in itertools.product((-1, 0, 1), repeat=2):
            point = (x, y)
            # 2-3-4 series plus direct 3 in parallel, one unit Y to ground.
            want = (Q(12, 13) + 3) * (x - y) ** 2 + y * y
            values = {k: forms.evaluate(v, point) for k, v in result.items()}
            self.assertEqual(values["full"], want)
            self.assertEqual(values["incident"], 5 * x * x + 8 * y * y)
            self.assertEqual(
                values["diagonal"], (3 + Q(12, 13)) * (x * x + y * y) + y * y
            )
            self.assertEqual(values["lower"], 3 * (x - y) ** 2 + y * y)
            self.assertEqual(values["upper"], forms.direct(model, point, (x, y, 0, 0)))
            self.assertLessEqual(values["lower"], want)
            self.assertLessEqual(want, values["upper"])
            self.assertLessEqual(want, values["ground"])

    def test_no_free_nets(self):
        model = {
            "diagonal": [],
            "floating": [],
            "sources": {"x": [3, []], "y": [3, []]},
            "direct": [[0, 1, 3]],
            "mutual": [],
        }
        view = forms.derive(model)
        self.assertEqual(forms.evaluate(view["full"], [1, -1]), 12)
        self.assertEqual(forms.evaluate(view["full"], [1, 1]), 0)
        self.assertEqual(forms.evaluate(view["diagonal"], [1, 1]), 6)

    def test_pure_floating_component(self):
        model = tiny()
        model["diagonal"] = [3, 6, 3, 0]
        model["sources"] = {"X": [3, []], "Y": [3, []]}
        view = forms.derive(model)
        self.assertEqual(view["upper"], view["full"])
        self.assertEqual(view["lower"], view["ground"])

    def test_reject_bad_contacts(self):
        for field in ("mutual", "direct"):
            m = tiny()
            m[field].append(m[field][0])
            self.assertRaises(ValueError, forms.derive, m)
        m = tiny()
        m["diagonal"][0] -= 1
        self.assertRaises(ValueError, forms.derive, m)
        m = tiny()
        m["sources"]["Y"][0] = 5
        self.assertRaises(ValueError, forms.derive, m)

    def test_harmonic_check(self):
        args = forms.expand(tiny())
        out, transfer = forms.eliminate(*args)
        for i in (0, 1, 2):
            altered = copy.deepcopy(transfer)
            altered[i][1] += Q(1, 1000000)
            self.assertRaises(ValueError, forms.witness, *args, out, altered)
        out[0, 1] -= Q(1, 10**90)
        self.assertRaises(ValueError, forms.witness, *args, out, transfer)


if __name__ == "__main__":
    unittest.main()
