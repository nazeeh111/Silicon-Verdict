"""Exercise JS on archived and independent examples. Check against both Python readers."""

import copy
import json
import random
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import check_view
import examples

JS = r"""
const M=require("./model.cjs");
const input=JSON.parse(require("node:fs").readFileSync(0,"utf8"));
const assert=require("node:assert/strict");
let results=[];
for(const [key,doc,settings,keep] of input){
  const result=M.certificate(doc,settings,keep);
  const report={case:key,version:"margin-check-1",keep,settings,result};
  const options=M.options(settings);
  const observed=M.columns(doc,keep).filter(line=>line.lines.length);
  if(observed.length>1) {
    const curve=M.margin(observed[0].lines,observed[1].lines,options);
    assert(curve.length>0);
    for(const [x,y,hi,lo] of curve)assert(Number.isFinite(x)&&lo<=y&&y<=hi)
  }
  results.push(report)
}
const data=input[0][1];
for(const replace of [
 d=>d[1][0]="<script>",
 d=>d[2].pop(),
 d=>d[3].pop(),
 d=>d[3][0]=[[-1,0]],
 d=>d[4][0].reverse().pop(),
 d=>d[5][1]=-1,
 d=>d[5][2]=Number.MAX_SAFE_INTEGER
]){
  const d=structuredClone(data);
  replace(d);assert.throws(()=>M.validate(d));
}
process.stdout.write(JSON.stringify(results));
"""


def sample():
    examples_all = examples.public()
    for name, (_, _, doc) in examples_all.items():
        keys, stop = doc[4]
        for size in sorted({0, 1, stop - 1, stop, len(keys)}):
            yield name, doc, doc[-1], sorted(keys[:size])
        for opt in (
            [0, 0, 0],
            [500000, 10000, 0],
            [200000, 10000, 20100],
            [200000, 0, 0],
            [500000, 500000, 1000000],
        ):
            yield name, doc, opt, sorted(keys)
        for i in range(stop):
            yield name, doc, doc[-1], sorted(v for v in keys[:stop] if v != keys[i])
    rng = random.Random(12503)
    for i in range(120):
        n = 2 + i % 4
        m = 1 + i % 3
        row = [
            [
                [rng.randrange(1, 8000), rng.randrange(0, 6099)]
                for _ in range(1 + rng.randrange(4))
            ]
            for k in range(n * m)
        ]
        ids = list(range(n * m))
        rng.shuffle(ids)
        cfg = [rng.randrange(500001), rng.randrange(500001), rng.randrange(100001)]
        doc = [
            "wire-1",
            list("ABCDE")[:n],
            list(range(1, m + 1)),
            row,
            [ids, n * m],
            cfg,
        ]
        yield "private", doc, cfg, sorted(ids[: rng.randint(0, len(ids))])
        yield "private", doc, cfg, sorted(ids)


def main():
    queued = list(sample())
    result = subprocess.run(
        ["node", "-e", JS],
        cwd=ROOT,
        input=json.dumps(queued).encode(),
        capture_output=True,
        check=False,
        timeout=540,
    )
    if result.returncode:
        sys.exit(result.stderr.decode()[:1200])
    outputs = json.loads(result.stdout)
    states = {}
    for case, report in zip(queued, outputs, strict=True):
        try:
            s, *_ = check_view.compare(case[1], report)
            states[s] = states.get(s, 0) + 1
        except Exception:
            print(case[0], case[2:], report["result"])
            raise
    doc = queued[4][1]
    for key, value in (
        ("choice", "false"),
        ("excess", "3/2"),
        ("next", ["bad", 1]),
        ("eligible", ["absent"]),
        ("status", "unknown"),
        ("proof", [9999]),
    ):
        altered = copy.deepcopy(outputs[4])
        altered["result"][key] = value
        try:
            check_view.compare(doc, altered)
        except ValueError:
            continue
        raise ValueError("accepted " + key)
    print(
        "Verified",
        len(outputs),
        "comparisons including every single removal from published prefixes",
        states,
    )
    print("Seven invalid tables and six altered results rejected.")


if __name__ == "__main__":
    main()
