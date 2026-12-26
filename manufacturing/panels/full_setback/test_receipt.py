"""Distinguish reproducible failures from authorization or a passed layout."""

import copy
import unittest

from . import verify_control as control


class Receipt(unittest.TestCase):
    def test_read(self):
        doc = control.run()
        self.assertIs(doc["approved"], False)

    def test_changes(self):
        doc, geo, _ = control.load()
        for bad in (
            "inventory",
            "layout",
            "neighbor",
            "control",
            "network",
            "purpose",
            "identity",
            "power",
        ):
            d, g = copy.deepcopy((doc, geo))
            if bad == "inventory":
                d["layouts"]["bare"]["inventory"]["devices_with_multiplicity"][
                    "sg13_lv_pmos"
                ] -= 1
            elif bad == "layout":
                d["layouts"]["filler"]["drc"]["violations"] = {}
            elif bad == "neighbor":
                g["neighbors"]["orientations"] -= 1
            elif bad == "control":
                d["layouts"]["filler"]["devices"]["flipflop"]["match"] = True
            elif bad == "network":
                d["networks"]["drawing"]["capacitors"] -= 1
            elif bad == "purpose":
                g["areas_nm2"]["filler"]["22"] = 0
            elif bad == "identity":
                d["selection"] = "0" * 64
            elif bad == "power":
                d["physical"] = True
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                control.validate(d, g)


if __name__ == "__main__":
    unittest.main()
