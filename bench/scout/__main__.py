"""Offline two-phase one-tile compiler and replay. Never accesses a device."""
import argparse
from pathlib import Path

from ..model import dumps, loads, sha
from . import rig


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action",required=True)
    a = sub.add_parser("bind")
    for name in ("settings","procedure","parent"):
        a.add_argument(name,type=Path)
    a.add_argument("--fixture",action="store_true")
    for name in ("pilot","score","replay"):
        a = sub.add_parser(name)
        a.add_argument("parent",type=Path)
        a.add_argument("procedure",type=Path)
        a.add_argument("--published",required=True)
        if name != "pilot":
            a.add_argument("pilots",type=Path)
        if name=="replay":
            a.add_argument("scores",type=Path)
    args = p.parse_args()
    if args.action=="bind":
        result = rig.bind(loads(args.settings.read_bytes()),args.procedure.read_bytes(),args.fixture)
        with args.parent.open("xb") as f:
            f.write((dumps(result)+"\n").encode())
        print(sha(args.parent))
    elif args.action=="replay":
        pilot,score = rig.replay(args.parent,args.procedure,args.published,args.pilots,args.scores)
        print(dumps(dict(pilot=pilot,score=score)))
    else:
        f = rig.open_plan(args.parent,args.procedure,args.published)
        mark = None
        if args.action=="score":
            mark = rig.scan(f,args.published,args.pilots)
        for item in rig.commands(f,args.published,mark):
            print(dumps(item))


if __name__=="__main__":
    main()
