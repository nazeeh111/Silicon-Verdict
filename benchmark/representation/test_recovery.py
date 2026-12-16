"""Mutation checks for the bounded recovery, including the actual failed job."""

import copy
import importlib.util
import json
import unittest
from pathlib import Path

import recovery as r


class Diagnostic(unittest.TestCase):
    def test_exact_binding(self):
        module = r.run.net_check
        previous = module.binding
        with r.reader():
            self.assertEqual(
                Path(module.binding.__file__).resolve(),
                Path(module.__file__).with_name("binding.py").resolve(),
            )
            self.assertEqual(module.binding.sha(b"abc"), r.f.sha(b"abc"))
        self.assertIs(module.binding, previous)

    def test_attempt_history(self):
        actual = r.attempts()
        self.assertEqual(len(actual), 8)
        self.assertEqual(sum(q["completed"] for q in actual.values()), 1280)
        self.assertEqual(len({x["run"] for x in actual.values()}), 8)

    def test_real_inventory(self):
        phase = "base-left"
        entry = r.attempts()[phase]
        manifest = json.loads((r.OUT / (phase + "-receipt.json")).read_bytes())[
            "manifest"
        ]
        jobs = [
            tuple(label.split("_"))
            for label in json.loads(r.run.MAPPED.read_bytes())["observations"]
        ]

        def validate(m):
            return r.inventory(phase, r.receipt(entry, m), jobs, entry)

        self.assertEqual(len(validate(manifest)), 160)
        for field, value in [
            ("conclusion", "success"),
            ("run_attempt", 2),
            ("html_url", "foreign"),
            ("head_sha", "x"),
            ("files", {}),
        ]:
            with self.assertRaises(ValueError):
                validate({**manifest, field: value})
        tampered = copy.deepcopy(manifest)
        tampered["files"][r.evidence.PREFIX + "panel.json"] = "f" * 64
        with self.assertRaises(ValueError):
            validate(tampered)

    def actual_trace(self):
        # Exercise the original import collision and recover the same record.
        stage = "base-left"
        entry = r.attempts()[stage]
        raw = r.tree(entry["commit"])
        book = r.f.read()
        prior = r.run.verify(book)["observations"]
        path = r.f.HERE.parent / "portability" / "binding.py"
        spec = importlib.util.spec_from_file_location("older_reader", path)
        old = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(old)
        with r.run.register(book) as jobs:
            job = jobs[0]
            k = r.run.job_name(job)
            body = raw[r.evidence.PREFIX + k + ".json"]
            with (
                r.patch.object(r.run.net_check, "binding", old),
                self.assertRaisesRegex(AttributeError, "has no attribute 'sha'"),
            ):
                r.run.decode(job, stage, body, prior[k])
            with r.reader():
                outcome = r.run.decode(job, stage, body, prior[k])
                self.assertEqual(outcome["snapshot"], r.f.sha(body))
                self.assertEqual(
                    r.f.encoded(outcome),
                    r.f.encoded(
                        json.loads(r.paths(stage)[1].read_bytes())["observations"][k]
                    ),
                )
                with self.assertRaises(ValueError):
                    r.run.decode(job, "both-left", body, prior[k])
                bad = copy.deepcopy(prior[k])
                bad["identities"]["base"] = "a" * 64
                with self.assertRaises(ValueError):
                    r.run.decode(job, stage, body, bad)


if __name__ == "__main__":
    import sys

    if sys.argv[1:] == ["--raw"]:
        Diagnostic().actual_trace()
        print("Recovered the failed digest call and rejected two changed traces")
    else:
        unittest.main()
