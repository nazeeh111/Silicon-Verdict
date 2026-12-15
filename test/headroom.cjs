"use strict";
const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");
const root = path.resolve(__dirname, "..");
const base = path.join(root, "docs/headroom");
const study = path.join(root, "bench/lineage/headroom");
const {check, margin, ticks, units} = require(path.join(base, "window.js"));
const read = p => fs.readFileSync(p, "utf8");
const json = p => JSON.parse(read(p));
const data = JSON.parse(read(path.join(base, "study.js")).split(" = ")[1].split(";")[0]);
const timing = json(path.join(study, "../outline/response/records/resistance/decisions.json"));
const cross = json(path.join(study,"../outline/response/history/paired-records/summary.json"));
const frozen = json(path.join(study, "frozen.json"));
const csv = p => read(path.join(base, p)).trim().split("\n").slice(1).map(s => s.split(","));

function test() {
  assert.ok(check(data));
  const windows = csv("windows.csv"), pulses = csv("readings.csv");
  assert.equal(windows.length, 66);
  assert.equal(pulses.length, 144);
  let endpoints = 0, correct = [0, 0], splits = 0;
  for (const row of data.rows) {
    const {code, corner, fixed} = row, cell = code + "/" + corner;
    const trial = frozen.cases[code], view = trial.corner[corner];
    assert.equal(fixed, ticks(view.reference_ps));
    assert.deepEqual(trial.stimulus, row.stimulus);
    for (const [k, v] of Object.entries(row.times)) {
      const [a,b,h] = v;
      const joined = k.startsWith("paired-");
      const ref = joined ? cross.decisions[k.slice(7)] : timing.decisions[k];
      const setting = ref.fixed[cell];
      const interval = joined ? setting : ref.selections["sub_conventional/"+code].interval[corner];
      assert.deepEqual(v, [interval.lower_fs*2,interval.upper_fs*2,interval.hold_fs*2]);
      assert.equal(fixed, setting.period_twice_fs);
      assert.equal(margin(fixed, v), setting.margin_twice_fs);
      const lines = windows.filter(line => line[0]===code && line[1]===corner && line[2]===k);
      assert.equal(lines.length,1);
      assert.deepEqual(lines[0].slice(3,8).map(ticks), [fixed,a,b,h,setting.margin_twice_fs]);
      assert.equal(lines[0][8], String(setting.pass));
      assert.deepEqual(lines[0].slice(9),["static_timing_model","HOLD",joined?data.paired:data.digital]);
      for (const e of [a, b]) for (const point of [e-1,e,e+1,fixed]) {
        assert.equal(margin(point,v)>0, point>a && point<b && h>0);
        endpoints++;
      }
    }
    for (const t of row.tests) {
      const key = "h"+t.extra;
      assert.equal(t.spacing, view.conditions[key].period_ps);
      assert.equal(t.common, view.forecasts[key].common.join(""));
      assert.equal(t.scaled, view.forecasts[key].scaled.join(""));
      const {central, fine} = t.waves;
      assert.equal(t.eligible,central.bits===fine.bits);
      if (t.eligible) {
        correct[0]+=Number(central.bits===t.common);
        correct[1]+=Number(central.bits===t.scaled);
      } else {
        splits++;
        assert.equal(cell+"/"+key, "executed/ss/h175");
        assert.equal(central.bits, "0001");
        assert.equal(fine.bits, "0011");
      }
      for (const [name, w] of Object.entries(t.waves)) {
        const loc = path.join(study, "records",corner,key+(name==="central"?"":"-fine"));
        const raw = json(path.join(loc,code+".json"));
        const pin = json(path.join(loc,"transient-headroom.json")).pin;
        assert.equal(w.source,pin.commit); assert.equal(w.run,pin.run);
        assert.equal(w.bits,raw.observations.bits.join(""));
        assert.deepEqual(w.lead,raw.observations.signals.map(x => -x.D_minus_capture_ps));
        const rows = pulses.filter(l=> l[0]===code && l[1]===corner && Number(l[2])===t.extra && l[4]===name);
        assert.equal(rows.length,4);
        for (const [i,line] of rows.entries()) {
          assert.equal(line[3],t.spacing);
          assert.equal(Number(line[5]),trial.lanes[i]);
          assert.deepEqual(line.slice(6,10),[t.common[i],t.scaled[i],row.target[i],w.bits[i]]);
          assert.equal(Number(line[10]),w.lead[i]);
          assert.equal(line[11],String(t.eligible));
          assert.equal(line[13],"false"); assert.equal(line[14],w.source);
        }
      }
    }
  }
  for (const change of [
    a => a.physical=true,
    a => a.rows.pop(),
    a => a.rows[1].times["paired-common"][0]+=2,
    a => a.rows[2].times["paired-image/default"]=[1,2,3],
    a => a.paired="",
    a => a.rows[3].times["paired-instrumented"]=null,
    a => a.rows[0].times.common[1]++,
    a => a.rows[0].tests[1].eligible=false,
    a => a.rows[1].tests[1].waves.fine.source="",
    a => a.rows[0].fixed--,
  ]) {
    const copy=structuredClone(data);change(copy);assert.equal(check(copy),false);
  }
  assert.equal(splits,1);assert.deepEqual(correct,[12,16]);
  console.log("PASS",endpoints,"strict comparisons, 66 windows, 144 readings and 10 altered inputs");
}
if(require.main===module)test();
module.exports={data,margin,units,ticks,base};
