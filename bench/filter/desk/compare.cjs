"use strict";
const T = require("./engine.cjs");
const { readFileSync } = require("node:fs");
const assert = require("node:assert/strict");
let thresholds = 0,
  drops = 0,
  necessary = 0,
  blocked = 0;
function test(row) {
  const [raw, limit, e, r, split, fixed] = row;
  const rows = T.parse(raw);
  const result = T.robust(rows, limit, e, r, split, fixed);
  const before = T.csv(rows);
  for (const [name, rec] of Object.entries(result.candidates)) {
    const why = T.explain(rows, name, limit, e, r, split);
    if (why.unfinished) {
      assert.equal(rec.unbounded, true);
      continue;
    }
    assert.equal(!why.failures.length, rec.effort !== undefined);
    if (why.effort === null) {
      blocked++;
      continue;
    }
    if (!why.failures.length && why.required.length) {
      // Splitting any mandatory match by relabelling the rival must
      // defeat the fixed choice even if all other reports stay in use.
      for (const { rival, job } of why.required) {
        const copy = T.parse(raw),
          orig = copy.get(rival),
          z = orig.get(job);
        orig.delete(job);
        assert(!orig.has("TestAlternative97"));
        orig.set("TestAlternative97", z);
        assert.equal(T.robust(copy, limit, e, r, split, name).choice, null);
        necessary++;
      }
    }
    if (why.failures.length) {
      for (const f of why.failures) {
        const ask = f.tasks[0];
        rows.get(f.rival).get(ask.key).v = ask.threshold;
      }
      assert.equal(T.robust(rows, limit, e, r, split, name).choice, name);
      for (const f of why.failures) {
        const ask = f.tasks[0];
        const z = rows.get(f.rival).get(ask.key);
        z.v = ask.threshold.mul(new T.Q(999999, 1000000));
        assert.equal(T.robust(rows, limit, e, r, split, name).choice, null);
        z.v = ask.threshold;
        thresholds++;
      }
      for (const f of why.failures)
        rows.get(f.rival).get(f.tasks[0].key).v = null;
    }
  }
  assert.equal(before, T.csv(rows));
  if (result.keep) {
    const mini = T.parse(raw);
    for (const [name, line] of mini)
      for (const [key, z] of line)
        if (!result.keep[name].includes(key)) z.v = null;
    assert.equal(
      T.robust(mini, limit, e, r, split, result.choice).choice,
      result.choice,
    );
    if (mini.size <= 4)
      for (const [name, labels] of Object.entries(result.keep))
        for (const key of labels) {
          const cell = mini.get(name).get(key);
          const original = cell.v;
          cell.v = null;
          assert.equal(
            T.robust(mini, limit, e, r, split, result.choice).choice,
            null,
          );
          cell.v = original;
          drops++;
        }
  }
  return [T.nominal(rows, limit), result];
}
for (const text of [
  "A,f,1,0\nB,f,1,1",
  "A,f,1,2\nA,F,1,3\nB,f,1,100",
  "A,f,1,1e5\nB,t,1,2",
  "A,f,1,0/1\nB,t,1,2",
  "A,f,1,\na,g,1,3\nB,t,1,2",
  "A,f,0,\nB,f,1,5",
  "-A,f,1,2\nB,f,1,2",
  "A,f,1,2\nB,f,1,".replace("B,", "A,"),
  "A,x,1,1/03\nB,x,1,2",
  "A,f,1,1\nB,f,1,2,3",
])
  assert.throws(() => T.parse(T.HEADER + "\n" + text));
const input = JSON.parse(readFileSync(0, "utf8"));
process.stdout.write(
  T.encode([input.map(test), { thresholds, drops, necessary, blocked }]) + "\n",
);
