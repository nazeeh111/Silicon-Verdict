"""Check the public run IDs against the experiment before fetching any ZIPs."""

import unittest

from . import counterpart as x
from . import cross_route as route


class Builds(unittest.TestCase):
    def test_settings(self):
        settings = route.settings()
        self.assertEqual(len(settings), 6)
        for (target, mode), r in settings.items():
            self.assertEqual(target, x.parent(mode)[2])
            self.assertEqual(r["initial"], "0.8200" if target == 82 else r["minimum"])
            self.assertEqual(r["warning"], target == 76)

    def test_assignment_bindings(self):
        seen = set()
        registry = route.pins()
        for group in route.GROUPS:
            cases = route.modes(group)
            self.assertEqual([x.split(m)[0] for m in cases], list(x.ORDERS))
            for m in cases:
                self.assertNotIn(m, seen)
                self.assertIsNotNone(registry[m]["evidence"])
                self.assertNotEqual(registry[m]["evidence"], registry[m]["kit_tree"])
                root, _, _ = x.parent(m)
                self.assertEqual(x.specification(m).SIGNATURE, root.SIGNATURE)
                seen.add(m)
        self.assertEqual(seen, set(x.MODES))
        with self.assertRaisesRegex(ValueError, "unknown comparison"):
            route.modes("other")


if __name__ == "__main__":
    unittest.main()
