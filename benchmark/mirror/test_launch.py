"""Check the engine-first import order, original digest and unchanged decisions."""

import json
import unittest
from hashlib import sha256

# The engine is loaded first inside the container and the predictor first on the host.
import engine
import predict
import programs as p


class Launch(unittest.TestCase):
    def test_priority(self):
        self.assertEqual(
            p.BASE / "binding.py", p.Path(predict.binding.__file__).resolve()
        )
        engine.guard("left")
        if (p.DATA / "before-right.json").exists():
            engine.guard("right")

    def test_archive(self):
        old = p.BASE / "first-attempt"
        original = (old / "before-left.json").read_bytes()
        self.assertEqual(
            sha256(original).hexdigest(),
            "a670ea5a8e4c5caabcd5741527d6233e1786b458a4e7a55e1e65aba6d8d0d433",
        )
        first = json.loads(original)
        current = json.loads((p.DATA / "before-left.json").read_bytes())
        path = "benchmark/mirror/predict.py"
        before = (old / "predict.py.txt").read_bytes()
        self.assertEqual(first["hashes"][path], sha256(before).hexdigest())
        delta = (
            (p.ROOT / path)
            .read_text()
            .replace("import sys\n", "")
            .replace(
                "# The historical SV4 toolchain also has a binding.py and alters sys.path.\n"
                "# Resolve our local module identically for the standalone and engine imports.\n"
                "sys.path.insert(0, str(Path(__file__).resolve().parent))\n",
                "",
            )
        )
        self.assertEqual(delta.encode(), before)
        first["hashes"][path] = p.hashfile(p.ROOT / path)
        self.assertEqual(current, first)


if __name__ == "__main__":
    unittest.main()
