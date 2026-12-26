"use strict";
globalThis.filterStudy = function (data) {
  const need = (ok) => {
    if (!ok)
      throw new Error(
        "This copy of the filter study failed a consistency check.",
      );
  };
  const labels = {
    direct: "Direct",
    balanced: "Balanced",
    folded: "Folded",
    digits: "Digits",
    csa: "CSA",
    majority: "Majority",
    coupled: "Coupled",
    weave: "Weave",
    contract: "Compatibility",
    sparse: "Sparse",
  };
  const rules = {
    fitted: "Frozen correction",
    updated: "Updated fit",
    conservative: "Conservative",
    unit: "Settling ticks",
    area: "Least area",
    direct: "Direct",
    controls: "Mapped, six controls",
    plus_sparse: "Six controls + Sparse",
    conventional_oracle: "Best of six after routing",
  };
  const contexts = [
    "Typical L",
    "Typical R",
    "Slow L",
    "Slow R",
    "Fast L",
    "Fast R",
  ];
  const keys = Object.keys(data.tasks);
  need(
    data.physical === false && data.approved === false && keys.length === 64,
  );
  need(
    data.contexts.join(" ") ===
      "tt_left_fs tt_right_fs ss_left_fs ss_right_fs ff_left_fs ff_right_fs",
  );
  const tasks = {};
  const pairs = [];
  function pairKey(j, k) {
    return [j, k].sort().join("/");
  }
  for (const key of keys) {
    const task = data.tasks[key];
    const all = task.candidates;
    const jobs = Object.fromEntries(all.map((r) => [r.key, r]));
    need(
      all.length === 10 &&
        Object.keys(labels).every((k) => Object.hasOwn(jobs, k)),
    );
    const minima = contexts.map((_, i) =>
      Math.min(...all.map((x) => x.periods[i])),
    );
    const used = new Set();
    for (const row of all) {
      need(
        row.periods.length === 6 &&
          row.periods.every((n) => Number.isSafeInteger(n) && n > 0),
      );
      row.extras = row.periods.map((n, i) => n - minima[i]);
      row.warning = Object.keys(row.fanout).length;
      row.repeat = used.has(row.map);
      used.add(row.map);
      need(row.loss === Math.max(...row.extras));
    }
    need(Math.min(...all.map((x) => x.loss)) === task.optimum);
    need(
      jobs[task.choices.mapped].mapped ===
        Math.min(...all.map((x) => x.mapped)),
    );
    need(Object.keys(rules).every((k) => Object.hasOwn(jobs, task.choices[k])));
    const samples = {};
    for (const set of ["reference", "stress"]) {
      for (const [a, b] of task[set]) {
        const id = pairKey(a, b);
        need(!samples[id] && a < b && jobs[a] && jobs[b]);
        samples[id] = set;
      }
    }
    for (const a of all)
      for (const b of all) {
        if (a.key >= b.key) continue;
        const before = a.mapped - b.mapped;
        const after =
          Math.max(a.periods[0], a.periods[1]) -
          Math.max(b.periods[0], b.periods[1]);
        const flipped = before * after < 0;
        const sample = samples[pairKey(a.key, b.key)] || "other";
        need(sample !== "stress" || (a.ticks - b.ticks) * before < 0);
        pairs.push({
          key,
          a: a.key,
          b: b.key,
          before,
          after,
          flipped,
          tied: before * after === 0,
          wide: flipped && Math.min(Math.abs(before), Math.abs(after)) > 50000,
          sample,
          warning: !!(a.warning || b.warning),
          repeat: a.repeat || b.repeat,
        });
      }
    tasks[key] = { ...task, key, jobs, minima };
  }
  function compare(rule, omit = "") {
    need(Object.hasOwn(rules, rule));
    const decisions = keys
      .filter((k) => String(tasks[k].magnitude) !== String(omit))
      .map((key) => {
        const t = tasks[key];
        const a = t.jobs[t.choices.mapped],
          b = t.jobs[t.choices[rule]];
        return { key, a, b, cost: b.loss - a.loss };
      });
    const changed = decisions.filter((r) => r.a.key !== r.b.key);
    const sum = (f) => decisions.reduce((acc, r) => acc + f(r), 0);
    return {
      decisions,
      changed,
      total: decisions.length,
      mapped: sum((r) => r.a.loss),
      chosen: sum((r) => r.b.loss),
      cost: sum((r) => r.cost),
      worse: changed.filter((r) => r.cost > 0).length,
      better: changed.filter((r) => r.cost < 0).length,
      hits: sum((r) => +(r.b.loss === tasks[r.key].optimum)),
      worst: Math.max(...decisions.map((r) => r.b.loss)),
    };
  }
  function panel(clean = false, unique = false, sample = "all") {
    const subset = pairs.filter(
      (p) =>
        !((clean && p.warning) || (unique && p.repeat)) &&
        (sample === "all" || p.sample === sample),
    );
    const wide = subset.filter((p) => p.wide);
    return {
      pairs: subset,
      reversals: subset.filter((p) => p.flipped).length,
      wide,
      ties: subset.filter((p) => p.tied).length,
    };
  }
  for (const rule of Object.keys(rules)) {
    const info = compare(rule);
    const s = data.overall.policies[rule];
    need(
      info.mapped === data.overall.policies.mapped.sum_fs &&
        s.sum_fs === info.chosen &&
        s.worst_fs === info.worst &&
        s.minimax_choices === info.hits,
    );
  }
  for (const [key, x] of Object.entries(data.studies)) {
    for (const [name, ref] of Object.entries(x.pairs)) {
      const p = panel(key.includes("clean"), key.includes("map"), name);
      need(
        ref.pairs === p.pairs.length &&
          ref.wide === p.wide.length &&
          ref.reversals === p.reversals &&
          ref.ties === p.ties,
      );
    }
  }
  const encode = (rows) => rows.map((r) => r.join(",")).join("\n") + "\n";
  function csv(key, rule) {
    const t = tasks[key];
    return encode([
      [
        "task",
        "method",
        "cohort",
        "mapped_fs",
        ...data.contexts,
        "loss_fs",
        "mapped_rule",
        rule + "_rule",
        "ideal_fanout_warnings",
        "map_sha256",
      ],
      ...t.candidates.map((r) => [
        key,
        r.key,
        "modeled_ASIC",
        r.mapped,
        ...r.periods,
        r.loss,
        +(r.key === t.choices.mapped),
        +(r.key === t.choices[rule]),
        r.warning,
        r.map,
      ]),
    ]);
  }
  function pairCsv(view) {
    return encode([
      [
        "task",
        "a",
        "b",
        "cohort",
        "sample",
        "mapped_fs",
        "routed_typical_fs",
        "reversal",
        "wide_reversal",
        "ties",
        "early_warning",
        "repeat_map",
      ],
      ...view.pairs.map((p) => [
        p.key,
        p.a,
        p.b,
        "modeled_ASIC",
        p.sample,
        p.before,
        p.after,
        +p.flipped,
        +p.wide,
        +p.tied,
        +p.warning,
        +p.repeat,
      ]),
    ]);
  }
  return { tasks, keys, labels, rules, contexts, compare, panel, csv, pairCsv };
};
