"""Run the Verilog scoreboard, forward failures and report an actual xUnit result."""
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET


def main():
    root=ET.Element("testsuites",tests="1")
    suite=ET.SubElement(root,"testsuite",name="sv1",tests="1")
    case=ET.SubElement(suite,"testcase",classname="chip",name="two_edge_readout")
    try:
        subprocess.run(["iverilog","-g2012","-s","tb","-o","tb.vvp",*sys.argv[1:],"tb.sv"],
                       check=True,timeout=180)
        p=subprocess.run(["vvp","tb.vvp","+n=256"],check=True,stdout=subprocess.PIPE,
                         text=True,timeout=300)
        print(p.stdout)
        if "PASS trials=276 checks=15180" not in p.stdout:
            raise RuntimeError("incomplete scoreboard")
        ET.SubElement(case,"system-out").text=p.stdout
        suite.set("failures","0")
    except Exception as exc:
        ET.SubElement(case,"failure",message=str(exc))
        suite.set("failures","1")
        raise
    finally:
        ET.ElementTree(root).write(Path("results.xml"),encoding="utf-8",xml_declaration=True)


if __name__=="__main__":
    main()
