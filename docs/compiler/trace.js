(() => {
  "use strict";
  const d = globalThis.SV_CHOICES,
    a = globalThis.SV_TRACE;
  const $ = (id) => document.getElementById(id);
  const repo = "https://github.com/nazeeh111/Silicon-Verdict/blob/main/";
  const plans = {
    integration: "asic/deployment/plan.md",
    filters: "benchmark/unmapped/plan.md",
    products: "benchmark/product/plan.md",
    capture: "asic/product/plan.md",
    clock: "asic/product/activation.md",
    schedule: "asic/compaction/plan.md",
  };
  const questions = {
    clock:
      "Compare the worst reported endpoint with a test that drives one specified transition.",
    schedule:
      "Plan two-edge diagnostics on the routed multiplier. Inspect the comparisons that share each read.",
    integration:
      "Follow a selected filter from an isolated timing estimate to two layouts with opposite lane assignments.",
    filters:
      "Choose two rules and inspect what each would cost on the same unseen filters.",
    products:
      "Follow two unsigned 8-bit multipliers through simulation, FPGA routing and ASIC placement.",
    capture:
      "Compare the same multiplier test before and after routing. Select a bit to see which transitions work on both copies of each method.",
  };
  const decimals = [0, 1, 2, 3].map(
    (n) =>
      new Intl.NumberFormat("en-US", {
        minimumFractionDigits: n,
        maximumFractionDigits: n,
      }),
  );
  const fmt = (x, n = 0) => decimals[n].format(x);
  const signed = (x, n = 3) =>
    (x > 0 ? "+" : x < 0 ? "−" : "") + fmt(Math.abs(x), n);
  const ps = (x) => fmt(x / 1000, 3);
  const direction = (x) => signed(x / 1000);
  const pc = (x) => fmt(x, 2) + "%";
  const pct = (x) => signed(x, 2) + " pp";
  const link = (path, label) =>
    `<a class="subtle" href="${repo + path}">${label} ↗</a>`;
  const heading = (name, detail, actions = "") =>
    `<div class="sectionTitle"><div><h2>${name}</h2><p>${detail}</p></div>${actions}</div>`;
  const select = (id, title, values) =>
    `<label>${title}<select id="${id}" data-field="${id}">${Object.entries(
      values,
    )
      .map(
        ([k, v]) =>
          `<option value="${k}" ${s[id] === k ? "selected" : ""}>${v}</option>`,
      )
      .join("")}</select></label>`;
  const table = (headers, rows, caption) =>
    `<div class="sheet"><table><caption class="sr">${caption}</caption><thead><tr>${headers.map((x) => `<th scope="col">${x}</th>`).join("")}</tr></thead><tbody>${rows.map(([name, ...cells]) => `<tr><th scope="row">${name}</th>${cells.map((k) => `<td>${k}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
  const list = (rows) =>
    `<dl>${rows.map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`).join("")}</dl>`;
  const summary = (items) =>
    `<div class="facts">${items.map(([name, v, note]) => `<div><span>${name}</span><strong>${v}</strong><small>${note}</small></div>`).join("")}</div>`;
  const card = (content, classes = "") =>
    `<section class="card ${classes}">${content}</section>`;
  const pair = (x, y) => `<div class="pair">${card(x)}${card(y)}</div>`;
  const detail = (title, text, links) =>
    card(
      `<h2>${title}</h2><p>${text}</p><div class="sources">${links}</div>`,
      "gap",
    );
  const pick = (x, l, r) => (x < 0 ? l : x > 0 ? r : "Tie");
  const hue = (x) => (x < 0 ? "start" : x > 0 ? "end" : "zero");
  const btn = (title, id, attrs = "", style = "") =>
    `<button type="button" id="${id}" class="${style}" ${attrs}>${title}</button>`;
  const lower = (v) => (Math.abs(v) < 1e-8 ? 0 : v);
  let s = read(),
    selection;
  function read() {
    return a.sanitize(
      Object.fromEntries(new URLSearchParams(location.hash.slice(1))),
    );
  }
  function relative(rows, l, r, unit, render) {
    const max = Math.max(1, ...rows.map((z) => Math.abs(z[1])));
    const pow = 10 ** Math.floor(Math.log10(max));
    const scale = Math.ceil(max / pow) * pow;
    const tracks = rows
      .map(([name, value, sub, selected]) => {
        const position = 50 + (50 * value) / scale;
        return `<div class="band ${selected ? "emphasize" : ""}"><div class="bandName">${name}<small>${sub}</small></div><div class="track" aria-hidden="true"><span class="zone ${hue(value)}" style="left:${Math.min(50, position)}%;width:${Math.abs(position - 50)}%"></span><i class="dot ${hue(value)}" style="left:${position}%"></i></div><div class="bandValue">${render(value)}<small>${pick(value, l, r)}</small></div></div>`;
      })
      .join("");
    return `<div class="diverge"><div class="rulers"><span>${unit}</span><div><span>−${fmt(scale)}</span><span>0</span><span>+${fmt(scale)}</span></div><span>Lower cost</span></div>${tracks}</div>`;
  }
  function integration() {
    const q = a.decision(s.arm, s.corner),
      x = a.policy[q.first],
      y = a.policy[q.second];
    const samples = [
      ["Isolated", q.forecast.delta, "Typical · two layouts"],
      ...["base", "exchange"].map((k) => [
        k === "base" ? "Base layout" : "Exchanged",
        +q[k][2].first_minus_second_fs,
        a.corners[s.corner] + " · slower copies",
      ]),
    ];
    const prior = pick(q.forecast.delta, x, y);
    const loss = samples
      .slice(1)
      .map(([_, v]) => (v * q.forecast.delta < 0 ? Math.abs(v) : 0));
    const miss = loss.filter(Boolean).length;
    const layers = [
      ["Base", "base"],
      ["Exchange", "exchange"],
    ];
    const header =
      miss === 2
        ? "Both layouts reverse the isolated choice"
        : miss === 1
          ? "One layout reverses the isolated choice"
          : "Both layouts keep the isolated choice";
    const arms = Object.fromEntries(
      Object.entries(a.arms).map(([k, f]) => [
        k,
        f +
          " · " +
          d.panels.cases[k].methods.map((m) => a.policy[m]).join(" / "),
      ]),
    );
    const rows = layers.flatMap(([label, k]) =>
      q[k].map((r) => [
        label + " " + (r.copy === "worst" ? "· slower" : "· " + r.copy),
        r.first_lane ? r.first_lane + " / " + r.second_lane : "—",
        ps(+r.first_fs),
        ps(+r.second_fs),
        direction(+r.first_minus_second_fs),
        ps(+r.isolated_excess_fs),
      ]),
    );
    const strongest =
      q.sensitivity === "withheld"
        ? "No single method clears every test."
        : (q.sensitivity === "first" ? x : y) +
          " leads in all 12 local comparisons.";
    const note = {
      compiler:
        "Selected for a favorable prediction. Learned produced a source distinct from the conventional programs.",
      ordinary:
        "First task in the ordinary hash order. Learned and Signed share a source here, as do Analytic and Joint.",
      digits:
        "Selected for disagreement. The constrained Qwen3 program faces the best mapped conventional candidate.",
    }[s.arm];
    const local = `<div class="placements">${layers
      .map(([names, k]) => {
        const group = q[k].slice(0, 2),
          slots = group
            .flatMap((r) => [
              [+r.first_lane, x],
              [+r.second_lane, y],
            ])
            .sort((a, b) => a[0] - b[0]);
        return `<div class="laneName">${names}<span>${ps(+q[k][2].control_ceiling_fs)} ps control limit</span></div><div class="lanes">${slots.map(([l, m]) => `<div class="${m === x ? "first" : ""}"><small>Lane ${l}</small>${m}</div>`).join("")}</div>`;
      })
      .join("")}</div>`;
    const graph =
      heading(
        x + " minus " + y,
        "Setup period difference in ps. The lower requirement wins.",
      ) +
      relative(
        samples.map(([n, v, p], i) => [n, v / 1000, p, i > 0]),
        x,
        y,
        "ps",
        (v) => signed(v),
      ) +
      `<p class="hint">Negative favors ${x}. Positive favors ${y}. The isolated forecast stays at the typical corner when you switch the integrated library.</p>`;
    const context =
      heading(
        "Where the copies sit",
        "Logical lane assignments in each layout.",
      ) +
      local +
      `<p class="hint">The router can also change the logic buffers and clock branches. The control limit is the largest reference requirement.</p>`;
    const ledger =
      heading(
        "Both copies in each layout",
        "Each value is the slowest of eight data endpoints. Loss is the extra period from choosing " +
          prior +
          " in isolation, in ps.",
      ) +
      table(
        ["Layout", "Lanes", x, y, "Difference", "Loss"],
        rows,
        "Feedback periods per copy and the larger values in ps",
      );
    const hazard =
      heading(
        "Does the lead hold?",
        "Both copies, both assignments and all three libraries.",
      ) +
      `<p class="headline">${strongest}</p>` +
      list([
        ["Smallest separation", ps(q.margin) + " ps"],
        ["Error radius per method", "25 ps"],
        ["Required gap", "> 50 ps"],
      ]) +
      `<p class="hint">The gap must exceed 50 ps to the other method and to the control. This sensitivity test assigns no probability to a reversal.</p>`;
    const foot = detail(
      "What the estimates leave open",
      note +
        " None of the 72 limiting paths across the three pairs passed the stable-side stimulus test. Both original layouts have four standalone metal-density markers. Neither is cleared for fabrication.",
      link("asic/deployment/records/changes.csv", "Comparison table") +
        link("asic/deployment/README.md", "Methods and checks") +
        link("fpga/matched.md", "FPGA demonstration"),
    );
    return {
      controls:
        select("arm", "Filter and methods", arms) +
        select("corner", "Integrated cell library", a.corners),
      stats: samples.map(([k, v]) => [
        k + " winner",
        pick(v, x, y),
        ps(Math.abs(v)) + " ps advantage",
      ]),
      content: pair(graph, context) + pair(ledger, hazard) + foot,
      title: header,
      evidence: { ...q, loss_fs: loss, checks: d.panels.checks },
    };
  }

  function program(m, item, aa, qq) {
    const values = a.evaluate(item.ops, aa, qq),
      reg = (i) => (i === 0 ? "A" : i === 1 ? "Q" : "r" + (i - 1));
    const lines = item.ops
      .map(([op, i, j], k) => {
        const z =
          reg(i) +
          { "<<": " ≪ ", "*": " × ", "+": " + ", "-": " − " }[op] +
          (["+", "-"].includes(op) ? reg(j) : j);
        return `<li><span>${reg(k + 2)} = ${z}</span><span>${values[k + 2]}</span></li>`;
      })
      .join("");
    return `<div class="ops"><h3>${a.policy[m]}<small>Result ${values.at(-1)}</small></h3><ol>${lines}</ol><small title="${item.rtl}">Source ${item.rtl.slice(0, 12)}</small></div>`;
  }
  function filters() {
    const t = a.filter(s),
      q = t.rows.find((r) => r.task === s.task),
      x = a.policy[s.rule],
      y = a.policy[s.reference],
      rows = d.filters.tasks[s.task].items;
    const difference = lower(t.delta);
    const stress = s.sample === "stress";
    const explain = stress
      ? "Selected for prior disagreements. These eight tasks are a separate descriptive set."
      : "The first 24 tasks in fixed hash order. Each task has nine candidates and two placements per candidate.";
    const tasks = Object.fromEntries(
      t.rows.map((r) => [r.task, a.formula(r.task)]),
    );
    const limits = [s.rule, s.reference].map(
      (k) => t.rows.filter((r) => a.choice(r.task, k).flag > 0).length,
    );
    const largest = Math.max(1, ...t.rows.flatMap((r) => [r.a.pct, r.b.pct]));
    const scale = Math.ceil(largest / 5) * 5;
    const series = t.rows
      .map((r, i) => {
        const txt =
          a.formula(r.task) +
          ", " +
          x +
          " " +
          pc(r.a.pct) +
          ", " +
          y +
          " " +
          pc(r.b.pct);
        return btn(
          `<span class="sticks"><i style="height:${(100 * r.a.pct) / scale}%"></i><i style="height:${(100 * r.b.pct) / scale}%"></i></span><span class="idx">${i + 1}</span>`,
          "pick-" + r.task,
          `data-task="${r.task}" aria-label="${txt}" title="${txt}" aria-pressed="${r.task === s.task}"`,
          "column",
        );
      })
      .join("");
    const chart =
      heading(
        "Cost of each choice",
        "Extra period as a percentage of the best of nine. Select a task to examine both programs.",
      ) +
      `<div class="legend"><span><i></i>${x}</span><span><i></i>${y}</span></div>
 <div class="bars"><div class="ticks"><span>${scale}%</span><span>${scale / 2}</span><span>0</span></div><div class="chartCells" role="group" aria-label="Tasks in fixed order">${series}</div></div>
 <p class="hint">${explain} A zero marks a best or tied choice.</p>`;
    const counts =
      heading(
        x + " vs " + y,
        "Compare costs on the same tasks, including ties.",
      ) +
      list([
        ["Lower / tied / higher", t.counts.join(" / ")],
        ["Identical RTL", t.same + " / " + t.rows.length],
        ["Flagged maps · first / second", limits.join(" / ")],
      ]) +
      (t.interval
        ? `<p class="hint">Paired 95% range for the difference, in percentage points, using 10,000 resamples of tasks.</p><p class="interval">${signed(t.interval[0], 2)} to ${signed(t.interval[1], 2)}</p>`
        : `<p class="hint">No paired range was registered for this contrast. The sample is fixed.</p>`) +
      `<p class="hint">Flags refer to ideal mapping before routing. All placements in this panel met the study’s route checks.</p>`;
    const ledger =
      heading(
        a.formula(s.task) + " modulo 256",
        "Task " +
          (t.rows.indexOf(q) + 1) +
          " of " +
          t.rows.length +
          ". Typical setup in ps. The slower side sets the cost.",
      ) +
      table(
        ["Candidate", "Ideal", "Left", "Right", "Cost"],
        aSorted(rows).map((k) => {
          const m = rows[k],
            name = a.policy[k],
            why = [k === q.a.label ? "1" : "", k === q.b.label ? "2" : ""]
              .filter(Boolean)
              .join(",");
          return [
            `<span class="${k === q.a.label ? "selected" : ""}">${name}</span>${why ? `<sup> ${why}</sup>` : ""}`,
            ps(m.mapped_fs) + (m.mapped_limits ? "*" : ""),
            ps(m.left_tt),
            ps(m.right_tt),
            pc((100 * (m.target - q.a.best)) / q.a.best),
          ];
        }),
        "All nine costs and map flags",
      ) +
      `<p class="hint">1 selects ${a.policy[q.a.label]} and 2 selects ${a.policy[q.b.label]}. An asterisk marks one or more electrical limits at ideal mapping.</p>`;
    const selected =
      heading(
        "This decision",
        "Both methods use independent byte inputs A and Q.",
      ) +
      list([
        ["First rule", a.policy[q.a.label]],
        ["Second rule", a.policy[q.b.label]],
        ["First minus second", direction(q.delta) + " ps"],
        ["Best of nine", ps(q.a.best) + " ps"],
        ["Source hashes", q.same ? "Identical" : "Distinct"],
      ]) +
      `<p class="hint">${explainRule(s.rule)} ${s.reference !== s.rule ? explainRule(s.reference) : ""}</p>`;
    const programPair = card(
      heading(
        "Check the arithmetic",
        "Edit the inputs to run the actual instructions in the two selected programs. Every result keeps the low byte.",
      ) +
        `<div class="operands"><label>A<input type="number" inputmode="numeric" min="0" max="255" id="operandA" data-field="operandA" value="${s.operandA}"></label><label>Q<input type="number" inputmode="numeric" min="0" max="255" id="operandQ" data-field="operandQ" value="${s.operandQ}"></label>${btn("Run example", "evaluate")}</div>
 <div class="sourcePair">${[q.a, q.b].map((m) => program(m.label, rows[m.label], +s.operandA, +s.operandQ)).join("")}</div>`,
      "gap",
    );
    return {
      controls:
        select("sample", "Task set", a.samples) +
        select("rule", "First rule", a.policy) +
        select("reference", "Second rule", a.policy) +
        select("task", "Filter", tasks),
      stats: [
        [x + " cost", pc(t.meanA), "Mean excess period"],
        [y + " cost", pc(t.meanB), "Mean excess period"],
        ["Difference", pct(difference), "First minus second"],
      ],
      title:
        (difference === 0
          ? "Equal mean cost"
          : (difference < 0 ? x : y) + " has lower mean cost") + " on this set",
      content:
        pair(chart, counts) +
        pair(ledger, selected) +
        programPair +
        detail(
          "How to interpret cost",
          "The two compilers search the same menu of 1,263 programs. The mapping rule evaluates nine implementations with synthesis. No design in either group clears all nine ideal electrical checks. Routing logs also show skipped enclosure entries. These fixtures cannot be submitted as chips.",
          link("benchmark/unmapped/records/choices.csv", "Choices") +
            link("benchmark/unmapped/records/outcomes.csv", "Outcomes") +
            link("benchmark/unmapped/analysis.md", "Scoring"),
        ),
      evidence: {
        ...t,
        selection: q,
        programs: rows,
        inputs: [+s.operandA, +s.operandQ],
      },
    };
  }
  function aSorted(rows) {
    return d.filters.methods
      .slice()
      .sort((x, y) => rows[x].target - rows[y].target);
  }
  function explainRule(k) {
    return (
      {
        learned: "Learned corrects estimated cost using 50 earlier tasks.",
        analytic: "Analytic uses operation and carry depth.",
        digits: "Digits uses constrained choices from local Qwen3-0.6B.",
        mapped_fs: "ASIC mapping uses all nine mapped estimates.",
        route_ps: "FPGA period uses a median of three seeds.",
        ticks: "Settling uses the last simulated transition.",
      }[k] ??
      (d.filters.methods.includes(k)
        ? a.policy[k] + " always uses that source."
        : a.policy[k] + " chooses the lowest cost of nine.")
    );
  }

  const bySample = {};
  for (const p of d.products.pairs) {
    const batch = (bySample[p.sample] ??= { flips: 0, strict: 0 });
    const label = a.pair(p.a, p.b, "tt").rows[2].againstTarget;
    batch.flips += Number(label === "reversed");
    batch.strict += Number(label !== "tie");
  }
  function products() {
    const cases = d.products,
      result = a.pair(s.first, s.second, s.corner),
      [l, r] = [s.first, s.second].map((k) => cases.methods[k]);
    const [x, y] = [a.families[s.first], a.families[s.second]],
      target = result.rows.at(-1);
    const comparison = result.rows.map((t) => [
      t.name,
      t.relative,
      t.unit === "fs" ? "ASIC · ps" : t.unit,
      false,
    ]);
    const ref = result.record.sample;
    const sample = {
      reference: "Hash sample",
      stress: "Disagreement sample",
      other: "Other census pair",
    }[ref];
    const { flips, strict } = bySample[ref];
    const firstItems = Object.fromEntries(
      Object.entries(a.families).filter(([k]) => k !== s.second),
    );
    const secondItems = Object.fromEntries(
      Object.entries(a.families).filter(([k]) => k !== s.first),
    );
    const graph =
      heading(
        "Relative difference",
        "First minus second divided by the lower value at each stage.",
      ) +
      relative(comparison, "First", "Second", "%", (v) => signed(v, 2) + "%") +
      `<p class="hint">Negative favors the first multiplier. Percentages normalize the two estimates within each row. FPGA and ASIC periods refer to different technologies.</p>`;
    const winner =
      target.order === 0 ? "Tie" : target.order < 0 ? "First" : "Second";
    const caption = (t) => (t.unit === "fs" ? "ps" : t.unit);
    const early = result.rows[2];
    const detailRows = result.rows.map((t) => [
      t.name + " (" + caption(t) + ")",
      t.unit === "fs" ? ps(t.x) : fmt(t.x),
      t.unit === "fs" ? ps(t.y) : fmt(t.y),
      t.againstTarget === "reversed"
        ? "Reversal"
        : t.againstTarget === "same"
          ? "Same"
          : "Tied",
    ]);
    const compare =
      heading(
        "Timing and logic",
        "Relative to the slower placement at the selected library.",
      ) +
      table(
        ["Stage", "First", "Second", "Order"],
        detailRows,
        "Values and reversals against the slower placement",
      ) +
      `<p class="hint">The ASIC ideal forecast is always typical. FPGA uses the Linux build. Both use the frozen pre-layout estimates.</p>`;
    const sampleBox =
      heading(
        sample,
        "One 8-bit product, 22 methods and 231 unordered pairs.",
      ) +
      list([
        ["Ideal to typical reversals", flips + " / " + strict],
        ["Forecast fanout flags", result.limits.join(" / ")],
        [
          "Same lead beyond 50 ps",
          result.record.stable_25ps ? "All six views" : "No",
        ],
      ]) +
      `<p class="hint">The reversal count is for this sample’s strict comparisons at the typical corner. The stability check spans both placements and all three libraries.</p>
 <div class="jumps">${btn("Next ideal reversal", "nextPair")}${btn("Swap order", "swap")}</div>`;
    const hosts =
      heading(
        "Same seed, different host",
        "Routed FPGA estimates in ps. The two input files gave identical periods on each host.",
      ) +
      table(
        ["Method", "Host", "Seed 1", "2", "3"],
        [l, r].flatMap((m, i) =>
          ["linux", "macos"].map((h) => [
            i ? "Second" : "First",
            h === "macos" ? "Mac" : "Linux",
            ...m.seeds[h].map((v) => fmt(v)),
          ]),
        ),
        "Cross-host seed estimates",
      ) +
      `<p class="hint">Across all methods, 25 of 66 individual periods matched between hosts. Neither report is a measurement on a board.</p>`;
    return {
      controls:
        select("first", "First multiplier", firstItems) +
        select("second", "Second multiplier", secondItems) +
        select("corner", "Cell library", a.corners),
      stats: [
        [
          "Ideal mapping",
          pick(early.order, "First", "Second"),
          ps(Math.abs(early.x - early.y)) + " ps margin",
        ],
        [
          "After placement",
          winner,
          ps(Math.abs(target.x - target.y)) + " ps margin",
        ],
        [
          "Cost of ideal choice",
          early.order === 0
            ? "Tied"
            : pc(early.order === -target.order ? Math.abs(target.relative) : 0),
          "Relative to this pair",
        ],
      ],
      content:
        pair(graph, sampleBox) +
        pair(compare, hosts) +
        detail(
          "What changed?",
          x +
            " and " +
            y +
            " compute the same unsigned product. The selected timing corner applies to the two extracted placements. A change in order can reflect cell loading, routing and clock distribution. This comparison cannot identify one cause.",
          link(
            "benchmark/product/records/measurements-model.csv",
            "All placements",
          ) +
            link(
              "benchmark/product/records/host-order.json",
              "Router crossover",
            ) +
            link("benchmark/product/README.md", "Methods"),
        ),
      title:
        early.againstTarget === "reversed"
          ? "Ideal mapping and placement reverse the order"
          : early.againstTarget === "same"
            ? "The ideal order survives this placement test"
            : "One estimate is tied",
      evidence: { ...result, firstInputs: l, secondInputs: r },
    };
  }

  function capture() {
    const active = d.capture[s.stage],
      grid = active.grid,
      pos = a.probe(s),
      w = pos.witness,
      num = Object.keys(a.supports).indexOf(s.support) + 3;
    const range = Object.fromEntries(
      Array.from({ length: 16 }, (_, i) => [i, String(i)]),
    );
    const labels = Object.keys(range)
      .map((v) => `<span>${v}</span>`)
      .join("");
    const cells = grid
      .map((r, i) => {
        const x = i >> 4,
          y = i % 16,
          c = r[num],
          picked = x === pos.launch && y === pos.bit;
        const name =
          "Launch " +
          x +
          ", output " +
          y +
          ", " +
          fmt(c) +
          " stable of " +
          fmt(r[0]) +
          " changes";
        const shade =
          c === 0
            ? r[0]
              ? "missing"
              : "none"
            : c === r[0]
              ? "full"
              : "fraction";
        return (
          (y === 0 ? `<span>${x}</span>` : "") +
          btn(
            "",
            "c-" + i,
            `data-cell="${i}" aria-pressed="${picked}" title="${name}" aria-label="${name}" tabindex="${picked ? 0 : -1}"`,
            shade,
          )
        );
      })
      .join("");
    const spectrum =
      heading(
        "Which transitions work?",
        "One input bit changes. Select a cell or use the arrow keys.",
      ) +
      `<div class="axes"><div class="axisTop">Output bit</div><div class="axisSide">Launch bit</div><div class="matrix" role="group" aria-label="Stable witness positions"><span></span>${labels}${cells}</div></div>
 <div class="keygrid">${[
   ["none", "No change"],
   ["missing", "No stable case"],
   ["fraction", "Some"],
   ["full", "All changes"],
 ]
   .map(([key, name]) => `<span><i class="${key}"></i>${name}</span>`)
   .join("")}</div>
 <p class="hint">Each cell counts starting words out of 65,536. A transition may change several output bits.</p>
 <h3>What changes after routing?</h3>
 <p>All six copies still share 174 positions. One position gains a test and another loses its last one.</p>
 <div class="jumps">${d.capture.changes.map(([i, x, y]) => btn(`${i >> 4} → ${i % 16} · ${signed(y - x, 0)}`, "change-" + i, `data-compare="${i}" aria-label="Compare all six copies from input ${i >> 4} to output ${i % 16}"`)).join("")}</div>`;
    const bytes = (v) => v.toUpperCase().match(/../g).join(" ");
    const stamp = w
      ? `<div class="flow">${["U", "V", "Q₂"].map((k, i) => `<span><small>${k}</small>${fmt([w.u, w.v, w.q2][i])}</span>`).join('<span aria-hidden="true">→</span>')}</div>
 ${list([
   ["Mask", fmt(w.mask)],
   ["First product", fmt((w.u & 255) * (w.u >>> 8))],
   ["Second product", fmt((w.v & 255) * (w.v >>> 8))],
   ["Path lengths in nets", w.lengths.join(" · ")],
 ])}
 <h3>FPGA request bytes</h3><code class="bytes">${bytes(w.request)}</code>
 <p class="hint">Generated packet for two updates and tag 10. These bytes encode the example. No packet is sent.</p>`
      : `<p>${pos.changing ? "This output can change, but no transition here satisfies the strict condition on all four copies." : "No starting word changes this output when this bit is flipped."}</p>${btn("Find next witness", "nextVector")}`;
    const chosen =
      heading(
        "Input " + pos.launch + " → output " + pos.bit,
        w
          ? "First checked starting word in ascending order."
          : "No test for the current selection.",
      ) +
      stamp +
      `<h3>Coverage at this position</h3>` +
      table(
        ["Stable cases", "Mapped", "Routed"],
        [
          [
            "Selected four",
            fmt(pos.pairCounts.mapped),
            fmt(pos.pairCounts.routed),
          ],
          ["All six", fmt(pos.allSix.mapped), fmt(pos.allSix.routed)],
        ],
        "Matching single-bit transitions at both stages",
      ) +
      list([
        ["Output changes", fmt(pos.changing)],
        ["All six · Boolean test", fmt(pos.relaxed)],
        ...(pos.registration ? [["Firmware test ID", pos.registration]] : []),
      ]);
    const packet = d.capture.packet;
    const demo = card(
      heading(
        "Rehearse two edges",
        "The mask makes the first capture equal to V. The second uses the same mask on the new product.",
      ) +
        `<p>F multiplies the low and high bytes of a 16-bit word. Load U, hold mask M = V XOR F(U), and expect F(V) XOR M on the second edge. A response change requires different product bits at the two inputs.</p>
 <p>In the checked FPGA example, U = 259 and V = 771 give a mask of 768. All six readbacks equal 777. The two lines below are a simulated request and reply.</p>
 <div class="record"><code>${bytes(packet.request_hex)}</code><code>${bytes(packet.reply_hex)}</code></div>
 <p class="hint">The functional checks compare settled logic. The extra Boolean test allows a changing pin when it cannot affect the Boolean output. Such a change can still affect delay.</p>
 <div class="sources">${link("fpga/product.md", "FPGA procedure")}${link("asic/product/README.md", "Coverage")}${link(active.pin_file, "All checked pins")}${link("bench/panels/README.md", "Replay the firmware")}</div>`,
      "gap",
    );
    const positions = grid.filter((v) => v[num] !== 0).length;
    return {
      controls:
        select("stage", "Logic stage", a.stages) +
        select("support", "Methods", a.supports) +
        select("launch", "Launch bit", range) +
        select("bit", "Output bit", range),
      stats: [
        ["Positions with a test", positions + " / 256", "Selected methods"],
        [
          "All six · stable pins",
          fmt(grid.reduce((v, t) => v + t[1], 0)),
          "Transition and bit cases",
        ],
        [
          a.stages[s.stage] + " · tests",
          fmt(active.trials),
          "One witness per usable pair and bit position",
        ],
      ],
      content: pair(spectrum, chosen) + demo,
      title: w
        ? fmt(pos.count) + " eligible transitions at this bit position"
        : "No stable witness for this bit position",
      evidence: {
        ...pos,
        simulatedPacket: packet,
        scope: s.stage + "_logic",
        matrix: grid,
      },
    };
  }
  function clock() {
    const result = a.clock(s),
      {
        input,
        active,
        methods: [left, right],
      } = result;
    const article = d.transfer[s.trial];
    const equation = result.type === "product" ? "Multiplier" : a.arms[s.trial];
    const aggregate = active.unconditional,
      single = active.directed;
    const worth = (a) => pick(a.difference, left, right);
    const lead = (t) => ps(Math.abs(t.difference)) + " ps apart";
    const bars = [
      ["Worst endpoint", aggregate.difference / 1000, "All result bits", false],
      ["Selected path", single.difference / 1000, "Bit " + input.path[1], true],
      ...single.local.map((v, i) => [
        "Copy " + (i + 1),
        v / 1000,
        "Selected path",
        false,
      ]),
    ];
    const compare =
      heading(
        left + " minus " + right,
        "Required period in ps. The slower copy sets each method’s result.",
      ) +
      relative(bars, left, right, "ps", (v) => signed(v)) +
      `<p class="hint">Negative favors ${left}. Positive favors ${right}. The worst endpoint can be a different bit in each lane. On the selected path, all four lanes must exercise the same output bit.</p>`;
    const words =
      heading("One transition", equation + " · " + a.stimuli[s.stimulus]) +
      `<div class="wordSteps">${input.words.map((v, i) => `<span><small>${["Preload", "One edge", "Two edges"][i]}</small><b>${fmt(v)}</b></span>`).join('<i aria-hidden="true">→</i>')}</div>` +
      list([
        [
          result.type === "product" ? "Shared mask" : "Held input A",
          fmt(input.input),
        ],
        ["Launch bit", input.path[0]],
        ["Result bit", input.path[1]],
        ["Predicted winner", result.methods[input.winner]],
        ["Control limit", ps(active.ceiling) + " ps"],
      ]);
    const rows = result.rows.flatMap((r) =>
      [
        ["Worst", r.unconditional],
        ["Bit " + input.path[1], r.directed],
      ].map(([title, z]) => [
        a.corners[r.key] + " · " + title,
        ...z.periods.map(ps),
        direction(z.difference),
        worth(z),
      ]),
    );
    const values =
      heading(
        "Does the order change with the library?",
        "Required periods of slower copies in ps. Both rows in each library use the same layout.",
      ) +
      table(
        ["Condition", left, right, "Difference", "Winner"],
        rows,
        "Static and path-specific periods",
      ) +
      `<p class="hint">${result.type === "product" ? "Six multiplier lanes in one layout. Four participate in this comparison." : "The base and exchanged assignments put the two methods in opposite lane positions. Choose another assignment above."}</p>`;
    const both = result.joint,
      gate =
        heading(
          "Do both checks pass?",
          result.type === "product"
            ? "All four copies in three libraries."
            : "Pairwise copies in both layouts and all three libraries.",
        ) +
        list([
          ["Advance score", direction(input.predicted) + " ps"],
          ["Minimum lead", direction(input.lead) + " ps"],
          ["Control headroom", direction(input.room) + " ps"],
          ["Required for each", "> 50 ps"],
          ["Both checks", both ? "Pass" : "Withheld"],
        ]) +
        `<p class="hint">The prediction and conditional timing check must both clear the margin. The ±25 ps sensitivity test gives no probability of success on a chip.</p>`;
    const keys = result.tests.map((t, i) => [
      i ? "Draw " + i : "Target",
      direction(t.forecast),
      direction(t.conditional),
      t.joint ? "Pass" : "Hold",
    ]);
    const title =
      result.order === "opposite"
        ? "The selected bit and worst endpoint favor different methods"
        : result.order === "same"
          ? "The selected bit and worst endpoint favor the same method"
          : "At least one estimate is tied";
    const account = card(
      heading(
        "The target and its reference draws",
        "Margins in ps. The conditional margin is the lesser of the predicted winner’s lead and headroom over controls.",
      ) +
        table(
          ["Selection", "Advance", "Conditional", "Joint"],
          keys,
          "Results for this pair",
        ) +
        `<div class="sources">${result.type === "product" ? link("asic/product/records/mask/transfer.csv", "All multiplier stimuli") : link("asic/deployment/records/conditional/rows.csv", "All filter paths")}${link("asic/mixed/plan.md", "Mixed chip plan")}</div>`,
      "gap",
    );
    return {
      controls:
        select("trial", "Function and methods", a.trials) +
        select("stimulus", "Test", a.stimuli) +
        (result.type === "dsp"
          ? select("layout", "Assignment", a.available(article))
          : "") +
        select("corner", "Library", a.corners),
      stats: [
        ["Worst endpoint", worth(aggregate), lead(aggregate)],
        ["Selected path", worth(single), lead(single)],
        [
          "Joint screen",
          both ? "Pass" : "Withheld",
          "Prediction and conditional timing",
        ],
      ],
      title,
      content: pair(compare, words) + pair(values, gate) + account,
      evidence: result,
    };
  }

  function schedule() {
    const report = a.schedule(s),
      { word: w, commands, inputs } = report;
    const chosen = Object.fromEntries(
      inputs.map(([bit], i) => [
        i + 1,
        i + 1 + " of " + inputs.length + " · bit " + bit,
      ]),
    );
    const width = Math.max(...report.bins);
    const bars = report.bins
      .map((v, i) => {
        const number = inputs.findIndex((t) => t[0] === i) + 1;
        return `<button class="switchBar" type="button" id="burst-${i}" data-burst="${number}" aria-label="First command for launch bit ${i}, ${v} commands" aria-pressed="${i === report.launch}"><span>${v}</span><i style="height:${(v * 90) / width}px"></i><b>${i}</b></button>`;
      })
      .join("");
    const first =
      heading(
        "Acquisitions by launch bit",
        "Choose a column to jump to its first command. Numbers show how many starting words are needed at that bit.",
      ) +
      `<div class="launchBins">${bars}</div><div class="legend">Launch bit</div>` +
      table(
        ["Coverage", "First", "Merged", "Greedy", "Minimum"],
        ["position", "directed"].map((k) => {
          const o = d.plans.minima[k];
          return [
            k === "position" ? "Position" : "Direction",
            fmt(o.required),
            fmt(o.deduplicated),
            fmt(o.greedy),
            fmt(o.commands),
          ];
        }),
        "Number of commands per objective",
      ) +
      `<p class="hint">First uses one test for each supported target. Merged keeps those same inputs. The minimum can change the input and path. Use a new forecast for changed stimuli.</p>`;
    const word =
      heading(
        "Command " + s.burst,
        "One mask drives all four compared lanes. Read all six words.",
      ) +
      `<div class="wordSteps">${[w.u, w.v, w.q2].map((v, i) => `<span><small>${["Preload", "One edge", "Two edges"][i]}</small><b>${fmt(v)}</b></span>`).join('<i aria-hidden="true">→</i>')}</div>` +
      list([
        ["Mask", fmt(w.mask)],
        ["Launch bit", report.launch],
        ["Assigned comparisons", commands.length],
      ]) +
      `<h3>Simulated FPGA request</h3><code class="bytes">${report.packet.match(/../g).join(" ").toUpperCase()}</code><p class="hint">Two updates, tag 10. This example generates bytes locally. No device is connected.</p>`;
    const cases =
      heading(
        "Which targets share this read?",
        "One waveform and one set of readbacks serve the entire command. Select a bit to inspect its routed coverage.",
      ) +
      `<div class="sharedGrid">${["01", "02", "12"]
        .map((key) => {
          const matches = commands
            .filter((q) => q.pair === key)
            .sort((x, y) => x.bit - y.bit || x.from - y.from);
          return `<div><b>${a.supports["pair" + key]}</b><div>${matches.map((v) => btn("Bit " + v.bit + " " + (v.from ? "↓" : "↑"), "show-" + key + "-" + v.bit, `data-inspect="${key}-${v.bit}" title="${v.id}"`)).join("") || '<span class="hint">No assigned targets</span>'}</div></div>`;
        })
        .join(
          "",
        )}</div><p class="hint">The arrow shows the transition at the output on the second edge. Results from one read are dependent. The test-vector page shows the first witness at a position, which can differ from this command.</p>`;
    const costs =
      heading("Events in one run", "One device and one operating condition.") +
      list([
        ["Test bursts", fmt(report.samples)],
        ["Slower guards", fmt(report.guards)],
        ["Clock calibrations", 2],
        ["Zero-input references", fmt(report.refs)],
        ["Total events", fmt(report.total)],
      ]) +
      `<p class="hint">This counts events. Duration depends on preload, scan and instrument latency. Rail energy cannot be assigned to individual lanes.</p>`;
    const context =
      s.suite === "position"
        ? "The minimum keeps all 548 supported positions. Just " +
          d.plans.unchanged +
          " assigned targets retain their original input pair."
        : s.suite === "directed"
          ? "This suite covers both objectives. The other 1,094 direction combinations have no supported gate witness."
          : "This suite reuses every original input pair. Identical commands share a transfer.";
    return {
      controls:
        select("suite", "Test plan", a.suites) +
        select("burst", "Command", chosen) +
        select("levels", "Periods", a.levels) +
        select("repeat", "Repeats", a.repeat) +
        select("power", "Acquisition", a.power),
      stats: [
        ["Commands per period", fmt(report.groups), "One repeat"],
        ["Assigned targets", fmt(report.positions), "At this gate revision"],
        ["Run events", fmt(report.total), "Including guards and references"],
      ],
      title: commands.length + " comparisons on command " + s.burst,
      content:
        pair(first, word) +
        pair(cases, costs) +
        detail(
          "What the minimum covers",
          context +
            " No timing or device outcome enters the coverage objective.",
          link("asic/compaction/README.md", "Proof and inputs") +
            link("bench/panels/README.md", "Replay this schedule"),
        ),
      evidence: report,
    };
  }

  const views = { integration, filters, products, capture, clock, schedule };
  function update(keep = null) {
    const screen = views[s.view]();
    selection = {
      physical: false,
      approved: false,
      measured: false,
      evidence: d.evidence,
      scope: s.view,
      controls: s,
      results: screen.evidence,
      inputs: d.sources,
    };
    $("question").textContent = questions[s.view];
    $("protocol").href =
      repo +
      (s.view === "clock" && d.transfer[s.trial].type === "dsp"
        ? "asic/deployment/shared.md"
        : plans[s.view]);
    const before = $("views").scrollLeft;
    $("views").hidden = false;
    $("views").innerHTML = Object.entries(a.views)
      .map(([k, name]) =>
        btn(
          name,
          "view-" + k,
          `data-view="${k}" aria-pressed="${s.view === k}"`,
        ),
      )
      .join("");
    $("views").scrollLeft = before;
    $("filters").hidden = false;
    $("filters").innerHTML =
      screen.controls +
      `<div class="actions">${btn("Reset", "reset", "", "reset")}${btn("Copy link", "share")}${btn('Save data <svg width="16" height="16" viewBox="0 0 20 20" aria-hidden="true"><path d="M10 2v10M6 8l4 4 4-4M3 12v5h14v-5"/></svg>', "save", "", "primary")}</div>`;
    $("results").innerHTML =
      summary(screen.stats) +
      `<div class="takeaway"><span>${screen.title}</span></div>` +
      screen.content;
    $("announce").textContent = screen.title;
    if (keep && $(keep)) $(keep).focus({ preventScroll: true });
  }
  function commit(changes, focus, replace = false) {
    s = a.sanitize({ ...s, ...changes });
    const args = new URLSearchParams(
      Object.entries(s).filter(([k, v]) => k === "view" || v !== a.initial[k]),
    );
    history[replace ? "replaceState" : "pushState"](null, "", "#" + args);
    update(focus);
  }
  function operate() {
    const entry = {};
    for (const k of ["operandA", "operandQ"]) {
      const field = $(k);
      if (!/^\d{1,3}$/.test(field.value) || +field.value > 255) {
        field.setCustomValidity("Use a whole number from 0 to 255.");
        field.reportValidity();
        field.addEventListener("input", () => field.setCustomValidity(""), {
          once: true,
        });
        return;
      }
      entry[k] = String(+field.value);
    }
    commit(entry, "evaluate");
    $("announce").textContent = "Updated both arithmetic programs";
  }
  function jump(j, focus) {
    const i = (j + 256) % 256;
    commit(
      { launch: String(i >> 4), bit: String(i % 16) },
      focus ? "c-" + i : null,
      true,
    );
  }
  $("main").addEventListener("change", (event) => {
    const k = event.target.dataset.field;
    if (k) commit({ [k]: event.target.value }, k);
  });
  $("main").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && e.target.matches("input[type=number]")) {
      e.preventDefault();
      operate();
      return;
    }
    const i = e.target.dataset.cell;
    if (i === undefined) return;
    const stride = {
      ArrowLeft: -1,
      ArrowRight: 1,
      ArrowDown: 16,
      ArrowUp: -16,
    };
    if (Object.hasOwn(stride, e.key)) {
      e.preventDefault();
      jump(+i + stride[e.key], true);
    }
  });
  $("main").addEventListener("click", async (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    if (b.dataset.view) commit({ view: b.dataset.view }, b.id);
    else if (b.dataset.burst) commit({ burst: b.dataset.burst }, b.id);
    else if (b.dataset.inspect) {
      const [key, bit] = b.dataset.inspect.split("-");
      const item = a.schedule(s);
      commit(
        {
          view: "capture",
          support: "pair" + key,
          stage: "routed",
          launch: String(item.launch),
          bit,
        },
        "view-capture",
      );
    } else if (b.dataset.task) commit({ task: b.dataset.task }, b.id);
    else if (b.dataset.cell !== undefined) jump(+b.dataset.cell, true);
    else if (b.dataset.compare !== undefined) {
      const target = +b.dataset.compare;
      commit(
        {
          launch: String(target >> 4),
          bit: String(target % 16),
          stage: "routed",
        },
        "c-" + target,
      );
    } else if (b.id === "reset")
      commit({ ...a.initial, view: s.view }, "reset");
    else if (b.id === "swap")
      commit({ first: s.second, second: s.first }, "swap");
    else if (b.id === "nextPair") {
      const pool = d.products.pairs.filter(
        (p) => a.pair(p.a, p.b, s.corner).rows[2].againstTarget === "reversed",
      );
      const idx = pool.findIndex(
        (p) => [p.a, p.b].includes(s.first) && [p.a, p.b].includes(s.second),
      );
      if (pool.length) {
        const next = pool[(idx + 1) % pool.length];
        commit({ first: next.a, second: next.b }, "nextPair");
      }
    } else if (b.id === "nextVector") {
      let i = +s.launch * 16 + Number(s.bit),
        n = 3 + Object.keys(a.supports).indexOf(s.support);
      do i = (i + 1) % 256;
      while (!d.capture[s.stage].grid[i][n]);
      jump(i, true);
    } else if (b.id === "evaluate") operate();
    else if (b.id === "share") {
      if (!location.hash || location.hash === "#main")
        commit({}, "share", true);
      try {
        await navigator.clipboard.writeText(location.href);
        $("share").textContent = "Copied";
        $("announce").textContent = "Link copied";
      } catch {
        const holder = document.createElement("input");
        holder.type = "text";
        holder.className = "manualLink";
        holder.readOnly = true;
        holder.value = location.href;
        holder.setAttribute("aria-label", "Link to this selection");
        $("share").replaceWith(holder);
        holder.select();
      }
    } else if (b.id === "save") {
      const href = URL.createObjectURL(
        new Blob([JSON.stringify(selection, null, 2) + "\n"], {
          type: "application/json",
        }),
      );
      const exportLink = document.createElement("a");
      exportLink.href = href;
      exportLink.download = "verdict-" + s.view + ".json";
      exportLink.click();
      setTimeout(() => URL.revokeObjectURL(href), 3000);
      $("announce").textContent = "Saved selection with source hashes";
    }
  });
  window.addEventListener("popstate", () => {
    if (location.hash !== "#main") {
      s = read();
      update();
    }
  });
  update();
})();
