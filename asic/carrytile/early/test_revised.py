"""Reject a plausible but unselected direct bypass boundary and copied checks."""

import json
import unittest

from manufacturing.records import formatted

from ..encoded.layout import edge_deck
from . import boundary, solution


class Lock(unittest.TestCase):
    def test_changed_proposal(self):
        doc = {k: (boundary.OUT / k).read_bytes() for k in solution.MEMBERS}
        solution.validate(doc)
        with self.assertRaisesRegex(ValueError, "members"):
            solution.validate({**doc, "other": b"wrong"})
        changed = json.loads(doc["proposal.json"])
        changed["selected"]["edge_nm"] = 305
        with self.assertRaisesRegex(ValueError, "registered boundary"):
            solution.validate({**doc, "proposal.json": formatted(changed)})

    def test_reject_wrong_layout(self):
        with self.assertRaisesRegex(ValueError, "boundary identity"):
            edge_deck.execute_identity(
                boundary.MODE, {"mode": "carrytile-b108"}, {}, {}
            )


if __name__ == "__main__":
    unittest.main()
