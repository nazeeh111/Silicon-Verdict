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

    def test_wrapped_identity(self):
        from asic.accumulator.study import pack
        from characterization.transient import cone

        from . import console, joint

        name = "joint-tt-slice-probe"
        circuit = joint.circuit(cone.evidence.record("two", False), "slice")
        body, cols, meta = joint.configure(circuit, "tt", "slice", "probe")
        deck = joint.restrict_recording(body, cols, meta)
        tags = [matrix.SELECTED, g.START, g.SUCCESS, *g.TAIL]

        def case(events):
            text = "\n".join(events).replace(g.TAIL[1], "No. of Data Rows : 128")
            return {
                "matrix": {
                    **matrix.metadata(deck),
                    "start": g.PIN,
                    "console": console.policy(),
                },
                "matrix_log": {**matrix.progress(text), "sequence": g.messages(text)},
                "console_log": pack(text),
                "rows": 128,
            }

        s = case(tags)
        self.assertEqual(g.replay(name, deck, s), g.change(name, deck))
        delayed = case([g.START, g.SUCCESS, matrix.SELECTED, *g.TAIL])
        with self.assertRaisesRegex(ValueError, "unverified solver startup"):
            g.replay(name, deck, delayed)
        for bad in [
            {**s, "rows": 129},
            {**s, "console_log": delayed["console_log"]},
            {**s, "matrix": {**s["matrix"], "console": {}}},
            case(tags + ["Warning: unsupported command"]),
        ]:
            with self.assertRaises(ValueError):
                g.replay(name, deck, bad)
