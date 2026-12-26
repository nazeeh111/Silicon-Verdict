"use strict";
(() => {
  const names = {
    direct: "Direct",
    generate: "Generate",
    majority: "Majority",
    split: "Split",
    contract: "Compatibility",
    dense: "Dense",
    shift: "Shift",
    sparse: "Sparse",
  };
  const ps = (fs) =>
    fs == null ? "—" : (fs / 1000).toFixed(3).replace("-", "−");
  const bits = (n) => n.toString(2).padStart(3, "0");
  const task = (i) => "p" + (i >> 3) + "m" + (i & 7);
  const wire = (i) => (i < 3 ? "X" + i : "G" + (i - 2));
  const literal = (i) =>
    i < 0 ? String(i & 1) : (i & 1 ? "~" : "") + wire(i >> 1);
  function run(s, row) {
    if (
      !Number.isInteger(row) ||
      row < 0 ||
      row > 7 ||
      !Array.isArray(s.gates) ||
      !s.gates.length ||
      s.gates.length > 10
    )
      throw Error("Bad circuit");
    const live = [row & 1, (row >> 1) & 1, (row >> 2) & 1],
      steps = [];
    for (const gate of s.gates) {
      if (
        !Array.isArray(gate) ||
        gate.length !== 3 ||
        !gate.every(Number.isInteger)
      )
        throw Error("Bad gate");
      const [i, j, k] = gate;
      if (i < 0 || i >= j || j >= live.length || k < 0 || k > 4)
        throw Error("Bad gate");
      const a = live[i] ^ (k & 1),
        b = live[j] ^ ((k >> 1) & 1),
        out = k === 4 ? a ^ b : a & b;
      const step = {
        a,
        b,
        out,
        left: literal(2 * i + (k & 1)),
        right: literal(2 * j + ((k >> 1) & 1)),
        op: k === 4 ? "XOR" : "AND",
        gate: wire(live.length),
      };
      steps.push(step);
      live.push(out);
    }
    if (
      !Array.isArray(s.roots) ||
      s.roots.length !== 2 ||
      s.roots.some(
        (q) => !Number.isInteger(q) || q < -2 || q >= 2 * live.length,
      )
    )
      throw Error("Bad output");
    const output = s.roots.map((q) => (q >= 0 ? live[q >> 1] : 0) ^ (q & 1));
    return { steps, output, roots: s.roots.map(literal) };
  }
  function truthClass({ solutions: s }) {
    const u = s.uniform?.charge === s.exact.charge,
      w = s.weighted?.charge === s.exact.charge;
    return u ? (w ? "both" : "loss") : w ? "gain" : "neither";
  }
  function selection(data, role, id, corner, side, audit) {
    const table = data.tables[role][id],
      idx = ["literal", "connected", "branch"].indexOf(audit);
    if (idx < 0) throw Error("Unknown evidence rule");
    const rows = Object.entries(names).map(([key, label]) => {
      const job = table.jobs[key],
        record = data.jobs[job];
      const value = record?.period[corner][side][idx] ?? null;
      return {
        key,
        label,
        job,
        record,
        cost: table.source_costs[key] ?? null,
        value,
      };
    });
    const find = (k) => rows.find((r) => r.key === k);
    const control = find(table.control),
      chosen = find(table.chosen),
      sparse = find("sparse");
    const resolved = rows.filter((r) => r.value != null);
    const best = resolved.length
      ? Math.min(...resolved.map((r) => r.value))
      : null;
    const delta = (r) =>
      control.value == null || r.value == null ? null : control.value - r.value;
    return {
      rows,
      control,
      chosen,
      sparse,
      best,
      effect: delta(chosen),
      regret: chosen.value == null ? null : (chosen.value / best - 1) * 100,
      fastest: resolved.filter((r) => r.value === best),
      margin: delta(sparse),
      incomplete: rows.some((r) => r.job && r.value == null),
    };
  }
  function validate(data) {
    if (
      !data ||
      data.truth.instances.length !== 257 ||
      Object.keys(data.jobs).length !== 216
    )
      throw Error("Study size");
    const totals = { uniform: 0, weighted: 0 };
    for (const r of data.truth.instances) {
      if (
        !r.solutions.exact ||
        r.outputs.length !== 2 ||
        r.outputs.some((x) => !Number.isInteger(x) || x <= 0 || x >= 255)
      )
        throw Error("Task");
      for (const key of Object.keys(totals)) {
        if (!(key in r.solutions)) throw Error("Missing arm");
        if (r.solutions[key]?.charge === r.solutions.exact.charge)
          totals[key]++;
      }
      for (const sol of Object.values(r.solutions))
        if (sol) {
          if (
            sol.gates.reduce((a, g) => a + (g[2] === 4 ? 17 : 10), 0) !==
              sol.charge ||
            sol.charge < r.solutions.exact.charge
          )
            throw Error("Cost");
          for (let j = 0; j < 8; j++) {
            if (
              run(sol, j).output.some((v, i) => v !== ((r.outputs[i] >> j) & 1))
            )
              throw Error("Incorrect circuit");
          }
        }
    }
    for (const [key, total] of Object.entries(totals)) {
      if (total !== data.truth.methods["sparse_" + key + "_12"].optimal)
        throw Error("Optima");
    }
    for (const [index, rule] of ["literal", "connected", "branch"].entries()) {
      if (rule === "branch" && !data.branchReceipts) continue;
      let passed = 0;
      for (const job of Object.values(data.jobs)) {
        for (const name of ["tt", "ff", "ss"]) {
          const panel = job.period[name];
          const [a, b, c] = ["left", "right", "both"].map(
            (k) => panel[k][index],
          );
          if (
            ![a, b, c].every(
              (x) => x === null || (Number.isSafeInteger(x) && x > 0),
            ) ||
            c !== (a === null || b === null ? null : Math.max(a, b))
          )
            throw Error("Period");
        }
        if (job.period.tt.both[index] != null) passed++;
      }
      if (data.counts[rule] !== passed) throw Error("Coverage");
    }
    for (const role of ["first", "replay"])
      for (let i = 0; i < 32; i++) {
        const v = selection(data, role, task(i), "tt", "both", "connected");
        const controls = v.rows
          .slice(0, 4)
          .sort((x, y) => x.record.ideal - y.record.ideal);
        const best = controls[0],
          sparse = v.sparse;
        if (
          v.control !== best ||
          v.chosen !==
            (sparse.record?.ideal < best.record.ideal ? sparse : best)
        )
          throw Error("Selection");
      }
  }
  globalThis.SV_MODEL = {
    names,
    bits,
    task,
    ps,
    run,
    selection,
    truthClass,
    validate,
  };
})();
