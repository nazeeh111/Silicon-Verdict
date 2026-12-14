"""Protocol, selection and synthetic negative controls. No external measurements."""
import copy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from manufacturing.devices import drc
from manufacturing.records import REV,digest
from . import gates,replay,stage


def model(path,ps=3500):
    """Fake report with known slack for unit tests only."""
    points=[dict(pin=pin,sv_transition="fr"[1-edge])
            for wire,edge,a,b in path["path"] for pin in (a,b)]
    item=dict(path_type="max",type="check",startpoint=path["launch_q"],
              endpoint=path["capture_d"],source_path=points,slack=(20000-ps)*1e-12)
    return json.dumps(dict(checks=[item]))


class Protocol(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.designs=replay.frozen()

    def test_query_count_and_protocol(self):
        total=0
        for label,data in self.designs.items():
            q=replay.requests(data)
            total+=len(q)
            for _,(path,script) in q.items():
                self.assertTrue(all(s in script.splitlines() for s in replay.timing.assumptions()))
                self.assertIn("-from [all_registers -clock_pins]",script)
                self.assertIn("-fall_through" if path["path"][0][1] else "-rise_through",script)
                self.assertIn("-fall_to" if path["path"][-1][1] else "-rise_to",script)
                self.assertNotIn("_from [get_ports",script)
        self.assertEqual(total,240)

    def test_changed_path_and_missing_path(self):
        data=self.designs["two"]
        inputs={k:model(p) for k,(p,s) in replay.requests(data).items()}
        r=replay.interpret(data,inputs)
        self.assertEqual({p["required_fs"] for p in r["paths"].values()},{3500000})
        self.assertFalse(any(v["cleared"] for v in r["outcomes"].values()))
        key=next(iter(inputs))
        arm=key.split("-")[0]
        row=json.loads(inputs[key])
        pt=row["checks"][0]["source_path"][1]
        pt["sv_transition"]="r" if pt["sv_transition"]=="f" else "f"
        inputs[key]=json.dumps(row)
        r=replay.interpret(data,inputs)
        self.assertEqual(r["paths"][key]["status"],"divergent")
        self.assertNotIn("gaps_fs",r["outcomes"][arm])
        inputs[key]='{"checks":[]}'
        self.assertEqual(replay.interpret(data,inputs)["paths"][key]["status"],"missing")
        inputs.pop(key)
        self.assertRaises(ValueError,replay.interpret,data,inputs)

    def test_direction_and_condition(self):
        data=copy.deepcopy(self.designs["area"])
        p=data["arms"]["add_draw"]["selected"]["paths"][0]
        p["path"][-1][1]^=1
        self.assertRaises(ValueError,replay.requests,data)
        p["path"][-1][1]^=1
        p["case"]["invalid/pin/extra"]=0
        self.assertRaises(ValueError,replay.requests,data)

    def test_choice_replay(self):
        data=copy.deepcopy(self.designs["area"])
        data["arms"]["add_draw"]["selected"]["winner"]^=1
        self.assertRaises(ValueError,replay.select.check_paths,"legacy",data["arms"])
        for k in self.designs:
            d=self.designs[k]
            original=self.designs["two" if k=="two" else "area"]
            task,counts=gates.build(d,original)
            self.assertIn("extra_pulse",task)
            self.assertIn("bad_data",task)
            self.assertEqual(counts["directed_snapshots"]*3,2*len(replay.requests(d)))
            self.assertGreater(counts["internal_pin_checks"],0)

    def test_three_edge_control(self):
        for a in range(256):
            for i in range(4):
                b=(a*123+17)&255
                self.assertEqual(gates.expected("dsp",a,b,i),stage.words(a,b,i))
                v=gates.expected("legacy",a,b,i)
                self.assertEqual(v[15],(160,161,163,167)[i])
                self.assertEqual(v[5],(b+a*i)%256)
                self.assertEqual(v[1],v[14])
                self.assertEqual(v[1],b if i%2==0 else a^b)

    def test_drc_scope(self):
        for key,want in [("area","1x1"),("two","1x2")]:
            for tile in ("1x1","1x2","2x2"):
                item=dict(stage=key,tiles=tile,physical=False,approved_for_submission=False,
                          gds_sha256=digest(b"toy"),process={"PDK_VERSION":REV},run="test")
                with patch.object(Path,"mkdir"),patch.object(drc,"run_deck") as call:
                    if tile==want:
                        drc.record("accumulator_"+key,None,False,delivered=(item,b"toy"))
                    else:
                        self.assertRaises(ValueError,drc.record,"accumulator_"+key,None,False,
                                          delivered=(item,b"toy"))
                    self.assertEqual(call.called,tile==want)


if __name__=="__main__":
    unittest.main()
