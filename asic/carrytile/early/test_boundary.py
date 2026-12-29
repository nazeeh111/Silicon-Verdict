"""Check the real failed perimeter inputs before starting the C++ search."""

import unittest

from ..encoded.layout import edge
from . import boundary as b


class Boundary(unittest.TestCase):
    def test_baseline(self):
        item, gds, _ = b.base(b.MODE)
        metal, shapes, drawn = b.initial(item, gds)
        self.assertLess(drawn + b.combine.measure(shapes), edge.TARGET)
        with self.assertRaisesRegex(ValueError, "starting"):
            b.initial(
                {**item, "original": {**item["original"], "geometry_sha256": "0" * 64}},
                gds,
            )
        changed = list(shapes)
        changed[0] = (0, 0, 1000, 1000)
        with self.assertRaisesRegex(ValueError, "perimeter"):
            edge.check_grid(changed, metal, 420)

    def test_panel(self):
        with self.assertRaisesRegex(ValueError, "incomplete"):
            edge.boundary_pairs({}, tuple(b.BATCH), "0" * 64)


if __name__ == "__main__":
    unittest.main()
