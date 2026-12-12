import copy
import json
from pathlib import Path
import tempfile
import subprocess
import sys
import unittest

import entry
import vehicle as v
from designs import expected

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT/"benchmark"/"example"
SEED = "0a"*32


class Vehicle(unittest.TestCase):
    def test_reproduce_and_tamper(self):
        (ROOT/"build").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT/"build", ignore_cleanup_errors=True) as root:
            t = Path(root)
            roster = t/"roster"
            sha = v.prepare([EX/"add.json", EX/"factor.json"], ["add","fir35"], "uniform",
                            True, "rehearsal", roster)
            args = roster, sha, SEED
            a = v.build(*args, t/"vehicle")
            b = v.build(*args, t/"replica")
            self.assertEqual(a, b)
            self.assertFalse(a["physical"] or a["approved_for_submission"])
            self.assertEqual(a["role"], "practice")
            self.assertEqual(len(a["lanes"]), 16)
            self.assertEqual(a["lanes"][2:5], a["lanes"][5:8][::-1])
            self.assertEqual(a["lanes"][8:11], a["lanes"][11:14][::-1])
            self.assertNotIn("practice_add", (t/"vehicle/src/project.v").read_text())
            self.assertNotIn("  push:", (t/"vehicle/.github/workflows/gds.yaml").read_text())
            for loc, digest in a["checks"].items():
                self.assertEqual(v.sha((t/"vehicle"/loc).read_bytes()), digest)
            with self.assertRaisesRegex(ValueError, "commitment"):
                v.build(roster, "0"*64, SEED, t/"bad")
            with self.assertRaisesRegex(ValueError, "seed"):
                v.build(roster, sha, "untrusted", t/"bad")
            path = roster/(a["chosen"][0]["entry"]["payload_sha256"]+".json")
            path.write_bytes(path.read_bytes()+b" ")
            with self.assertRaisesRegex(ValueError, "payload"):
                v.build(*args, t/"bad")

    def test_new_task_host(self):
        (ROOT/"build").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT/"build", ignore_cleanup_errors=True) as tmp:
            folder=Path(tmp)
            project=folder/"chip"
            roster=folder/"roster"
            receipt=v.prepare([EX/"sub.json",EX/"fir57.json"], ["sub","fir57"],
                              "uniform", True, "practice seed", roster)
            v.build(roster,receipt,SEED,project)
            command=[sys.executable,"chip_score.py","self-test"]
            data=json.loads(subprocess.check_output(command,cwd=project))
            self.assertFalse(data["hardware_accessed"])
            self.assertEqual(data["tasks"],["sub","fir57"])
            self.assertEqual(data["inputs"],65536)
            self.assertEqual(data["lane_map"]["vehicle_sha256"],v.sha((project/"vehicle.json").read_bytes()))
            self.assertEqual(json.loads((project/"src/config.json").read_bytes())["SYNTH_STRATEGY"],"AREA 0")
            with (project/"oracle.json").open("ab") as f:
                f.write(b" ")
            trial=subprocess.run(command,cwd=project,capture_output=True)
            self.assertNotEqual(trial.returncode,0)
            self.assertIn(b"changed input oracle.json",trial.stderr)

    def test_draw_and_oracle(self):
        for n in [1, 2, 3, 7, 14]:
            self.assertEqual(set(range(n)), {v.index(str(i).encode(), n) for i in range(400)})
        for t in entry.COLLECTION:
            for u in entry.COLLECTION:
                if t == u:
                    continue
                files = v.harness([t, u])
                generated = v.host([t,u])
                compile(generated["bench/model.py"],"bench/model.py","exec")
                self.assertIn("check_physical(frozen)",generated["bench/model.py"])
                self.assertIn(v.reference(t), files["test/tb.sv"])
                self.assertIn(v.reference(u), files["test/tb.sv"])
                self.assertNotIn(" a ", files["test/protocol.v"].split("address<8 ?")[-1])
                self.assertIn(v.textbook(t), v.EXPERT)
                for a, b in [(0, 255), (255, 1), (13, 45)]:
                    self.assertEqual(v.oracle([t, u], a, b),
                                     [a,a^b]+[expected(t,a,b)]*6+[expected(u,a,b)]*6+[a^b,8])

    def test_reject_ineligible(self):
        def row(name):
            data = json.loads((EX/name).read_bytes())
            data["rtl_sha256"] = v.sha(entry.compile_graph(data).encode())
            return data
        a, b, c = map(row, ["add.json","fir.json","factor.json"])
        tasks = ["add","fir35"]
        with self.assertRaisesRegex(ValueError, "one authorized"):
            v.validate_pool([a,b,c], tasks)
        with self.assertRaisesRegex(ValueError, "physical forecasts"):
            v.validate_pool([a,row("entry.json")], tasks)
        with self.assertRaisesRegex(ValueError, "empty"):
            v.validate_pool([a], tasks)
        d = dict(b, id="different", creator="different")
        with self.assertRaisesRegex(ValueError, "duplicate emitted"):
            v.validate_pool([a,b,d], tasks)

    def test_mixed_selection(self):
        def row(name):
            data = json.loads((EX/name).read_bytes())
            data["rtl_sha256"] = v.sha(entry.compile_graph(data).encode())
            data["payload_sha256"] = v.sha(v.dump(data))
            return data
        a,b,c = map(row, ["add.json","fir.json","factor.json"])
        c["creator"] = "UnitTest"
        def profile(r, ps, depth, ticks):
            return dict(sat="pass", ticks=ticks, depth=depth, rtl_sha256=r["rtl_sha256"],
                        payload_sha256=r["payload_sha256"], cone_sha256="a"*64, route_ps=ps,
                        seed_11_ps=ps, seed_29_ps=ps, seed_47_ps=ps)
        direct = profile(a, 100, 10, 10)
        roster = dict(mode="mixed", entries=[a,b,c], tasks=["add","fir35"],
                      screen=dict(direct=direct), profiles={})
        for person, receipt in [(b,profile(b,170,10,12)),(c,profile(c,101,9,9))]:
            roster["profiles"][person["id"]] = dict(receipt=receipt, **v.one_profile(receipt, direct))
        selection = v.draw(roster, v.sha(v.dump(roster)), SEED)
        self.assertEqual(selection[0]["rule"], "uniform")
        self.assertEqual(selection[1]["rule"], "disagreement")
        self.assertEqual(selection[1]["entry"]["id"], c["id"])
        duplicate = copy.deepcopy(roster)
        duplicate["profiles"][c["id"]]["route_gap_ps"] = 2
        with self.assertRaisesRegex(ValueError, "changed profile"):
            v.draw(duplicate, v.sha(v.dump(duplicate)), SEED)


if __name__ == "__main__":
    unittest.main()
