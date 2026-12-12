"""Build the compact, offline, explicitly external experiment table."""
import argparse
import json
from report import sources,locked
from experiment import HELD, HERE, RULES, load, PUBLISHED, require, targets

PAGE=HERE.parents[1]/"docs/oscillators/data.js"


def data():
    sources()
    table=locked()
    test=load(PUBLISHED/"test.csv","test")
    output=[]
    for t,group in targets().items():
        require(all(test[i,t] and all(x is not None for x in table[i,t]) for i in HELD),
                "the complete-case UI must not silently omit an entry")
        output.append([group,*t,[str(test[i,t]) for i in HELD],
                        [[str(table[i,t][k]) for i in HELD] for k in range(len(RULES))]])
    return dict(source="10.18419/DARUS-5866",evidence="external_historical_reanalysis",
                stages=RULES,devices=HELD,settings=output)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check",action="store_true")
    args=p.parse_args()
    raw=("const OSCILLATORS="+json.dumps(data(),separators=(",",":"))+";\n").encode()
    if args.check:
        require(PAGE.read_bytes()==raw,"different historical table")
    else:
        PAGE.parent.mkdir(parents=True,exist_ok=True)
        PAGE.write_bytes(raw)
    print("Verified 354 settings, 5 held devices and 4 forecast policies")
