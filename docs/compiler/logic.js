/* Arithmetic and comparisons run without a DOM. Units stay integral until display. */
globalThis.SV_TRACE = ((data) => {
  const own = (d, k) => Object.hasOwn(d, k);
  const label = (s) => s[0].toUpperCase() + s.slice(1);
  const mean = (rows) => rows.reduce((a, b) => a + b, 0) / rows.length;
  const integer = (n, limit) => {
    if (!Number.isInteger(n) || n < 0 || n > limit)
      throw RangeError("Unsigned operand out of range");
    return n;
  };
  const policy = {
    direct: "Direct",
    binary: "Binary",
    signed: "Signed",
    shared: "Shared",
    skew: "Skew",
    joint: "Joint",
    analytic: "Analytic",
    learned: "Learned",
    digits: "Digits",
    ticks: "Settling time",
    depth: "Logic depth",
    lut: "LUT count",
    route_ps: "FPGA period",
    mapped_fs: "ASIC mapping",
  };
  const productLabel = (s) => {
    if (s === "u_arrmul8") return "Array";
    if (!s.startsWith("u_")) return label(s);
    const [, core, tail] = /^u_([a-zA-Z]+)_(.+)8$/.exec(s);
    const c = {
      csamul: "Carry-save",
      CSAwallace: "CSA-Wallace",
      dadda: "Dadda",
      wallace: "Wallace",
    }[core];
    return (
      c +
      " · " +
      { cla: "CLA", cska: "Skip", pg_rca: "PG ripple", rca: "Ripple" }[tail]
    );
  };
  const formula = (t) => {
    const [x, y] = t.slice(1).split("x");
    return x + "A + " + y + "Q";
  };
  const arms = Object.fromEntries(
    ["compiler", "ordinary", "digits"].map((k) => [
      k,
      formula(data.panels.cases[k].task),
    ]),
  );
  const families = Object.fromEntries(
    Object.keys(data.products.methods).map((m) => [m, productLabel(m)]),
  );
  const views = {
    integration: "Integration",
    filters: "Filters",
    products: "Multipliers",
    capture: "Test vectors",
    clock: "Path timing",
    schedule: "Test plans",
  };
  const corners = { tt: "Typical", ff: "Fast", ss: "Slow" };
  const samples = { sample: "24 ordinary", stress: "8 stress" };
  const stages = { mapped: "Mapped gates", routed: "Routed gates" };
  const supports = {
    pair01: "Direct and CSA-Wallace",
    pair02: "Direct and Prefix",
    pair12: "CSA-Wallace and Prefix",
  };
  const trials = Object.fromEntries(
    Object.entries(data.transfer).map(([k, v]) => [k, v.title]),
  );
  const stimuli = Object.fromEntries(
    Array.from({ length: 9 }, (_, i) => [
      String(i),
      i ? "Reference " + i : "Selected target",
    ]),
  );
  const layouts = { product: "Multiplier", base: "Base", exchange: "Exchange" };
  const suites = {
    position: "Position minimum",
    directed: "Direction minimum",
    deduplicated: "Original inputs",
  };
  const increments = (pool) =>
    Object.fromEntries(pool.map((n) => [String(n), String(n)]));
  const levels = increments([3, 5, 7, 9, 11]);
  const repeat = increments([2, 3, 4, 5, 10]);
  const power = { off: "Timing only", on: "Timing and rail" };
  const available = (dataset) =>
    dataset.type === "product"
      ? { product: layouts.product }
      : { base: layouts.base, exchange: layouts.exchange };

  function clock(s) {
    const source = data.transfer[s.trial],
      input = source.tests[+s.stimulus],
      view = s.layout,
      [x, y] = source.methods;
    const periods = (values) => [
      Math.max(...values.slice(0, 2)),
      Math.max(...values.slice(2)),
    ];
    const compare = (values) => {
      const [a, b] = periods(values);
      return {
        periods: [a, b],
        difference: a - b,
        local: [values[0] - values[2], values[1] - values[3]],
        values,
      };
    };
    const rows = Object.keys(corners).map((k) => {
      const [values, limit] = input.views[view][k];
      return {
        key: k,
        ceiling: limit,
        unconditional: compare(source.worst[view][k]),
        directed: compare(values),
      };
    });
    const row = rows.find((q) => q.key === s.corner);
    const signs = [row.unconditional.difference, row.directed.difference];
    const joint = input.predicted > 50000 && input.clear;
    if (input.clear !== Math.min(input.lead, input.room) > 50000)
      throw Error("Incorrect threshold");
    return {
      type: source.type,
      methods: [x, y],
      layout: view,
      input,
      rows,
      active: row,
      joint,
      order: signs.includes(0)
        ? "tie"
        : signs[0] * signs[1] < 0
          ? "opposite"
          : "same",
      tests: source.tests.map((t) => ({
        forecast: t.predicted,
        conditional: Math.min(t.lead, t.room),
        joint: t.predicted > 50000 && t.clear,
        name: t.name,
      })),
    };
  }
  function schedule(s) {
    const { rows, positions, reads, events } = data.plans.sets[s.suite];
    const [launch, u, v, labels] = rows[+s.burst - 1];
    const w = transition(u, v),
      enabled = s.power === "on",
      size = rows.length;
    const commands = labels.map(([a, b, bit, id]) => {
      if (!(w.changed & (1 << bit))) throw Error("Inactive diagnostic");
      return {
        id,
        pair: String(a) + b,
        bit,
        lanes: [a, 5 - a, b, 5 - b],
        from: (v >> bit) & 1,
        to: (w.q2 >> bit) & 1,
      };
    });
    const periods = +s.levels,
      runs = +s.repeat,
      samples = periods * runs * size,
      refs = enabled ? periods * runs : 0;
    const total = samples + refs + 2 * size + 2;
    if (events !== size * 17 + 17 || w.u !== u || (u ^ v) !== 1 << launch)
      throw Error("Command identity");
    const same = rows.filter((t) => t[0] === launch);
    const bins = Array.from(
      { length: 16 },
      (_, i) => rows.filter((t) => t[0] === i).length,
    );
    return {
      launch,
      word: w,
      commands,
      inputs: rows,
      groups: size,
      positions,
      reads,
      events,
      samples,
      refs,
      guards: 2 * size,
      calibrations: 2,
      total,
      perLaunch: same.length,
      bins,
      packet: packet(u, w.mask),
    };
  }

  const options = {
    trial: trials,
    stimulus: stimuli,
    layout: layouts,
    suite: suites,
    levels,
    repeat,
    power,
    view: views,
    arm: arms,
    corner: corners,
    sample: samples,
    rule: policy,
    reference: policy,
    first: families,
    second: families,
    support: supports,
    stage: stages,
  };
  const initial = {
    view: "integration",
    trial: "product0",
    stimulus: "0",
    layout: "product",
    suite: "position",
    levels: "5",
    repeat: "3",
    power: "on",
    burst: "1",
    arm: "compiler",
    corner: "tt",
    sample: "sample",
    rule: "learned",
    reference: "analytic",
    task: data.filters.groups.sample[0],
    first: "direct",
    second: "u_CSAwallace_cla8",
    support: "pair02",
    stage: "mapped",
    launch: "9",
    bit: "1",
    operandA: "205",
    operandQ: "2",
  };
  function sanitize(input) {
    const s = { ...initial };
    for (const [k, values] of Object.entries(options))
      if (own(values, input[k])) s[k] = input[k];
    const valid = available(data.transfer[s.trial]);
    if (!own(valid, s.layout)) s.layout = Object.keys(valid)[0];
    const length = data.plans.sets[s.suite].rows.length;
    if (/^[1-9]\d{0,2}$/.test(input.burst) && Number(input.burst) <= length)
      s.burst = String(input.burst);
    if (s.first === s.second)
      s.second = s.first === "prefix" ? "direct" : "prefix";
    const tasks = data.filters.groups[s.sample];
    s.task = tasks.includes(input.task) ? input.task : tasks[0];
    for (const k of ["launch", "bit", "operandA", "operandQ"])
      if (
        /^(0|[1-9]\d{0,2})$/.test(input[k]) &&
        Number(input[k]) < (k.startsWith("operand") ? 256 : 16)
      )
        s[k] = String(input[k]);
    return s;
  }
  function decision(arm, corner) {
    const q = data.panels.cases[arm],
      rows = q.rows.filter((r) => r.corner === corner);
    const compare = (assignment) =>
      rows.filter((r) => r.assignment === assignment);
    const [x, y] = q.methods,
      isolation = q.cost_fs;
    return {
      arm,
      corner,
      task: q.task,
      first: x,
      second: y,
      forecast: {
        delta: q.first_minus_second_fs,
        order: q.predicted,
        periods: isolation,
        placements: q.assignments,
      },
      sensitivity: q.sensitivity,
      margin: q.margin,
      base: compare("base"),
      exchange: compare("exchange"),
    };
  }
  function evaluate(ops, a, q) {
    const values = [integer(a, 255), integer(q, 255)];
    for (const [op, i, j] of ops) {
      const u = values[i],
        v = values[j];
      if (u === undefined || ((op === "+" || op === "-") && v === undefined))
        throw RangeError("Missing input");
      let term;
      switch (op) {
        case "+":
          term = u + v;
          break;
        case "-":
          term = u - v;
          break;
        case "*":
          term = u * j;
          break;
        case "<<":
          term = u << j;
          break;
        default:
          throw RangeError("Unsupported operation");
      }
      values.push(term & 255);
    }
    return values;
  }
  function choice(t, k) {
    const task = data.filters.tasks[t],
      m = task.policies[k],
      item = task.items[m],
      cost = item.target;
    const best = Math.min(...Object.values(task.items).map((q) => q.target));
    return {
      label: m,
      period: cost,
      best,
      extra: cost - best,
      pct: (100 * (cost - best)) / best,
      source: item.rtl,
      flag: item.mapped_limits,
    };
  }
  function filter(s) {
    const rows = data.filters.groups[s.sample].map((task) => {
      const a = choice(task, s.rule),
        b = choice(task, s.reference);
      return {
        task,
        a,
        b,
        difference: a.pct - b.pct,
        delta: a.period - b.period,
        same: a.source === b.source,
      };
    });
    const c = data.filters.contrasts[s.sample];
    const interval =
      s.rule === "learned" && own(c, s.reference)
        ? c[s.reference].paired_percentile_95
        : null;
    return {
      rows,
      meanA: mean(rows.map((r) => r.a.pct)),
      meanB: mean(rows.map((r) => r.b.pct)),
      delta: mean(rows.map((r) => r.difference)),
      counts: [-1, 0, 1].map(
        (i) => rows.filter((r) => Math.sign(r.delta) === i).length,
      ),
      same: rows.filter((r) => r.same).length,
      interval,
    };
  }
  const worse = (v, c) => Math.max(v["left_" + c], v["right_" + c]);
  function pair(first, second, corner) {
    if (first === second || !own(corners, corner))
      throw RangeError("Choose a unique pair");
    const { methods, pairs } = data.products,
      a = methods[first],
      b = methods[second];
    const record = pairs.find(
      (p) => [p.a, p.b].includes(first) && [p.a, p.b].includes(second),
    );
    const stages = [
      ["Settling", "ticks", "ticks"],
      ["FPGA", "fpga_ps", "ps"],
      ["Ideal ASIC", "ideal", "fs"],
      ["Left", "left_" + corner, "fs"],
      ["Right", "right_" + corner, "fs"],
      ["Slower side", "worse", "fs"],
    ];
    const rows = stages.map(([name, k, unit]) => {
      const [x, y] = [a, b].map((v) =>
        k === "worse" ? worse(v, corner) : v[k],
      );
      return {
        name,
        k,
        unit,
        x,
        y,
        order: Math.sign(x - y),
        relative: (100 * (x - y)) / Math.min(x, y),
      };
    });
    const target = rows.at(-1);
    const result = rows.map((v) => ({
      ...v,
      againstTarget:
        v.order * target.order === 0
          ? "tie"
          : v.order === target.order
            ? "same"
            : "reversed",
    }));
    return {
      first,
      second,
      corner,
      record,
      rows: result,
      limits: [a.limits, b.limits],
    };
  }
  function multiply(u) {
    integer(u, 65535);
    return (u & 255) * (u >>> 8);
  }
  function transition(u, v) {
    const mask = multiply(u) ^ v,
      q2 = multiply(v) ^ mask;
    return { u, v, mask, q2, changed: v ^ q2 };
  }
  function packet(u, mask, tag = 10) {
    integer(u, 65535);
    integer(mask, 65535);
    integer(tag, 255);
    const t = [0xd4, tag, 98, u & 255, u >>> 8, mask & 255, mask >>> 8];
    let crc = 0;
    for (const n of t) {
      crc ^= n;
      for (let j = 0; j < 8; j++)
        crc = ((crc << 1) ^ (crc & 128 ? 7 : 0)) & 255;
    }
    return [...t, crc].map((v) => v.toString(16).padStart(2, "0")).join("");
  }
  function probe(s) {
    const i = 16 * Number(s.launch) + Number(s.bit),
      j = Object.keys(supports).indexOf(s.support);
    const stage = s.stage ?? "mapped";
    if (
      !own(stages, stage) ||
      j < 0 ||
      !Number.isInteger(i) ||
      i < 0 ||
      i >= 256
    )
      throw RangeError("Unknown selection");
    const view = data.capture[stage],
      [changing, strict, relaxed, ...counts] = view.grid[i],
      sample = view.examples[3 * i + j];
    if (Boolean(counts[j]) !== Boolean(sample)) throw Error("Missing witness");
    const row = {
      launch: +s.launch,
      bit: +s.bit,
      changing,
      strict,
      relaxed,
      count: counts[j],
      support: s.support,
      stage,
      allSix: Object.fromEntries(
        Object.keys(stages).map((k) => [k, data.capture[k].grid[i][1]]),
      ),
      pairCounts: Object.fromEntries(
        Object.keys(stages).map((k) => [k, data.capture[k].grid[i][3 + j]]),
      ),
      registration:
        stage === "routed" && sample
          ? "p" + s.support.slice(-2) + "-" + s.launch + "-" + s.bit
          : null,
    };
    if (!sample) return { ...row, witness: null };
    const [u, v, m, q, ...lengths] = sample;
    const t = transition(u, v);
    if (
      t.mask !== m ||
      t.q2 !== q ||
      u !== (v ^ (1 << s.launch)) ||
      !(t.changed & (1 << s.bit))
    )
      throw Error("Invalid witness");
    return { ...row, witness: { ...t, lengths, request: packet(u, m) } };
  }
  return {
    trials,
    stimuli,
    layouts,
    available,
    suites,
    repeat,
    levels,
    power,
    clock,
    schedule,
    initial,
    sanitize,
    views,
    corners,
    policy,
    formula,
    arms,
    families,
    samples,
    supports,
    stages,
    decision,
    filter,
    choice,
    evaluate,
    pair,
    transition,
    packet,
    probe,
    worse,
  };
})(globalThis.SV_CHOICES);
