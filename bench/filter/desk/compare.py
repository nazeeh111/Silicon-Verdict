"""Validate browser results with both independent Python readers. No browser needed."""

import json
import subprocess
import sys
from itertools import chain
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "guard"), str(HERE.parent)]
import exhaustive
import inspect_scale
import read_schedule
import sensitivity
import weighted


def cases():
    for _, text, limit in weighted.generate():
        yield text, limit, 0, 0, True, None
    for _, text, _, options in exhaustive.inputs():
        yield text, *options
    records = list(chain(sensitivity.filters(), sensitivity.devices()))
    for args in sensitivity.scenarios():
        for _, _, text, fixed in records:
            yield text, *args, fixed
    for text in [
        "11,A,3,10201\n2,A,2,10000\n2,B,50,\n",
        "constructor,K,1,1/7\ntoString,K,2,0.5\nown,L,3,\n",
        "X,x,1," + "9" * 80 + "." + "9" * 40 + "\nY,y,1,1/1" + "0" * 79 + "\nY,z,1,\n",
        "X,Z,2,1\nX,t,4,\nA,q,1,1\nB,s,8,1\n",
        '"A/7",F,1,2/3\r\n"Signal (1)",F,1,1.0000\r\n',
    ]:
        yield "design,job,effort,period\n" + text, 20100, 0, 50000, False, None


def start():
    tasks = list(cases())
    proc = subprocess.run(
        ["node", HERE / "compare.cjs"],
        input=json.dumps(tasks).encode(),
        stdout=subprocess.PIPE,
        timeout=3600,
        check=True,
    )
    results, summary = json.loads(proc.stdout, object_pairs_hook=read_schedule.unique)
    for i, (args, (first, second)) in enumerate(zip(tasks, results, strict=True)):
        try:
            read_schedule.check(args[0], args[1], first)
            inspect_scale.verify(args[0], second, *args[1:])
        except Exception as err:
            raise ValueError(("mismatched proof", i, args[1:])) from err
    print("Verified", len(tasks), "tables in both readers.", summary, flush=True)


if __name__ == "__main__":
    start()
