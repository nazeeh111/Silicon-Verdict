"""Reject missing convergence, ambiguous selection and any singular warning."""

import unittest

from characterization.transient import simulator

from . import matrix
from . import startup as g


class Startup(unittest.TestCase):
    def test_record(self):
        for middle in [(g.SUCCESS,), g.RETRY]:
            events = [matrix.SELECTED, g.START, *middle, *g.TAIL]
            text = "\n".join(events)
            info = matrix.progress(text)
            info["sequence"] = g.messages(text)
            self.assertEqual(info["sequence"], events)
            g.checked(info)
            self.assertEqual(bool(simulator.startup(text)), middle == g.RETRY)
            for i in range(len(events)):
                cut = events[:i] + events[i + 1 :]
                with self.assertRaises(ValueError):
                    g.checked({**info, "sequence": cut})
            for message in (
                "Warning: singular matrix: check node n1",
                "Note: source stepping",
                "fatal error",
                matrix.SELECTED,
            ):
                changed = text + "\n" + message
                with self.assertRaises(ValueError):
                    g.checked(
                        {**matrix.progress(changed), "sequence": g.messages(changed)}
                    )

    def test_unknown_warning(self):
        text = "\n".join(
            [matrix.SELECTED, g.START, g.SUCCESS, *g.TAIL, "Warning: nonstandard"]
        )
        with self.assertRaisesRegex(ValueError, "diagnostic"):
            simulator.startup(text)
