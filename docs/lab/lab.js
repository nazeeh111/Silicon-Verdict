/* The URL is the complete selection. Only fields drawn from the signed study menus enter the DOM. */
"use strict";
(() => {
  const data = window.SV_TRIALS,
    calc = window.SV_LAB;
  const q = (s) => document.querySelector(s),
    all = (s) => Array.from(document.querySelectorAll(s));
  const repo = "https://github.com/nazeeh111/Silicon-Verdict/tree/main/";
  const studies = {
    cost: [
      "What did the choice cost?",
      "Trace a two-map decision from synthesis to two routed bus orientations.",
      "benchmark/gain",
    ],
    layout: [
      "Does a placement swap change the winner?",
      "Inspect the same arithmetic on two independently routed layouts. Each method occupies two lanes.",
      "asic/mixed",
    ],
    ties: [
      "What did the tie conceal?",
      "Trace the decision through two assignments, three timing corners and two pairs of neighboring copies.",
      "asic/orders",
    ],
    loads: [
      "Which wires gained capacitance?",
      "Compare the original wiring to a diagnostic metal-fill copy. Each view uses one routed assignment.",
      "manufacturing/loading",
    ],
    word: [
      "Did the whole byte arrive?",
      "Step through a coupled 124-register simulation. The expected output in every target lane is 28.",
      "characterization/words",
    ],
  };
  const show = {
    signed: "Signed",
    split: "Split",
    corrected: "Corrected",
    conventional: "Conventional",
    analytic: "Analytic",
    prior: "Uncorrected",
    learned: "Learned",
    shared: "Shared",
    direct: "Direct",
    digits: "Digits",
    binary: "Binary",
    joint: "Joint",
    prefix: "Prefix",
    wallace: "Wallace",
    skew: "Skew",
    oracle: "All nine maps",
    anchor: "Split first",
    adaptive: "Adaptive",
  };
  const fams = { product: "Multiplier", filter: "Filter" },
    corners = { tt: "Typical", ff: "Fast", ss: "Slow" };
  const assignments = { mixed: "Primary", swapped: "Swapped" };
  const cohorts = {
    future: "32 unseen tasks",
    initial: "88 tasks · original",
    repeat: "88 tasks · recovery",
    ...(data.extension ? { extension: "88 more · Split test" } : {}),
  };
  const format = (v, n = 3) =>
    v == null
      ? "—"
      : v.toLocaleString("en-US", {
          minimumFractionDigits: n,
          maximumFractionDigits: n,
        });
  const ps = (t) => format(t == null ? null : t / 1000),
    delta = (v, n = 3) =>
      v == null ? "—" : (v > 0 ? "+" : "") + format(v, n).replace("-", "−");
  const code = (value, bits) =>
    "0x" +
    value
      .toString(16)
      .toUpperCase()
      .padStart(bits < 256 ? 2 : 4, "0");
  const expr = (t) => t.slice(1).replace("x", "A + ") + "B";
  const opts = (rows, render = (x) => x) =>
    Object.fromEntries(rows.map((x) => [x, render(x)]));
  const handle = (n) => (Object.hasOwn(studies, n) ? n : "cost");
  let view,
    fields,
    selection,
    filters,
    record,
    flat,
    project,
    link,
    announcement;
  function control(key, name, values, preferred, step = false) {
    const current = Object.hasOwn(values, selection.get(key))
      ? selection.get(key)
      : String(preferred);
    if (!Object.hasOwn(values, current)) throw Error("unknown menu " + key);
    fields.set(key, current);
    const items = Object.entries(values)
      .map(
        ([v, s]) =>
          `<option value="${v}"${current === v ? " selected" : ""}>${s}</option>`,
      )
      .join("");
    const button = (move, title, glyph) =>
      `<button type="button" aria-label="${title} ${name.toLowerCase()}" data-change="${move}" data-target="${key}">${glyph}</button>`;
    filters.push(
      `<div class="field"><label for="${key}">${name}</label><div class="seg">${step ? button(-1, "Previous", "‹") : ""}<select id="${key}">${items}</select>${step ? button(1, "Next", "›") : ""}</div></div>`,
    );
    return current;
  }
  function block(top, html, prefix = "") {
    return `<section class="panelLab"><div class="heading"><h2>${top}</h2>${prefix}</div>${html}</section>`;
  }
  const caption = (text) => `<p class="cap">${text}</p>`;
  const textline = (name, value) =>
    `<div class="detail"><span>${name}</span><b>${value}</b></div>`;
  const note = (heading, body) =>
    `<div class="textnote"><h3>${heading}</h3><p>${body}</p></div>`;
  const wide = (left, right) =>
    `<div class="columnsLab"><div>${left}</div><div>${right}</div></div>`;
  const metric = (value, text, tone = "") =>
    `<div class="metric ${tone}"><strong>${value}</strong><span>${text}</span></div>`;
  const tag = (value, tone = "") =>
    `<span class="tagLab ${tone}">${value}</span>`;
  const facts = (...r) => `<div class="numbers">${r.join("")}</div>`;
  function grid(head, rows, desc) {
    return `<div class="scrollLab" role="region" tabindex="0" aria-label="${desc}"><table><thead><tr>${head.map((s) => `<th scope="col">${s}</th>`).join("")}</tr></thead><tbody>${rows.map((row) => `<tr>${row.map((s, i) => (i === 0 ? `<th scope="row">${s}</th>` : `<td>${s}</td>`)).join("")}</tr>`).join("")}</tbody></table></div>`;
  }
  function scale(values) {
    const actual = values.filter(Number.isFinite),
      span = Math.max(1, Math.max(...actual) - Math.min(...actual));
    const step = Math.max(10000, Math.ceil(span / 4 / 50000) * 50000);
    const lo = Math.floor((Math.min(...actual) - 0.05 * span) / step) * step;
    const hi = Math.max(
      lo + step,
      Math.ceil((Math.max(...actual) + 0.05 * span) / step) * step,
    );
    return { lo, hi, x: (v) => (100 * (v - lo)) / (hi - lo) };
  }
  function track(values, axis, labels, kind = "ideal") {
    const [x, y] = values.map((v) => (v == null ? null : axis.x(v)));
    const title = labels
      .map((t, i) => t + " " + ps(values[i]) + " ps")
      .join(", ");
    const segment =
      x !== null && y !== null
        ? `<i class="segment" style="left:${Math.min(x, y)}%;width:${Math.abs(x - y)}%"></i>`
        : "";
    return `<div class="track ${kind}" role="img" aria-label="${title}" title="${title}">${segment}${x === null ? "" : `<i class="dot a" style="left:${x}%"></i>`}${y === null ? "" : `<i class="dot b" style="left:${y}%"></i>`}</div>`;
  }
  const ruler = (axis) =>
    `<div class="ruler">${[0, 0.5, 1].map((f) => `<span>${format((axis.lo + (axis.hi - axis.lo) * f) / 1000, 0)}</span>`).join("")}</div>`;
  function legend(a, b) {
    return `<div class="keys"><span><i class="dot a"></i>${a}</span><span><i class="dot b"></i>${b}</span></div>`;
  }
  function cost() {
    const set = control("set", "Study", cohorts, "future");
    project =
      set === "future"
        ? "benchmark/gain"
        : set === "extension"
          ? "benchmark/split"
          : "benchmark/budget";
    const group = calc.costData(data, set);
    const choices = opts(
      [...Object.keys(group[0].policies), "oracle", "signed"],
      (k) => (k === "signed" ? "Signed only" : show[k]),
    );
    const a = control(
      "policy",
      "Policy",
      choices,
      set === "future"
        ? "corrected"
        : set === "extension"
          ? "split"
          : "learned",
    );
    const b = control(
      "reference",
      "Compare with",
      choices,
      set === "extension"
        ? "learned"
        : set === "future"
          ? "analytic"
          : "conventional",
    );
    const result = calc.costs(data, set, a, b);
    const adverse =
      [...result.all]
        .filter((t) => t.change !== null)
        .sort((l, r) => r.change - l.change)[0] || result.all[0];
    const task = control(
      "task",
      "Function",
      opts(group.map((t) => t.task).sort(), expr),
      set === "initial" ? "k33x49" : adverse.task,
      true,
    );
    const row = result.all.find((t) => t.task === task);
    const units = row.best === null ? "Withheld" : delta(row.change) + " pp";
    const ranking = Object.entries(row.options).sort(
      (x, y) => (x[1].period ?? Infinity) - (y[1].period ?? Infinity),
    );
    const axis = scale(ranking.flatMap(([, v]) => [v.ideal, v.period]));
    const flags = ranking.filter((x) => x[1].flags > 0).length;
    const plot =
      `<div class="mapping">${legend("Ideal wires", "After routing")}<div class="costline top"><span>Program</span>${ruler(axis)}<span>Routed, ps</span></div>` +
      ranking
        .map(([label, t]) => {
          const current = [row.a, row.b].filter((x) => x.selected === label);
          const state = current.length ? " chosen" : "";
          const badge =
            current.length === 2
              ? "A·B"
              : current[0] === row.a
                ? "A"
                : current.length
                  ? "B"
                  : "";
          return `<div class="costline${state}"><span>${show[label]}${badge ? `<em>${badge}</em>` : ""}</span>${track([t.ideal, t.period], axis, ["Ideal", "Routed"])}<b>${t.period === null ? "Missing" : ps(t.period)}</b></div>`;
        })
        .join("") +
      "</div>";
    const decision = (opt, name) =>
      `<div class="pick"><div><b>${name} · ${choices[opt.policy]}</b><small>${opt.via.length === 9 ? "Lowest ideal of nine" : opt.via.map((k) => show[k]).join(" + ")}</small></div><div><strong>${show[opt.selected]}</strong><small>${ps(opt.period)} ps</small></div></div>`;
    const numbers = facts(
      metric(format(result.a) + "%", "A · mean regret"),
      metric(format(result.b) + "%", "B · mean regret"),
      metric(
        delta(result.change) + " pp",
        "A minus B",
        result.change > 0 ? "loss" : result.change < 0 ? "win" : "",
      ),
      metric(result.ready + " / " + result.all.length, "Complete tasks"),
    );
    const missing = group.length !== result.ready;
    const chart = block(
      expr(task) + " mod 256",
      plot +
        caption(
          "Shorter periods are better. The plotted cost is the slower of the two placements. A and B label the deployed choices.",
        ),
      tag("9 programs"),
    );
    const loss =
      row.a.period === null || row.b.period === null
        ? null
        : row.a.period - row.b.period;
    const side =
      block(
        "Selected sources",
        decision(row.a, "A") +
          decision(row.b, "B") +
          `<div class="diff ${loss > 0 ? "loss" : loss < 0 ? "win" : ""}"><strong>${units}</strong><span>${loss === null ? "Missing period" : loss === 0 ? "Same routed cost" : ps(Math.abs(loss)) + " ps " + (loss > 0 ? "longer" : "shorter") + " for A"}</span></div>` +
          caption(
            row.best === null
              ? "The timeout makes the nine-way minimum unavailable. The two candidate periods above remain observable."
              : "The smallest observed period is " +
                  ps(row.best) +
                  " ps. Regret is the excess over that minimum as a percentage of it. Differences are in percentage points (pp).",
          ),
      ) +
      block(
        "Across the cohort",
        textline(
          "A lower · tied · higher",
          Object.values(result.counts).join(" · "),
        ) +
          textline(
            "Different chosen RTL",
            result.changed + " / " + result.all.length,
          ) +
          caption(
            missing
              ? "Only complete cases enter the displayed means. The original 88-task result is withheld."
              : "These costs describe this cohort and timing model. They do not establish chip speed.",
          ),
      );
    const entries = ranking.map(([key, r]) => [
      show[key],
      ps(r.ideal),
      ps(r.left),
      ps(r.right),
      r.flags,
      r.ticks,
      format(r.fpga, 0),
    ]);
    const series = [...result.all].sort(
      (l, r) => (l.change ?? -Infinity) - (r.change ?? -Infinity),
    );
    const max = Math.max(0.1, ...series.map((v) => Math.abs(v.change ?? 0)));
    const strip = `<div class="strip">${series.map((t) => `<button type="button" data-select="task" data-value="${t.task}" aria-pressed="${t.task === task}" aria-label="${expr(t.task)} · ${t.change === null ? "withheld" : delta(t.change) + " points"}" title="${expr(t.task)} / ${t.change === null ? "withheld" : delta(t.change) + " pp"}" class="${t.change === null ? "lost" : ""}"><i class="${t.change > 0 ? "high" : t.change < 0 ? "low" : "same"}" style="height:${Math.max(2, (43 * Math.abs(t.change ?? 0)) / max)}%"></i></button>`).join("")}</div>`;
    const range = block(
      "Regret difference by task",
      strip +
        caption(
          "Select a task to inspect it. Green falls below zero when A has lower regret. Orange rises above when B does. The outlined column is selected.",
        ),
      tag("A − B · points"),
    );
    const detail = block(
      "Timing and electrical checks",
      grid(
        [
          "Program",
          "Ideal, ps",
          "Left, ps",
          "Right, ps",
          "Flags",
          "Logic ticks",
          "FPGA, ps",
        ],
        entries,
        "All mapping estimates",
      ) +
        caption(
          flags +
            " of 9 have ideal electrical flags. The last two columns are simulation and FPGA estimates, outside the routed ASIC comparison. Ties can include equivalent RTL or identical mappings.",
        ),
    );
    const disclosure =
      set === "future"
        ? "The 32 previously unseen tasks were frozen before EDA. Corrected versus Analytic was the primary comparison. Other pairs are descriptive."
        : set === "extension"
          ? "These 88 filters exclude the earlier 32. Split adds one mapping to Signed. Learned uses the earlier proposal, with a fixed fallback when it matches Signed. Adaptive maps Split first and learns the second choice from the 32 earlier filters. All nine maps is the most expensive reference."
          : set === "initial"
            ? "The original run timed out for Digits on the right orientation of 33A + 49B. No full-cohort claim is available."
            : "The supplementary run changes only the missing Digits route for 33A + 49B. The original timeout remains in the other view.";
    const accounting = block(
      "Where did the loss come from?",
      grid(
        [
          "Rule",
          "Best offered, ps",
          "Chosen, ps",
          "Shortlist loss",
          "Selection loss",
          "Total",
        ],
        [
          [row.a, "A"],
          [row.b, "B"],
        ].map(([v, name]) => [
          name + " · " + choices[v.policy],
          ps(v.available),
          ps(v.period),
          format(v.menu) + " pp",
          format(v.choice) + " pp",
          format(v.regret) + "%",
        ]),
        "Regret from the options available to the policy and from the choice within those options",
      ) +
        caption(
          "The first loss compares the best routed option in the shortlist with the best of all nine. The second compares the deployed option with the best offered. Both use the same nine-way minimum as the denominator. These are descriptive calculations after routing.",
        ) +
        (set === "extension" && (a === "learned" || b === "learned")
          ? caption(
              row.options.learned.rtl === row.options.signed.rtl
                ? "For this task Learned repeated the Signed source. The registered fallback supplied Joint. This happened on 41 of 88 tasks."
                : "For this task Learned supplied a distinct source. This happened on 47 of 88 tasks.",
            )
          : ""),
      tag(expr(task)),
    );
    record = row;
    flat = result.all.map((t) => ({
      task: t.task,
      policy_A: a,
      policy_B: b,
      selected_A: t.a.selected,
      selected_B: t.b.selected,
      A_fs: t.a.period,
      B_fs: t.b.period,
      best_fs: t.best,
      shortlist_A_pp: t.a.menu,
      selection_A_pp: t.a.choice,
      shortlist_B_pp: t.b.menu,
      selection_B_pp: t.b.choice,
      A_pct: t.a.regret,
      B_pct: t.b.regret,
      delta_pp: t.change,
    }));
    announcement = expr(task) + " · " + units;
    return (
      numbers +
      wide(chart, side) +
      range +
      (row.best === null ? "" : accounting) +
      detail +
      note("Study boundary", disclosure)
    );
  }

  function floorplans(views, highlight) {
    const styles = [...calc.methods.product, ...calc.methods.filter, "common"];
    const names = styles.map((k) => show[k] || "Control & shared");
    const legend = data.placement.mixed.palette
      .map(
        (color, i) =>
          `<span><i style="background:${color}"></i>${names[i]}</span>`,
      )
      .join("");
    const details = calc.focusWindows(data.placement, views, highlight);
    const zoomed = Object.keys(details).length > 0;
    const maps = views
      .map((t) => {
        const p = data.placement[t.layout];
        const { lit, selected, active, paths, supported } = calc.footprints(
          p,
          t,
          highlight,
        );
        const [width, height] = p.extent;
        const buckets = p.palette.map(() => ["", "", ""]);
        for (let i = 0; i < p.cells.length; i++) {
          const [x, y, w, method, lane] = p.cells[i];
          const slot = lit.has(i) ? 2 : selected.includes(lane) ? 1 : 0;
          buckets[method][slot] += `M${x} ${y}h${w}v${p.row}h-${w}Z`;
        }
        const regions = [0, 1, 2]
          .flatMap((layer) =>
            buckets.map((d, k) =>
              d[layer]
                ? `<path d="${d[layer]}" fill="${p.palette[k]}" stroke="${layer === 2 ? "#07172d" : "#ffffff"}" stroke-width="${layer === 2 ? 650 : 230}" opacity="${[0.21, paths ? 0.48 : 1, 1][layer]}"><title>${names[k]}</title></path>`
                : "",
            ),
          )
          .join("");
        const markers = active
          .map((n) => {
            if (!n) return "";
            const [x, y, w] = p.cells[n[0]];
            const [u, v, g] = p.cells[n.at(-1)];
            const cx = x + w / 2,
              cy = y + p.row / 2,
              dx = u + g / 2,
              dy = v + p.row / 2;
            return `<g stroke="#07172d" stroke-width="890" fill="white"><rect x="${dx - 2490}" y="${dy - 2490}" width="4980" height="4980"/><circle cx="${cx}" cy="${cy}" r="1350" fill="#07172d" stroke="white" stroke-width="480"/></g>`;
          })
          .join("");
        const title = assignments[t.layout];
        const detail = paths
          ? selected.length === 1
            ? supported
              ? `Resolved · ${lit.size} cells`
              : "Unresolved path"
            : `${supported} of ${selected.length} paths · ${lit.size} cells`
          : `${lit.size} cells in ${selected.length} ${selected.length === 1 ? "lane" : "lanes"}`;
        const spot = details[t.layout];
        const outline = spot
          ? `<rect class="scopeLab" x="${spot[0]}" y="${spot[1]}" width="${spot[2]}" height="${spot[3]}"/>`
          : "";
        const inset = spot
          ? `<div class="insetLab"><small>Detail · ${spot[2] / 1000} µm across</small><svg role="img" aria-label="${title} path enlarged" viewBox="${spot.join(" ")}"><use href="#cells-${t.layout}"/></svg></div>`
          : zoomed
            ? `<div class="insetLab"><small>Detail unavailable</small><div class="blankZoom">No resolved path</div></div>`
            : "";
        return `<figure><figcaption><b>${title}</b><small>${detail}</small></figcaption><svg role="img" aria-label="${title}. ${detail}" viewBox="0 0 ${width} ${height}"><g id="cells-${t.layout}" transform="translate(0 ${height}) scale(1 -1)">${regions}${markers}</g>${outline}</svg>${inset}</figure>`;
      })
      .join("");
    return block(
      "Placed cells",
      `<div class="mapLegend">${legend}</div><div class="mapGrid">${maps}</div>` +
        caption(
          views[0].case === "worst"
            ? "Color shows the selected logic cones. Switch to a transition or a draw to highlight its resolved paths."
            : "Outlines trace cells on resolved paths. A dot marks the launching register and a square marks capture. They can coincide. Unresolved paths have no outline.",
        ) +
        caption(
          "Both full maps span 202.08 × 313.74 µm, with the origin at lower left. The maps omit wires, fillers and decoupling cells. " +
            (zoomed
              ? "Dashed frames mark the detail views. Both details use the same scale."
              : "Choose a copy to isolate the same method in both layouts."),
        ),
      tag("DEF · original"),
    );
  }

  function placement() {
    const family = control("family", "Function", fams, "product");
    const key = control(
      "case",
      "Endpoint",
      {
        worst: "Worst endpoint",
        target: "Selected transition",
        ...opts(
          Array.from({ length: 8 }, (_, i) => "draw" + i),
          (s) => "Draw " + (Number(s.slice(4)) + 1),
        ),
      },
      "worst",
      true,
    );
    const corner = control("corner", "Timing corner", corners, "tt");
    const { group, views, complete, stable } = calc.layout(
      data,
      family,
      key,
      corner,
    );
    const [one, two] = views;
    const [a, b] = calc.methods[family].map((x) => show[x]);
    const highlight = control(
      "highlight",
      "Highlight",
      {
        all: "All four lanes",
        0: a + " 1",
        1: a + " 2",
        2: b + " 1",
        3: b + " 2",
      },
      "all",
    );
    const axis = scale(views.flatMap((x) => x.periods));
    const numbers = facts(
      ...views.map((x) =>
        metric(
          show[x.winner] || "Open",
          assignments[x.layout] + " · lower period",
        ),
      ),
      metric(complete + " / 6", "Resolved cases"),
      metric(
        complete < 6 ? "Open" : stable ? "Yes" : "No",
        "Same winner in all six",
      ),
    );
    const drawing = views
      .map((t) => {
        const map = t.lanes
          .map((lane, i) => ({
            lane,
            period: t.periods[i],
            kind: i < 2 ? a : b,
            n: (i % 2) + 1,
          }))
          .sort((u, v) => u.lane - v.lane);
        const cells = map
          .map(
            (obj) =>
              `<div class="lane ${obj.kind === a ? "first" : "second"}"><small>Lane ${obj.lane}</small><b>${obj.kind}</b><span>${ps(obj.period)}</span></div>`,
          )
          .join("");
        return `<div class="banks"><div class="slot"><b>${assignments[t.layout]}</b><span>${t.status === "complete" ? delta(t.delta / 1000) + " ps" : "Unresolved lane"}</span></div><div class="lanes">${cells}</div></div>`;
      })
      .join("");
    const plot = block(
      "Assignment by lane",
      drawing +
        caption(
          "Logical lane order. Each register shows its required period in ps. The two outer and inner assignments exchange places. This diagram does not depict physical coordinates.",
        ),
      tag(corners[corner]),
    );
    const pairs = views
      .map(
        (t) =>
          `<div class="pairtimes"><h3>${assignments[t.layout]}</h3>${[0, 1].map((i) => `<div class="timelines"><span>Pair ${i + 1}</span>${track([t.periods[i], t.periods[i + 2]], axis, [a, b])}</div>`).join("")}</div>`,
      )
      .join("");
    const trace = block(
      "Copy by copy",
      legend(a, b) +
        pairs +
        `<div class="timelines"><span>ps</span>${ruler(axis)}</div>` +
        caption(
          "Each segment compares the two local copies. The headline compares the slower copy of each method.",
        ),
    );
    const details = block(
      a + " minus " + b,
      views
        .map((t) =>
          textline(
            assignments[t.layout],
            t.delta == null ? "Unresolved" : delta(t.delta / 1000) + " ps",
          ),
        )
        .join("") +
        caption(
          "Negative favors " +
            a +
            ". Positive favors " +
            b +
            ". A missing period leaves this comparison open.",
        ) +
        textline("Prior choice", show[one.forecast] || "No forecast") +
        textline("Primary cost", ps(one.cost) + " ps") +
        textline("Swapped cost", ps(two.cost) + " ps"),
    );
    const context =
      key === "worst"
        ? note(
            "A different question",
            "The worst endpoint can include a path that a particular input never exercises. Select the targeted transition to compare a common one-bit launch.",
          )
        : block(
            "Stimulus",
            textline("Launch bit", one.launch) +
              textline("Target bit", one.target) +
              `<div class="stateflow">${one.states.map((v) => `<code>${code(v, family === "product" ? 65536 : 256)}</code>`).join(" <span>→</span> ")}</div>` +
              caption(
                "The three states are preload, launch and expected capture. A command can be logically valid even if no single matching timing path is resolved.",
              ),
          );
    const whole = block(
      "Across corners",
      grid(
        [
          "Assignment",
          "Corner",
          "Δ, ps",
          "Lower cost",
          "Control, ps",
          "Gap to control, ps",
        ],
        group.map((x) => [
          assignments[x.layout],
          corners[x.corner],
          x.delta == null ? "—" : delta(x.delta / 1000),
          show[x.winner] || "Open",
          ps(x.control),
          x.delta == null ? "—" : ps(Math.min(...x.periods) - x.control),
        ]),
        "Timing comparison across library points",
      ) +
        caption(
          "Each row compares one of two layouts using the same library corner. The gap is the smallest required period minus the control ceiling. The timing screen requires a margin strictly above 50 ps.",
        ),
    );
    record = {
      family,
      case: key,
      corner,
      views,
      cells: views.map((t) => {
        const plate = data.placement[t.layout];
        const selected = calc.footprints(plate, t, highlight);
        return {
          layout: t.layout,
          def_sha256: plate.def,
          lanes: selected.selected,
          cells_nm: Array.from(selected.lit, (index) => ({
            index,
            box: plate.cells[index],
          })),
          height_nm: plate.row,
          paths: selected.paths ? selected.active : null,
        };
      }),
    };
    flat = group.map(({ lanes, states, periods, ...r }) => ({
      ...r,
      lanes: lanes.join(" "),
      states: states.join(" "),
      first_0_fs: periods[0],
      first_1_fs: periods[1],
      second_0_fs: periods[2],
      second_1_fs: periods[3],
    }));
    announcement =
      assignments[one.layout] +
      " " +
      (one.winner || "unresolved") +
      ", " +
      assignments[two.layout] +
      " " +
      (two.winner || "unresolved");
    return (
      numbers +
      wide(plot + trace, details + context) +
      floorplans(views, highlight) +
      whole +
      note(
        "Scope",
        "The registered test had two method pairs on each assignment. Three of the four endpoint and transition predictions retained both expected signs under the slower-copy rule. Geometry and setup estimates precede final integration.",
      )
    );
  }
  function controlTies() {
    const kind = control(
      "sample",
      "Sample",
      { random: "Random", stress: "Disagreement" },
      "random",
    );
    const family = control(
      "family",
      "Function",
      kind === "random" ? { all: "Both", ...fams } : { filter: "Filter" },
      kind === "random" ? "all" : "filter",
    );
    const method = control(
      "estimator",
      "Estimator",
      { midpoint: "Midpoint", corrected: "Fitted", interval: "Interval" },
      "midpoint",
    );
    const once = control(
      "repeat",
      "Repeated paths",
      { all: "Keep all", once: "First only" },
      "all",
    );
    const s = calc.ties(data, kind, family, method, once === "once");
    const first = s.all.find((x) => x.changed) || s.all[0];
    const id = control(
      "command",
      "Command",
      opts(s.all.map((x) => x.id)),
      first.id,
      true,
    );
    const item = s.all.find((x) => x.id === id),
      f = item.forecast;
    const [a, b] = calc.methods[item.family].map((x) => show[x]);
    const numbers = facts(
      metric(s.n, "Commands"),
      metric(s.uniform, "Uniform orders"),
      metric(s.changed, "Choice changes"),
      metric(
        s.wrong[0] + " → " + s.wrong[1],
        "Opposite choices · original → lead",
      ),
    );
    const limit = Math.max(...item.diffs.map(Math.abs), 1000);
    const panel = item.diffs.map((t, i) => {
      const corner = ["Fast", "Typical", "Slow"][Math.floor(i / 2) % 3];
      return `<div class="signedrow ${i % 2 === 0 ? "beginpair" : ""}"><span>${i % 2 ? "" : corner}</span><span>${i % 2 ? "2" : "1"}</span><div class="axisLab"><i class="${t >= 0 ? "leftward" : "rightward"}" style="width:${(Math.abs(t) * 49) / limit}%"></i></div><b>${delta(-t / 1000)}</b></div>`;
    });
    const plot = block(
      "Twelve local comparisons",
      `<div class="endpoints"><b>← ${a} leads</b><b>${b} leads →</b></div>` +
        ["Primary", "Swapped"]
          .map(
            (p, i) =>
              `<div class="signedrow sectionhead"><strong>${p}</strong><span>Pair</span><span></span><span>Δ, ps</span></div>` +
              panel.slice(6 * i, 6 * i + 6).join(""),
          )
          .join("") +
        caption(
          "Δ is " +
            a +
            " minus " +
            b +
            ". Uniform requires the same strict sign in all twelve comparisons. A bar on each side means one method cannot win everywhere.",
        ),
      tag(item.uniform == null ? "Mixed directions" : "Uniform"),
    );
    const choose = block(
      "Before and after clipping",
      grid(
        ["Method", "Lead, ps", "Clipped, ps"],
        [a, b].map((m, i) => [
          m,
          ps(f.leads[i]),
          ps(Math.min(f.leads[i], f.headroom)),
        ]),
        "Lead versus control-clipped score",
      ) +
        textline("Predicted clearance", ps(f.headroom) + " ps") +
        textline("Clipped choice", show[item.original.label]) +
        textline("Use raw lead", show[item.raw.label]) +
        textline("Qualification", f.score > 50000 ? "Pass" : "Withheld") +
        caption(
          "Clip each lead to the common clearance. On a tie the original rule favors " +
            a +
            ". The new rule uses the larger lead while keeping the same screening threshold.",
        ),
      tag(f.tie ? "Tie" : "Strict"),
    );
    const cost = block(
      "Mean local penalty",
      textline(
        "This case",
        ps(item.original.cost) + " → " + ps(item.raw.cost) + " ps",
      ) +
        textline(
          "All selected cases",
          ps(s.average[0]) + " → " + ps(s.average[1]) + " ps",
        ) +
        textline("Scores above 50 ps", s.qualified + " / " + s.n) +
        textline("Ties after clipping", s.ties + " / " + s.n) +
        caption(
          "Cost is excess over the faster method within each local comparison, averaged over placements and corners. Only uniform orders can count as opposite choices.",
        ),
    );
    const schedule = grid(
      ["Assignment", "Corner", "Pair", a + " (ps)", b + " (ps)"],
      item.times.map(([u, v], i) => [
        i < 6 ? "Primary" : "Swapped",
        ["Fast", "Typical", "Slow"][Math.floor(i / 2) % 3],
        1 + (i % 2),
        ps(u),
        ps(v),
      ]),
      "Local required periods",
    );
    announcement = id + " · " + item.original.label + " to " + item.raw.label;
    record = item;
    flat = s.all.map((x) => ({
      id: x.id,
      estimator: method,
      uniform: x.uniform === null ? "mixed" : calc.methods[x.family][x.uniform],
      tie: x.forecast.tie,
      original: x.original.label,
      lead: x.raw.label,
      original_penalty_fs: x.original.cost,
      lead_penalty_fs: x.raw.cost,
      changed: x.changed,
      score_fs: x.forecast.score,
      script_set: x.signature,
    }));
    return (
      numbers +
      wide(plot, choose + cost) +
      block(
        "Source periods · " + id,
        schedule +
          caption(
            "Preload, launch and expected state are " +
              item.states.join(" → ") +
              ". The observed bit for this command is " +
              item.bit +
              ".",
          ),
      ) +
      note(
        "Sampling",
        "The random group includes the first 128 eligible commands per family. The separate stress search reached 32 filter disagreements. No multiplier disagreement occurred within its 1,024 supported attempts. Repeated path sets share evidence.",
      )
    );
  }
  const capName = { cut: "Cut", grounded: "Grounded", floating: "Floating" };
  const capGroups = {
    target_data: "Target data",
    draws_data: "Reference data",
    target_clocks: "Target clocks",
    draws_clocks: "Reference clocks",
  };
  const changeAtto = (y) => {
    const v = y / 1e6;
    if (!v) return "0";
    return Math.abs(v) < 0.001
      ? (v < 0 ? "−" : "+") + Math.abs(v).toExponential(2).replace("e-", "e−")
      : delta(v, 3);
  };
  function charges() {
    const layout = control("layout", "Assignment", assignments, "mixed"),
      pop = control("population", "Paths", capGroups, "target_data"),
      other = control(
        "boundary",
        "Compare floating to",
        { cut: "Cut", grounded: "Grounded" },
        "cut",
      ),
      s = calc.loading(data, layout, pop, other),
      n = s.values.length;
    const preferred =
      s.values.find((r) => r.opposite) ??
      s.values.find((r) => r.tieChange) ??
      s.values.reduce((a, b) =>
        Math.abs(a.delta) > Math.abs(b.delta) ? a : b,
      );
    const wire = control(
      "wire",
      "Selected wire",
      opts(s.values.map((x) => x.net)),
      preferred.net,
      true,
    );
    const hit = s.values.find((x) => x.net === wire);
    const change = [0, 1]
      .map((k) => hit.filler[k] - hit.bare[k])
      .concat(hit.delta);
    const maximum = Math.max(1, ...change.map(Math.abs));
    const factsBar = facts(
      metric(n, "Distinct wires"),
      metric(s.lower, "Lower with fill"),
      metric(s.higher, "Higher with fill"),
      metric(s.equal, "Exactly unchanged"),
    );
    const bars = Object.values(capName)
      .map((label, i) => {
        const x = change[i],
          span = (48 * Math.abs(x)) / maximum;
        return `<div class="capbar"><span>${label}</span><div class="zeroCap" aria-hidden="true"><i style="width:${span}%;left:${x < 0 ? 50 - span : 50}%" class="${x < 0 ? "fall" : "rise"}"></i></div><b>${changeAtto(x)}</b></div>`;
      })
      .join("");
    const msg = hit.opposite
      ? "Opposite signs"
      : hit.tieChange
        ? "Only one method ties"
        : "Same direction";
    const subject = block(
      "Fill minus bare · " + wire,
      `<div class="capLegend"><span>← Lower</span><span>Higher →</span></div>` +
        bars +
        caption(
          "Change in attofarads (aF) for the selected wire. All three bars share a zero and scale. Each wire has its own scale.",
        ) +
        grid(
          ["Model", "Bare, fF", "With fill, fF", "Change, aF"],
          Object.values(capName).map((name, i) => [
            name,
            format(hit.bare[i] / 1e9, 6),
            format(hit.filler[i] / 1e9, 6),
            changeAtto(change[i]),
          ]),
          "Printed network capacitance at the selected terminal",
        ) +
        caption(
          "The difference uses the unrounded values. One femtofarad (fF) equals 1,000 aF.",
        ),
      tag(msg),
    );
    const detail =
      block(
        "Boundary check",
        textline("Comparison", capName[other] + " vs floating") +
          textline("Strict sign changes", s.opposite + " / " + n) +
          textline("Ties broken or created", s.tieChange + " / " + n) +
          textline("Originally uncertain", s.open + " / " + n) +
          textline("Excluded paths", s.missing.length) +
          caption(
            "Cut omits edges to capacitor-only nodes. Grounded holds these nodes at zero. Floating solves for zero net charge on each one.",
          ),
      ) +
      note(
        hit.original === "open"
          ? "The numerical interval touched zero"
          : "Exact comparison",
        (hit.original === "open"
          ? "The initial calculation could not resolve a sign. "
          : "") +
          (hit.delta === 0
            ? "Exact elimination gives a tie."
            : "Exact elimination gives a " +
              (hit.delta < 0 ? "decrease." : "increase.")) +
          " This is arithmetic on the printed extraction. The physical accuracy is unknown.",
      );
    const range = Math.max(
      1,
      ...s.values.flatMap((x) => [Math.abs(x.delta), Math.abs(x.contrast)]),
    );
    const strips = s.values
      .map((r, k) => {
        const y = (val) => 112 - (94 * val) / range;
        const x = 12 + (776 * (k + 0.5)) / n,
          t = 776 / n;
        return `<g data-select="wire" data-value="${r.net}"><title>${r.net} · Floating ${changeAtto(r.delta)} aF · ${capName[other]} ${changeAtto(r.contrast)} aF</title><rect fill="transparent" x="${x - t / 2}" y="0" width="${t}" height="224"/><line x1="${x}" x2="${x}" y1="${y(r.contrast)}" y2="${y(r.delta)}" stroke="#8195ad" stroke-width="1.5"/><circle fill="#a84b12" cx="${x}" cy="${y(r.contrast)}" r="${Math.min(5, Math.max(1.3, t * 0.27))}"/><circle fill="#1757b4" cx="${x}" cy="${y(r.delta)}" r="${Math.min(4, Math.max(1, t * 0.18))}"/></g>`;
      })
      .join("");
    const current = 12 + (776 * (s.values.indexOf(hit) + 0.5)) / n;
    const plot = block(
      "Every wire in the selection",
      `<div class="capkey"><span>Floating</span><span>${capName[other]}</span><b>${wire}</b></div><div class="capfield"><div><span>${changeAtto(range)}</span><span>0 aF</span><span>${changeAtto(-range)}</span></div><svg class="capChart" viewBox="0 0 800 224" preserveAspectRatio="none" role="img" aria-label="${n} wires by increasing floating change. ${s.opposite} opposite signs. Select any wire using the list above."><rect width="800" height="224" rx="4" fill="#f6f8fb"/><path d="M0 112H800" stroke="#a2afc0" stroke-width="1.5"/>${strips}<line x1="${current}" x2="${current}" y1="1" y2="222" stroke="#152638" stroke-width="2" stroke-dasharray="5 4" pointer-events="none"/><circle cx="${current}" cy="${112 - (94 * hit.delta) / range}" r="7" fill="#fff" stroke="#1757b4" stroke-width="3" pointer-events="none"/></svg></div>` +
        caption(
          "Wires run from the largest decrease to the largest increase under floating. The dashed line tracks the selected wire. Choose a mark or step through the wire list. Coincident marks overlap.",
        ) +
        (s.missing.length
          ? caption(
              "Missing reference paths • " +
                s.missing
                  .map(([test, lane]) => test + " lane " + lane)
                  .join(", ") +
                ".",
            )
          : ""),
      tag(capGroups[pop]),
    );
    flat = s.values.map((x) => ({
      layout,
      population: pop,
      wire: x.net,
      boundary: other,
      bare_floating_ff: x.bare[2] / 1e9,
      fill_floating_ff: x.filler[2] / 1e9,
      floating_change_af: x.delta / 1e6,
      alternative_change_af: x.contrast / 1e6,
      opposite: x.opposite,
      tie_change: x.tieChange,
      original: x.original,
      lower_af: x.window[0] / 1e6,
      upper_af: x.window[1] / 1e6,
    }));
    record = {
      ...hit,
      layout,
      population: pop,
      units: "1e-24 F",
      boundary: other,
      order: ["cut", "grounded", "floating"],
      missing: s.missing,
    };
    announcement =
      wire +
      " · " +
      msg +
      " · Floating " +
      changeAtto(hit.delta) +
      " attofarads";
    return (
      factsBar +
      wide(subject, detail) +
      plot +
      note(
        "Scope",
        "The data and clock wires are shared across multiple tests. Each wire counts once per selection. The comparison holds all other device terminals fixed. It does not predict delay, power or chip performance.",
      )
    );
  }

  const sites = { four: "Original", exchange4: "Exchanged" };
  const words = { short: "A = 61", original: "A = 205", full: "A = 77" };
  const times = { a: "1,250 ps", b: "1,532 ps", c: "1,782 ps", d: "5,000 ps" };
  const openRun = (id) =>
    `<a class="lineage" href="https://github.com/nazeeh111/Silicon-Verdict/actions/runs/${id}">${id} ↗</a>`;
  const numberKnown = ([n, k]) => (k ? n + " / " + k : "—");
  const navItem = (field, id, text, current) =>
    `<button type="button" class="levelLink" data-select="${field}" data-value="${id}" aria-pressed="${id === current}">${text}</button>`;

  function captured() {
    const study = control(
      "study",
      "Experiment",
      {
        bank: "Two-tile corner sweep",
        single: "One-tile bit forecast",
        width: "Pulse width",
        rail: "Modeled energy",
      },
      "bank",
    );
    return { bank, single: singleTile, width: widthView, rail: railView }[
      study
    ]();
  }

  function singleTile() {
    project = "characterization/aliases";
    q("#headline").textContent = "Can a correct bit hide a wrong byte?";
    q("#question").textContent =
      "Trace eight register lanes through one direct-drive simulation. The prediction calls for four correct and four incorrect bit values.";
    const site = control("site", "Layout", sites, "four");
    const trial = control("trial", "Held input", words, "original");
    const level = control("level", "Separation", times, "b", true);
    const focus = control(
      "focus",
      "Highlight",
      { byte: "Full byte", bit: "Bit 3" },
      "byte",
    );
    const row = calc.probes(data, site, trial, level);
    const all = data.pulses.conditions[level];
    const atTest = level === "b";
    const shown = numberKnown(focus === "bit" ? row.bit : row.bytes);
    const stats = facts(
      metric(
        atTest ? numberKnown(row.matches) : "Control",
        "Bit forecasts matched",
      ),
      metric(numberKnown(row.bit), "Correct bit 3"),
      metric(numberKnown(row.bytes), "Correct bytes"),
      metric(row.goal, "Target byte"),
    );
    const head = `<div class="registerLab headLab"><span>Lane</span><div class="bits">${[7, 6, 5, 4, 3, 2, 1, 0].map((k) => `<span class="${k === 3 ? "probeCap" : ""}">${k}</span>`).join("")}</div><span>Byte</span></div>`;
    function stripe(l, reference) {
      const cells = Array.from({ length: 8 }, (_, k) => {
        const bit = 7 - k;
        const v =
          l.value !== null ? (l.value >> bit) & 1 : bit === 3 ? l.probe : null;
        const status = reference
          ? ""
          : !row.qualified || v === null
            ? "blank"
            : focus === "bit" && bit !== 3
              ? "dim"
              : v === ((row.goal >> bit) & 1)
                ? "pass"
                : "fail";
        return `<span class="${status} ${bit === 3 ? "probeBit" : ""}" title="Bit ${bit}">${v ?? "·"}</span>`;
      }).join("");
      const test = l.byte;
      return `<div class="registerLab ${reference ? "expected" : ""}"><div>${reference ? "<b>Expected</b>" : `<b>${show[l.method]}</b><small>Lane ${l.id}</small>`}</div><div class="bits">${cells}</div><b class="${reference || test == null ? "" : test ? "win" : "loss"}">${l.value ?? "—"}</b></div>`;
    }
    const registers = block(
      "Captured state",
      `<div class="oneBank">${head}${stripe({ value: row.goal }, true)}${row.lanes.map((l) => stripe(l, false)).join("")}</div>` +
        caption(
          "Green bits match the expected value. Orange bits differ. The framed column is bit 3. A dash withholds the byte. Where solver settings disagree, only the separate bit-3 reading is shown.",
        ),
      tag(
        row.qualified
          ? row.unknown.length
            ? "Partial read"
            : "Simulated"
          : "Excluded",
      ),
    );
    const overview = block(
      "Three inputs, same paths",
      `<div class="probeGrid" aria-label="Whole-byte verdict for each lane and input">
        <strong>Lane</strong>${Object.entries(words)
          .map(([k, v]) => navItem("trial", k, v, trial))
          .join("")}
        ${row.lanes
          .map(
            (l, index) =>
              `<span>${l.id} · ${show[l.method]}</span>` +
              Object.keys(words)
                .map((k) => {
                  const status =
                    data.pulses.aliases[site][k][level].lanes[index].byte;
                  return `<b class="${status === null ? "unknown" : status ? "ok" : "bad"} ${k === trial ? "selected" : ""}">${status === null ? "—" : status ? "Pass" : "Miss"}</b>`;
                })
                .join(""),
          )
          .join("")}
      </div>` +
        caption(
          "Select a column for the detailed bit pattern. The three inputs share all 16 selected bit paths across the two layouts. Other bits can follow different paths.",
        ),
      tag("Whole bytes"),
    );
    const excluded = !row.qualified
      ? note(
          "Excluded by the controls",
          "Both settings failed control bit " +
            row.veto.join(", ") +
            ". The display retains the raw arithmetic values in grey and omits this trial from the score.",
        )
      : row.unknown.length
        ? note(
            "Different solver readings",
            "State bit " +
              row.unknown.join(", ") +
              " disagreed between the two settings. The affected byte is unresolved. Bit 3 remains readable.",
          )
        : atTest
          ? note(
              "Predicting an error counts as a match",
              "Binary and Signed were expected to store bit 3 correctly. Direct and Skew were expected to miss. Across both layouts and all three inputs, 48 of 48 bit forecasts matched. Only 15 full bytes were correct.",
            )
          : note(
              "Diagnostic spacing",
              "The registered bit prediction applies only at 1,532 ps. The other three spacings check the controls and show how the outputs change.",
            );
    const details = block(
      "Trial record",
      textline(
        "Preload → launch → target",
        row.q + " → " + row.launch + " → " + row.goal,
      ) +
        textline("Bit 3 target", (row.goal >> 3) & 1) +
        textline("Qualified pairs", all.qualified + " of 6") +
        textline(
          "Correct bytes across cases",
          all.bytes_correct + " of " + all.bytes_known + " known",
        ) +
        textline("Archived run", openRun(row.run)),
    );
    announcement =
      sites[site] +
      " · " +
      words[trial] +
      " · " +
      times[level] +
      " · " +
      (row.qualified ? shown + " correct" : "excluded by controls");
    record = { layout: site, trial, level, ...row, population: all };
    flat = Object.entries(times).flatMap(([key]) =>
      Object.keys(words).flatMap((name) => {
        const point = calc.probes(data, site, name, key);
        return point.lanes.map((l) => ({
          layout: site,
          case: name,
          a: point.a,
          preload: point.q,
          period_ps: point.ps,
          qualified: point.qualified,
          lane: l.id,
          method: l.method,
          expected: point.goal,
          observed: l.value,
          forecast_bit3_correct: key === "b" ? l.forecast : null,
          bit3_correct: l.bit,
          byte_correct: l.byte,
          run: point.run,
        }));
      }),
    );
    return (
      stats +
      wide(registers + excluded, overview + details) +
      note(
        "Scope",
        "The source drives the project clock directly. This model has ideal supplies and no carrier or package. Each observation uses two numerical settings. The lanes are copies on two related designs.",
      )
    );
  }
  function widthView() {
    project = "characterization/width";
    q("#headline").textContent = "Does pulse width change the answer?";
    q("#question").textContent =
      "Compare two source waveforms at the same requested spacing. The paths include a historical carrier, pad and two-tile core.";
    const ref = data.pulses.width;
    const solver = control(
      "solver",
      "Solver setting",
      { probe: "Original", refined: "Refined" },
      "probe",
    );
    const rows = calc.spacings(data, solver);
    const selection = control(
      "spacing",
      "External spacing",
      opts(
        rows.map((r) => r.period),
        (n) => format(n, 0) + " ps",
      ),
      1575,
      true,
    );
    const point = rows.find((r) => r.period === Number(selection));
    const stats = facts(
      metric(ps(point.fixed.pin_fs) + " ps", "Pin spacing · fixed"),
      metric(ps(point.half.pin_fs) + " ps", "Pin spacing · half"),
      metric(delta(point.delta / 1000) + " ps", "Fixed minus half"),
      metric(
        point.shared
          ? "Shared"
          : point.fixed.bytes.join(" ") === point.half.bytes.join(" ")
            ? "Same"
            : "Different",
        "Stored bytes",
      ),
    );
    function trace(title, value, color) {
      const [a, g, b] = value.clocks_fs;
      const x = (t) => 10 + 480 * (t / 3120000);
      const poly = (times, base) =>
        `M${x(0)} ${base}v-23 H${x(times[0])} V${base} H${x(times[1])} v-23 H${x(times[2])} V${base} H498`;
      const span = point.period * 1000,
        width = value.high_ps * 1000,
        arrival = a + g;
      const marks = [0, 1, 2, 3]
        .map(
          (n) =>
            `<path d="M${x(n * 1e6)} 6 V108" stroke="#d0dce6" stroke-dasharray="3,3"/><text x="${x(n * 1e6)}" y="125" text-anchor="${n ? "middle" : "start"}">${n} ns</text>`,
        )
        .join("");
      return `<div class="tracePair"><h3>${title}<span>${value.high_ps} ps high</span></h3>
        <svg viewBox="0 0 510 132" role="img" aria-label="${title}. External pair ${point.period} picoseconds. Delivered separation ${ps(value.pin_fs)} picoseconds.">${marks}
        <rect y="2" height="105" x="${x(Math.min(span, arrival))}" width="${Math.abs(x(span) - x(arrival))}" fill="#ffe5bf"/>
        <path d="${poly([width, span, span + width], 39)}" fill="none" stroke="#52677e" stroke-width="2.1"/>
        <path d="${poly([a, arrival, arrival + b], 94)}" fill="none" stroke="${color}" stroke-width="2.6"/>
        </svg>
        <div class="traceFacts"><span>High 1 <b>${ps(a)}</b></span><span>Low <b>${ps(g)}</b></span><span>High 2 <b>${ps(b)}</b></span></div>
        </div>`;
    }
    const graph = block(
      "Rising edges aligned",
      `<div class="pulseKey"><span>Source</span><span>Clock pin</span><span>Shift</span></div>` +
        trace("Fixed", point.fixed, "#046c65") +
        trace("Half", point.half, "#046c65") +
        caption(
          "Each trace starts at its own first rising midpoint. Connecting lines depict pulse widths in ps. They omit absolute pad latency, slew and voltage shape. Rounded durations can differ by 1 fs.",
        ),
      tag("Typical corner"),
    );
    const laneNames = ["Binary", "Skew", "Skew", "Binary"];
    const bytes = block(
      "Second-edge bytes",
      grid(
        ["Lane", "Fixed", "Half"],
        laneNames.map((method, i) => {
          const cell = (x) =>
            `<b class="${x === 28 ? "win" : "loss"}">${x}</b>`;
          return [
            i + 10 + " · " + method,
            cell(point.fixed.bytes[i]),
            cell(point.half.bytes[i]),
          ];
        }),
        "Stored byte at both source widths",
      ) +
        caption(
          "The target is 28. A stored 12 has the right two low bits. Each entry requires agreement between two solver settings.",
        ) +
        textline("Fixed width", openRun(point.fixed.run)) +
        (point.shared
          ? caption(
              "At 1,700 ps both policies use the same 850 ps pulse. The check reuses one earlier waveform.",
            )
          : textline("Half width", openRun(point.half.run))),
    );
    const noteGrid = block(
      "Full-byte boundaries",
      textline("Binary bracket", "1,575 – 1,640 ps") +
        textline("Skew bracket", "1,760 – 1,825 ps") +
        textline("After ±25 ps per boundary", ref.residual_ps + " ps") +
        caption(
          "Assuming monotone full-byte pass thresholds leaves an open interval from 1,665 to 1,735 ps. This does not predict the value of a wrong byte between samples.",
        ),
    );
    flat = rows.flatMap((r) =>
      ["fixed", "half"].map((k) => ({
        solver,
        policy: k,
        requested_ps: r.period,
        input_high_ps: r[k].high_ps,
        pin_fs: r[k].pin_fs,
        pin_high1_fs: r[k].clocks_fs[0],
        pin_low_fs: r[k].clocks_fs[1],
        pin_high2_fs: r[k].clocks_fs[2],
        ...Object.fromEntries(r[k].bytes.map((v, i) => ["lane" + (i + 10), v])),
        wrong_bank_bits: r[k].wrong,
        run: r[k].run,
        shared: r.shared,
      })),
    );
    const table = block(
      "Matched spacings",
      grid(
        [
          "Source, ps",
          "Fixed at pin, ps",
          "Half at pin, ps",
          "Shift, ps",
          "Fixed · 10–13",
          "Half · 10–13",
        ],
        rows.map((r) => [
          navItem("spacing", String(r.period), format(r.period, 0), selection),
          ps(r.fixed.pin_fs),
          ps(r.half.pin_fs),
          delta(r.delta / 1000),
          r.fixed.bytes.join(" · "),
          r.half.bytes.join(" · "),
        ]),
        "Matched width results",
      ) +
        caption(
          "The maximum absolute shift across both numerical settings is " +
            ps(ref.max_abs_pin_change_fs) +
            " ps. Both separate 5 ns guards passed. Neither guard enters the brackets.",
        ),
    );
    record = { ...point, solver, comparison: ref };
    announcement =
      point.period +
      " ps · delivered difference " +
      delta(point.delta / 1000) +
      " ps";
    return stats + wide(graph, bytes + noteGrid) + table;
  }

  function railView() {
    project = "characterization/aliases";
    q("#headline").textContent = "What changes when a program is enabled?";
    q("#question").textContent =
      "Integrate the shared model rail over 8.25 ns. Compare both assignments on A = 61 with two edges separated by 5,000 ps.";
    const solver = control(
      "solver",
      "Maximum step",
      { base: "8 ps", fine: "4 ps" },
      "base",
    );
    const amount = control(
      "amount",
      "Quantity",
      { delta: "Enabled minus idle", total: "Total rail" },
      "delta",
    );
    const paired = amount === "delta";
    const rows = calc.integrals(data, solver);
    const value = (r) => (paired ? r.paired_aJ : r.absolute_aJ);
    const candidates = rows.filter(
      (r) => r.mask !== "idle" && r.mask !== "all",
    );
    const max = Math.ceil(Math.max(...candidates.map(value)) / 1e6);
    const name = (k) =>
      ({ idle: "Clocked idle", all: "All four" })[k] ?? show[k];
    const shown = (x, n = 3) => (x == null ? "—" : format(x / 1e6, n));
    const lookup = (site, mask) =>
      rows.find((r) => r.layout === site && r.mask === mask);
    const diff = (site) =>
      lookup(site, "direct").paired_aJ - lookup(site, "signed").paired_aJ;
    const graph = block(
      "Two copies enabled",
      `<div class="powerLegend"><span>Original</span><span>Exchanged</span></div>` +
        ["direct", "signed", "binary", "skew"]
          .map(
            (key) =>
              `<div class="powerPair"><strong>${show[key]}</strong>${Object.keys(
                sites,
              )
                .map((k) => {
                  const v = value(lookup(k, key));
                  return `<div class="powerBar ${k}"><span style="width:${(100 * v) / (max * 1e6)}%"></span><b>${shown(v)} pJ</b></div>`;
                })
                .join("")}</div>`,
          )
          .join("") +
        caption(
          "All bars start at zero. The selected program is a pair of lanes. The model includes the clock and monitors. It excludes pads, external readout and input drivers.",
        ),
      tag(paired ? "Change from idle" : "Absolute rail"),
    );
    const factsBlock = facts(
      ...Object.keys(sites).flatMap((k) => [
        metric(
          shown(lookup(k, "idle").absolute_aJ) + " pJ",
          sites[k] + " idle",
        ),
        metric(
          shown(lookup(k, "all").absolute_aJ) + " pJ",
          sites[k] + " all enabled",
        ),
      ]),
    );
    const explanation =
      block(
        "Direct minus Signed",
        Object.keys(sites)
          .map((k) => textline(sites[k], delta(diff(k) / 1e6) + " pJ"))
          .join("") +
          caption(
            "The difference changes sign across the two placements. There is no fixed energy order between these programs on this input.",
          ),
      ) +
      note(
        "One simulated supply",
        "These are rail integrals from two numerical resolutions on the same circuit. The difference from idle includes shared switching. It cannot identify an isolated lane cost or physical energy per operation.",
      );
    const table = block(
      "Rail integrals",
      grid(
        ["Layout", "Mask", "Total, pJ", "Idle, pJ", "Difference, pJ"],
        rows.map((r) => [
          sites[r.layout],
          name(r.mask),
          shown(r.absolute_aJ, 6),
          shown(r.idle_aJ, 6),
          shown(r.paired_aJ, 6),
        ]),
        "Absolute and paired simulated rail integrals",
      ) +
        caption(
          "The machine table uses attojoules. Displayed digits preserve the recorded differences. They do not describe measurement precision.",
        ),
    );
    record = { selected: rows, raw: data.pulses.rail };
    flat = rows;
    announcement =
      "Modeled rail integral · " +
      (solver === "base" ? 8 : 4) +
      " ps maximum step";
    return factsBlock + wide(graph, explanation) + table;
  }

  function bank() {
    const corner = control("corner", "Timing corner", corners, "tt");
    const s = calc.bank(data, corner);
    const level = control(
      "level",
      "Input separation",
      Object.fromEntries(
        s.rows.map((r) => [r.key, r.label + " · " + r.ps + " ps"]),
      ),
      "short",
      true,
    );
    const item = s.rows.find((r) => r.key === level);
    const test = control(
      "test",
      "Readout",
      { word: "Whole byte", low: "Bits 1 and 0" },
      "word",
    );
    const signals = [10, 11, 12, 13].map((k) => calc.groupRead(item, k));
    const complete = signals.every((r) => r.value !== null);
    const total = complete ? signals.filter((r) => r[test]).length : null;
    const numbers = facts(
      metric(item.ps + " ps", "External request"),
      metric(
        item.pin == null ? "—" : ps(item.pin) + " ps",
        "At project clock pin",
      ),
      metric(total === null ? "—" : total + " / 4", "Passing lanes"),
      metric(item.errors ?? "—", "Wrong bits in bank"),
    );
    function bits(value) {
      return `<div class="bits">${Array.from({ length: 8 }, (_, i) => {
        const bit = 7 - i,
          y = value === null ? null : (value >> bit) & 1;
        return `<span class="${test === "low" && bit > 1 ? "dim" : y === null ? "blank" : y === ((28 >> bit) & 1) ? "pass" : "fail"}" title="Bit ${bit}">${y ?? "·"}</span>`;
      }).join("")}</div>`;
    }
    const wave =
      `<div class="registerLab headLab"><span>Lane</span><div class="bits">${[7, 6, 5, 4, 3, 2, 1, 0].map((b) => `<span>${b}</span>`).join("")}</div><span>Byte</span></div>` +
      `<div class="registerLab expected"><strong>Expected</strong>${bits(28)}<strong>28</strong></div>` +
      signals
        .map(
          (r, i) =>
            `<div class="registerLab"><div><b>${[0, 3].includes(i) ? "Binary" : "Skew"}</b><small>Lane ${10 + i}</small></div>${bits(r.value)}<b class="${r.value === null ? "" : r[test] ? "win" : "loss"}">${r.value ?? "—"}</b></div>`,
        )
        .join("");
    const plot = block(
      "Second-edge readback",
      wave +
        caption(
          "Each square is a stored bit. Wrong bits are orange. The low-bit view dims the six positions it ignores. The decimal value always refers to the full byte.",
        ),
      tag(
        item.kind === "pending"
          ? "Pending"
          : item.flags.length
            ? "Withheld"
            : "Simulated",
      ),
    );
    const controls = block(
      "Test conditions",
      textline("Preload → launch → expected", "2 → 3 → 28") +
        textline("Held input A", "205") +
        textline("Registers", "124") +
        textline("Model corner", corners[corner]) +
        caption(
          "The source drives a historical pad and shared carrier into the extracted core. Reference bits and preparation clocks are checked separately.",
        ),
    );
    const explanation = !complete
      ? note(
          "No qualified outcome",
          item.flags.length
            ? "The point failed a registered check. Raw values remain in the downloadable case."
            : "This spacing was registered. No eligible response is included in this snapshot.",
        )
      : level === "short"
        ? note(
            "A correct bit can hide a wrong byte",
            "Both Skew copies have the correct two low bits at this spacing. Both eight-bit words are wrong. Switch the readout to see which bits were missed.",
          )
        : note(
            "Check the slower copy",
            "A method passes at a level only if both copies produce the complete byte. A single passing level does not establish a threshold.",
          );
    const describe = (r) => {
      const signals = [10, 11, 12, 13].map((n) => calc.groupRead(r, n));
      return {
        input_ps: r.ps,
        pin_fs: r.pin,
        kind: r.kind,
        level: r.key,
        binary_10: signals[0].value,
        skew_11: signals[1].value,
        skew_12: signals[2].value,
        binary_13: signals[3].value,
        bank_errors: r.errors,
        flags: r.flags.join(" "),
      };
    };
    flat = s.rows.map(describe);
    record = { ...item, comparison: s.summary, corner, signals };
    const menu = block(
      "Frozen spacing grid",
      grid(
        [
          "Case",
          "Input, ps",
          "Pin, ps",
          "Binary · 10",
          "Skew · 11",
          "Skew · 12",
          "Binary · 13",
        ],
        flat.map((x) => [
          `<button class="levelLink" type="button" data-select="level" data-value="${x.level}" aria-pressed="${x.level === level}">${x.level}</button>`,
          x.input_ps,
          ps(x.pin_fs),
          x.binary_10 ?? "—",
          x.skew_11 ?? "—",
          x.skew_12 ?? "—",
          x.binary_13 ?? "—",
        ]),
        "Full byte values at each registered external period",
      ) +
        caption(
          "The short probe and 5 ns guard are prior controls. Levels a through g use a new simulation at each of two numerical resolutions. An unavailable value is shown as a dash.",
        ),
    );
    announcement =
      corners[corner] +
      " · " +
      item.label +
      " · " +
      (complete ? total + " passes" : "no qualified data");
    return (
      numbers +
      wide(plot, controls + explanation) +
      menu +
      note(
        "Evidence",
        "These are simulated voltages from a coupled model of a historical carrier and a newer core. The bank omits package effects and supply motion. No production die, instrument or board was involved.",
      )
    );
  }

  function render(pos = null, focus = null) {
    selection = pos ?? new URLSearchParams(location.hash.slice(1));
    view = handle(selection.get("view"));
    fields = new URLSearchParams({ view });
    filters = [];
    project = studies[view][2];
    all("#views button").forEach((b) =>
      b.setAttribute("aria-pressed", String(b.value === view)),
    );
    q("#headline").textContent = studies[view][0];
    q("#question").textContent = studies[view][1];
    q("#results").innerHTML = {
      cost,
      layout: placement,
      ties: controlTies,
      word: captured,
      loads: charges,
    }[view]();
    q("#filters").innerHTML = filters.join("");
    q("#source").href = q("#papertrail").href = repo + project;
    q("#status").textContent = announcement;
    q("#manual").hidden = true;
    q("#copy").textContent = "Copy link";
    link = location.href.split("#")[0] + "#" + fields;
    if (pos && location.hash !== "#" + fields)
      history.pushState(null, "", link);
    if (focus) q("#" + focus)?.focus({ preventScroll: true });
  }
  q("#views").addEventListener("click", (e) => {
    const button = e.target.closest("button");
    if (button) render(new URLSearchParams({ view: button.value }));
  });
  function pick(name, value) {
    const next = new URLSearchParams(fields);
    next.set(name, value);
    if (["sample", "family", "estimator", "repeat"].includes(name))
      next.delete("command");
    if (view === "loads" && name !== "wire") next.delete("wire");
    if (name === "study") {
      render(new URLSearchParams({ view, study: value }), "study");
      return;
    }
    if (name === "set") {
      next.delete("policy");
      next.delete("reference");
      next.delete("task");
    }
    render(next, name);
  }
  q("#filters").addEventListener("change", (e) => {
    if (e.target.matches("select")) pick(e.target.id, e.target.value);
  });
  q("#filters").addEventListener("click", (e) => {
    const b = e.target.closest("[data-target]");
    if (!b) return;
    const sel = q("#" + b.dataset.target);
    const { selectedIndex: i, length: n } = sel;
    pick(sel.id, sel.options[(i + n + Number(b.dataset.change)) % n].value);
    q(`[data-target="${sel.id}"][data-change="${b.dataset.change}"]`)?.focus({
      preventScroll: true,
    });
  });
  q("#results").addEventListener("click", (e) => {
    const b = e.target.closest("[data-select]");
    if (!b) return;
    pick(b.dataset.select, b.dataset.value);
    q("#filters").scrollIntoView({ block: "nearest" });
  });
  window.addEventListener("popstate", () => render());
  function download(text, name, mime) {
    const a = document.createElement("a"),
      url = URL.createObjectURL(new Blob([text], { type: mime }));
    a.href = url;
    a.download = "silicon-verdict-" + view + "-" + name;
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 5000);
  }
  q("#copy").addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(link);
      q("#copy").textContent = "Link copied";
      q("#status").textContent = "Link copied.";
    } catch {
      const field = q("#manual");
      field.hidden = false;
      field.value = link;
      field.focus();
      field.select();
      q("#status").textContent = "Select and copy the link.";
    }
  });
  q("#save").addEventListener("click", () => {
    download(
      JSON.stringify(
        {
          evidence: "pre_silicon",
          physical: false,
          approved: false,
          url: link,
          parameters: Object.fromEntries(fields),
          source_sha256: data.inputs,
          record,
        },
        null,
        2,
      ) + "\n",
      "case.json",
      "application/json",
    );
  });
  q("#table").addEventListener("click", () => {
    const keys = Object.keys(flat[0]);
    const escape = (v) => '"' + String(v ?? "").replaceAll('"', '""') + '"';
    const csv = [
      ["evidence", ...keys],
      ...flat.map((row) => ["pre_silicon", ...keys.map((k) => row[k])]),
    ]
      .map((row) => row.map(escape).join(","))
      .join("\r\n");
    download(csv + "\r\n", "table.csv", "text/csv;charset=utf-8");
  });
  render();
})();
