"""No rejected estimate can reach the policy or release another request."""

import unittest
from unittest.mock import patch

import resume

LEFT = {"a": 20, "b": 22, "c": 15}
ORDER = {"baseline": ["c", "a", "b"], "learned": ["b", "a", "c"]}


class Abort(unittest.TestCase):
    def attempt(self, fail):
        called = []

        def new(name):
            self.assertNotIn(name, called)
            called.append(name)
            return {"eligible": name != fail, "views": {"tt": {"period_fs": 19}}}

        with patch.object(resume.predict, "qualifying", lambda s: s["eligible"]):
            result = resume.observe(LEFT, ORDER, new)
        self.assertEqual(called, result["executed"])
        self.assertEqual(result["unavailable"], fail)
        if fail:
            self.assertIsNone(result["baseline"])
            self.assertIsNone(result["learned"])
            self.assertNotIn(fail, result["observed_fs"])
            self.assertEqual(called[-1], fail)
        return called

    def test_first_rejected(self):
        self.assertEqual(self.attempt("c"), ["c"])

    def test_second_policy_rejected(self):
        self.assertEqual(self.attempt("b"), ["c", "b"])

    def test_complete(self):
        self.assertEqual(self.attempt(None), ["c", "b", "a"])

    def test_missing_report_fails_run(self):
        with self.assertRaises(KeyError):
            resume.observe(LEFT, ORDER, {}.__getitem__)


if __name__ == "__main__":
    unittest.main()
