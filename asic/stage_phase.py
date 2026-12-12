"""Materialize an isolated experimental macro and extend its gate checker."""
from pathlib import Path
import argparse
import hashlib
import json

from phase import variant

# Check injected and non-injected operations, including every alias of the
# controls. The counter is observed on the seventh edge after reset.
ADDITIONAL = """
    begin : phase_controls
      integer code, bit_value, k, expected_a, expected_b;
      for (bit_value=0;bit_value<2;bit_value=bit_value+1) begin
        for (code=0;code<256;code=code+1) begin
          rst_n=0; rise(0,0,0,0); rst_n=1;
          rise(1,8'h33,0,0); rise(2,8'h09,0,0);
          rise(3,8'ha5,0,0); rise(4,8'h1c,0,0);
          rise(5,0,1,0); rise(5,0,1,0);
          rise(code[7:5],bit_value[7:0],code[4],code[3:0]);
          expected_a=(code==255 && bit_value==1)?165:51;
          expected_b=(code==255 && bit_value==1)?28:9;
          for (k=0;k<15;k=k+1)
            check_byte(k,oracle(k,expected_a,expected_b));
          check_byte(15,7);
        end
      end
      if (checks != 23372) $fatal(1,"incomplete phase check");
      $display("PHASE PASS combinations=512 checks=8192");
    end
"""


def stage(size, out, strategy="delay"):
    if strategy not in ("area", "delay"):
        raise ValueError("unrecognized mapping strategy")
    if size not in ("1x2", "2x2"):
        raise ValueError("unknown block")
    info = Path("info.yaml").read_text()
    tb = Path("test/tb.sv").read_text()
    run = Path("test/xunit.py").read_text()
    if (tb.count('    $display("PASS trials=') != 1 or info.count('tiles: "1x2"') != 1
            or run.count("PASS trials=276 checks=15180") != 1):
        raise ValueError("primary checker or interface drift")
    tb = tb.replace('    $display("PASS trials=', ADDITIONAL+'    $display("PASS trials=')
    run = run.replace('if "PASS trials=276 checks=15180" not in p.stdout:',
                      'if "PHASE PASS combinations=512 checks=8192" not in p.stdout or '
                      '"PASS trials=276 checks=23372" not in p.stdout:')
    if '23372' not in run:
        raise ValueError("unrecognized gate reader")
    info = info.replace('tiles: "1x2"', 'tiles: "' + size + '"')
    info = info.replace('title: "Silicon Verdict"', 'title: "Silicon Verdict phase study"')
    info = info.replace('Paired launch and capture experiment for arithmetic and DSP implementation rankings',
                        'Separate select-to-capture and launch-to-capture timing experiment')
    files = {"src/project.v":variant(Path("src/project.v").read_text()),
             "info.yaml":info, "test/tb.sv":tb, "test/xunit.py":run}
    config = Path("src/config.json").read_text()
    if strategy == "area":
        settings = json.loads(config)
        settings["SYNTH_STRATEGY"] = "AREA 0"
        config = json.dumps(settings, indent=2) + "\n"
    files["src/config.json"] = config
    digests = {}
    for path, content in files.items():
        name = out/path
        if name.resolve() == Path(path).resolve():
            raise ValueError("use an isolated directory")
        name.parent.mkdir(parents=True, exist_ok=True)
        name.write_text(content)
        digests[path] = hashlib.sha256(name.read_bytes()).hexdigest()
    receipt = dict(variant="select_to_capture", tiles=size, strategy=strategy, submitted=False, files=digests)
    (out/"variant.json").write_text(json.dumps(receipt, indent=2, sort_keys=True)+"\n")
    print((out/"variant.json").read_text())


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--tiles", choices=("1x2","2x2"), required=True)
    p.add_argument("--strategy", choices=("area", "delay"), default="delay")
    args = p.parse_args()
    stage(args.tiles, Path("build/phase-stage")/args.tiles/args.strategy, args.strategy)
