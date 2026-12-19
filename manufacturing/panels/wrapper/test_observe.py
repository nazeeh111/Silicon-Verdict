"""Check material accounting using a synthetic layout with known overlap."""

import unittest

from . import inputs, observe


class Geometry(unittest.TestCase):
    def test_geometry(self):
        from klayout import db

        ly = db.Layout()
        top = ly.create_cell("test")
        child = ly.create_cell("tt_um_fixture")
        child.shapes(ly.layer(10, 0)).insert(db.Box(0, 0, 1200, 1000))
        child.shapes(ly.layer(10, 0)).insert(db.Box(300, 100, 700, 300))
        child.shapes(ly.layer(10, 22)).insert(db.Box(1000, 0, 2000, 1000))
        child.shapes(ly.layer(10, 24)).insert(db.Box(1100, 0, 1400, 1000))
        top.insert(db.CellInstArray(child.cell_index(), db.Trans(2000, 2000)))
        result = observe.shapes(ly, top, db, [0, 0, 5000, 5000])
        self.assertEqual(result, [1200000, 1000000, 300000, 1100000, 1700000])
        self.assertEqual(
            observe.shapes(ly, top, db, [3200, 2000, 4000, 3000])[-1], 600000
        )

    def test_inputs(self):
        for k, sz in observe.TARGET.items():
            self.assertEqual(
                sum(observe.area(t) for t in observe.partition([0, 0, *sz])),
                sz[0] * sz[1],
            )
            self.assertEqual(len(observe.positions(k)), 320 if k == "27a" else 0)
        with self.assertRaisesRegex(ValueError, "wrong source"):
            inputs.unpack(b"unregistered", inputs.META)
