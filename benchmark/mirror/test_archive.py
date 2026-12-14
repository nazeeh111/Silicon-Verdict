"""Exercise only the in-memory output filter, including partial study records."""

import json
import os
import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

import programs as p

from scripts import archive_run as a


class Archive(unittest.TestCase):
    def replay(self, phase, drop=None, extra=None):
        source = {"full_name": a.REPO, "private": False}
        run = {
            "head_repository": source,
            "repository": source,
            "head_branch": "main",
            "status": "completed",
            "event": "workflow_dispatch",
            "actor": {"login": "nazeeh111"},
            "path": a.MIRROR,
            "head_sha": "1" * 40,
            "conclusion": "success",
            "run_attempt": 1,
            "html_url": "",
            "created_at": "",
            "updated_at": "",
        }
        item = {
            "name": "audit-mirror-" + phase + "-" + "1" * 40,
            "id": 1,
            "workflow_run": {"head_sha": "1" * 40},
            "digest": "synthetic",
            "size_in_bytes": 1,
        }
        files = [f"{t}_{m}.json" for t, m in p.JOBS] + [phase + ".json"]
        if phase == "prepare":
            files += ["fpga.json", "fpga.csv"]
        if drop:
            files.remove(drop)
        if extra:
            files.append(extra)
        pairs = [(a.select(item["name"], k), b"{}") for k in files]

        def api(path):
            return json.dumps(
                {"artifacts": [item]} if path.endswith("artifacts") else run
            )

        with (
            patch.dict(os.environ, {"RUNNER_TEMP": ".", "KIT_ONLY": "false"}),
            patch.object(a, "api", api),
            patch.object(a, "collect", return_value=pairs),
            patch.object(a, "execute", return_value=b"dummy") as git,
            redirect_stdout(StringIO()),
        ):
            a.publish("10000001")
            self.assertEqual(git.call_args.args[:3], ("git", "push", "origin"))

    def test_adaptive(self):
        doc = {
            "schema": "mirror-adaptive-2",
            "evidence": "asic_model",
            "device_tested": False,
            "manufacture": False,
            "groups": {
                t: {
                    "executed": ["joint", "shared"],
                    "observed_fs": {"joint": 55, "shared": 65},
                    "checks": {
                        "joint": {"eligible": True},
                        "shared": {"eligible": True},
                    },
                    "unavailable": None,
                    "baseline": {"completed": ["joint"]},
                    "learned": {"completed": ["shared", "joint"]},
                }
                for t in p.TASKS
            },
        }
        names = a.adaptive_inventory(json.dumps(doc))
        self.assertEqual(len(names), 103)
        first = doc["groups"][next(iter(p.TASKS))]
        first.update(unavailable="shared", baseline=None, learned=None)
        first["checks"]["shared"]["eligible"] = False
        with self.assertRaises(ValueError):
            a.adaptive_inventory(json.dumps(doc))
        del first["observed_fs"]["shared"]
        self.assertEqual(a.adaptive_inventory(json.dumps(doc)), names)
        first["baseline"] = {"completed": ["joint"]}
        with self.assertRaises(ValueError):
            a.adaptive_inventory(json.dumps(doc))
        first["baseline"] = None
        for bad in (["joint"], ["direct", "shared"], ["shared", "joint", "joint"], []):
            first["executed"] = bad
            with self.assertRaises(ValueError):
                a.adaptive_inventory(json.dumps(doc))

    def test_complete(self):
        for name in ("prepare", "left", "right"):
            self.replay(name)

    def test_subset(self):
        for name in ("prepare", "left", "right"):
            task, method = p.JOBS[0]
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.replay(name, drop=f"{task}_{method}.json")
            with self.assertRaises(ValueError):
                self.replay(name, extra="spare.json")
        with self.assertRaises(ValueError):
            self.replay("prepare", extra="right.json")


if __name__ == "__main__":
    unittest.main()
