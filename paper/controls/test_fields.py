"""Mutation checks against the generated article and its actual numerical rows."""

import unittest

from . import fields


class Printed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, _, cls.values = fields.contents()
        cls.pages = fields.positioned(fields.PDF)

    def test_raised_marks(self):
        words = [
            (300.0, 80, "A"),
            (300.0, 140, "−72.153"),
            (296.1, 180, "∗"),
            (300.5, 202, "+18.647"),
            (313.7, 80, "B"),
            (313.7, 140, "−71.683"),
            (309.6, 245, "∗"),
            (313.7, 202, "+33.674"),
        ]
        self.assertEqual(
            fields.row_lines(words[::-1]),
            ["A −72.153 ∗ +18.647", "B −71.683 +33.674 ∗"],
        )

    def test_published(self):
        fields.compare(self.values, self.pages)

    def test_move_a_mark_or_change_a_sign(self):
        data = self.pages[2]
        j = next(
            i
            for i, line in enumerate(data)
            if "broadcast" in line and "672.827" in line
        )
        correct = fields.table_key(data[j])
        self.assertEqual(correct, "Dbroadcast-672.827+206.129-579.938*-167.020*")
        for wrong in (
            correct.replace("206.129-579.938*", "206.129*-579.938"),
            correct.replace("-672.827", "+672.827"),
            correct.replace("579.938", "579.983"),
            correct.replace("*", ""),
        ):
            pages = [list(group) for group in self.pages]
            pages[2][j] = wrong
            with self.assertRaisesRegex(ValueError, "changed Panel"):
                fields.compare(self.values, pages)


if __name__ == "__main__":
    unittest.main()
