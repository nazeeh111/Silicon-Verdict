"""Inert plan compiler, fixture run or archive replay. No instrument access."""
import argparse
from pathlib import Path
from . import protocol,acquire
from ..model import dumps,loads,sha

p=argparse.ArgumentParser(description=__doc__)
q=p.add_subparsers(dest="mode",required=True)
example=q.add_parser("exercise")
example.add_argument("new_folder",type=Path)
example.add_argument("--layout",default="two")
bind=q.add_parser("bind")
bind.add_argument("settings",type=Path)
bind.add_argument("procedure",type=Path)
bind.add_argument("integration",type=Path)
bind.add_argument("plan",type=Path)
for command in ("compile","replay"):
    x=q.add_parser(command)
    x.add_argument("plan",type=Path)
    x.add_argument("procedure",type=Path)
    x.add_argument("--published",required=True)
    if command=="replay":
        x.add_argument("raw",type=Path)

opts=p.parse_args()
if opts.mode=="exercise":
    r=acquire.example(opts.new_folder,opts.layout)
    print("Synthetic fixture only",len(r["events"]),"waveforms")
    print(dumps(r["summary"]))
elif opts.mode=="bind":
    data=protocol.bind(loads(opts.settings.read_bytes()),opts.procedure.read_bytes(),
                       loads(opts.integration.read_bytes()))
    with opts.plan.open("x") as f:
        f.write(dumps(data)+"\n")
    print(sha(opts.plan))
elif opts.mode=="compile":
    plan=protocol.frozen(opts.plan,opts.procedure,opts.published)
    for command in acquire.commands(plan):
        print(dumps(dict(command,freeze=opts.published)))
else:
    print(dumps(protocol.replay(opts.plan,opts.procedure,opts.published,opts.raw)))
