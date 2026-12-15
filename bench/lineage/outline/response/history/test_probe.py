"""Guard against a different command under the two reporting orders."""

import unittest

from . import probe


class Sequence(unittest.TestCase):
    def test_no_query_before_constants(self):
        warm, cold = [probe.script(k).decode() for k in probe.ORDERS]
        prefix = probe.run.FLOW.read_text()
        self.assertTrue(warm.startswith(prefix))
        self.assertTrue(cold.startswith(prefix.split("puts")[0]))
        self.assertEqual(
            warm[len(prefix) :], cold.split('puts "REPORTS_COMPLETE"\n')[-1]
        )
        self.assertIn("report_checks", warm.split("} else {")[0])
        self.assertEqual(cold.count("set_case_analysis"), 2)
        self.assertNotIn("report_", cold.split("set_case_analysis")[0])
        self.assertLess(cold.rfind("set_case_analysis"), cold.index("report_checks"))
        seq = prefix.split("} else {")[1].strip().splitlines()[:-2]
        self.assertTrue(all(line in cold for line in seq))
        self.assertIn("held_$kind.json", cold)
        with self.assertRaises(ValueError):
            probe.script("unknown")


if __name__ == "__main__":
    unittest.main()
