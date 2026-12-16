"use strict";
(() => {
  const data = window.SVPresentations;
  if (
    !data ||
    data.physical !== false ||
    data.approved !== false ||
    data.diagnostic_only !== true ||
    data.schema !== 1
  )
    return;
  const $ = (id) => document.getElementById(id),
    value = (id) => $(id).value;
  const m = data.methods,
    labels = m.map((n) => n[0].toUpperCase() + n.slice(1)),
    types = ["Original", "Names", "Order", "Both"],
    sides = ["Left", "Right"];
  const p = (x) => (x / 1000).toFixed(3),
    signed = (x) => (x > 0 ? "+" + p(x) : x < 0 ? "−" + p(-x) : "0.000");
  const element = (tag, text, cls = "") => {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  };
  const write = (id, t) => {
    $(id).textContent = t;
  };
  const fill = (id, items) =>
    $(id).replaceChildren(...items.map(([v, l]) => new Option(l, v)));
  const title = (t) =>
    t
      .slice(1)
      .split("x")
      .map((c, i) => c + ["A", "B"][i])
      .join(" + ");
  const table = (headings, caption) => {
    const el = element("table");
    if (caption) el.append(element("caption", caption));
    const tr = el.createTHead().insertRow();
    headings.forEach((s) => {
      let h = element("th", s);
      h.scope = "col";
      tr.append(h);
    });
    el.createTBody();
    return el;
  };
  const addRow = (tab, label) => {
    const row = tab.tBodies[0].insertRow(),
      h = element("th", label);
    h.scope = "row";
    row.append(h);
    return row;
  };
  function compute(t, c) {
    const pools = data.rows[t].views[c];
    const spans = m.map((_, i) => {
      const numbers = pools[i].flat();
      return [Math.min(...numbers), Math.max(...numbers)];
    });
    const best = Math.min(...spans.map((x) => x[1]));
    return { pools, spans, best };
  }
  const diff = (pools, a, b) =>
    pools[a].flat().map((x, i) => x - pools[b].flat()[i]);
  const reversal = (ds) => Math.min(...ds) < 0 && Math.max(...ds) > 0;
  function listFlips() {
    const cases = [];
    for (const t of data.groups[value("group")]) {
      const v = data.rows[t].views;
      if (!v) continue;
      const scores = v[value("corner")];
      for (let i = 0; i < 5; i++)
        for (let j = i + 1; j < 5; j++)
          if (reversal(diff(scores, i, j))) cases.push([t, i, j]);
    }
    return cases;
  }
  function drawRanges(q, calculated) {
    const { spans, pools, best } = calculated;
    const predicted = q.pick;
    const min = Math.floor(Math.min(...spans.map((x) => x[0])) / 10000) * 10000;
    const max = Math.max(
      min + 10000,
      Math.ceil(Math.max(...spans.map((x) => x[1])) / 10000) * 10000,
    );
    const at = (x) => (100 * (x - min)) / (max - min) + "%";
    const scale = element("div", undefined, "scale"),
      ticks = element("span");
    ticks.append(
      element("span", min / 1000 + " ps"),
      element("span", max / 1000 + " ps"),
    );
    scale.append(
      element("span", "Program"),
      ticks,
      element("span", "Longest (ps)"),
    );
    const area = $("ranges");
    area.replaceChildren(scale);
    for (let i = 0; i < m.length; i++) {
      const [lo, hi] = spans[i],
        row = element(
          "div",
          undefined,
          "series" +
            (i === predicted ? " predicted" : "") +
            (hi === best ? " best" : ""),
        );
      row.dataset.method = m[i];
      const words =
        labels[i] +
        ", " +
        p(lo) +
        " to " +
        p(hi) +
        " ps" +
        (i === predicted ? ", predicted" : "") +
        (hi === best ? ", smallest maximum" : "");
      row.setAttribute("role", "img");
      row.setAttribute("aria-label", words);
      row.title = words;
      const track = element("span", undefined, "track");
      track.style.setProperty("--start", at(lo));
      track.style.setProperty("--span", (100 * (hi - lo)) / (max - min) + "%");
      Array.from(pools[i].flat())
        .sort((a, b) => a - b)
        .forEach((x) => {
          const point = element("i");
          point.style.left = at(x);
          track.appendChild(point);
        });
      row.append(
        element("strong", labels[i]),
        track,
        element("span", p(hi), "number"),
      );
      area.append(row);
    }
    const winners = labels.filter((_, i) => spans[i][1] === best);
    const extra = spans[predicted][1] - best;
    const out = $("choice");
    out.replaceChildren(
      element("strong", "Both rules picked " + labels[predicted] + ". "),
    );
    out.append(
      extra === 0
        ? "That choice attains the smallest maximum period."
        : winners.join(" and ") +
            (winners.length > 1 ? " tie" : " leads") +
            " at " +
            p(best) +
            " ps. The predicted choice needs " +
            p(extra) +
            " ps more (" +
            ((100 * extra) / best).toFixed(2) +
            "%).",
    );
  }
  function pairView(pools) {
    const a = +value("first"),
      b = +value("second");
    const gaps = diff(pools, a, b);
    const extent = Math.max(50000, ...gaps.map(Math.abs));
    $("gaps").replaceChildren();
    write("leftwin", "← " + labels[a] + " faster");
    write("rightwin", labels[b] + " faster →");
    $("raw").replaceChildren();
    sides.forEach((side, h) => {
      const tab = table(["Change", labels[a], labels[b]], side + " edge · ps");
      types.forEach((type, j) => {
        const x = pools[a][h][j],
          y = pools[b][h][j],
          d = x - y;
        const row = element(
          "div",
          undefined,
          "difference" + (d > 0 ? " positive" : ""),
        );
        row.dataset.fs = d;
        const bar = element("span", undefined, "mark"),
          part = element("i");
        part.style.setProperty(
          "--a",
          50 + (Math.min(0, d) * 50) / extent + "%",
        );
        part.style.setProperty("--w", (Math.abs(d) * 50) / extent + "%");
        bar.append(part);
        row.append(
          element("span", side + " · " + type),
          bar,
          element("span", signed(d), "number"),
        );
        $("gaps").append(row);
        const tr = addRow(tab, type);
        tr.append(
          element("td", p(x), x < y ? "leads" : ""),
          element("td", p(y), y < x ? "leads" : ""),
        );
      });
      $("raw").append(tab);
    });
    const strong =
      Math.max(...gaps) < -50000 ? a : Math.min(...gaps) > 50000 ? b : -1;
    const line = reversal(gaps)
      ? "The ordering reverses."
      : gaps.every((d) => d === 0)
        ? "All eight comparisons tie."
        : gaps.includes(0)
          ? "At least one comparison ties."
          : "The same program leads throughout.";
    write(
      "result",
      labels[a] +
        " minus " +
        labels[b] +
        " in ps. " +
        line +
        " " +
        (strong < 0
          ? "A fixed lead is unproven at ±25 ps."
          : labels[strong] + " stays ahead at ±25 ps."),
    );
    const flips = listFlips();
    const next = flips.findIndex(
      (x) =>
        x[0] === value("task") &&
        x[1] === Math.min(a, b) &&
        x[2] === Math.max(a, b),
    );
    $("flip").disabled = !flips.length || (flips.length === 1 && next !== -1);
    write(
      "flip",
      !flips.length
        ? "No reversals in this group"
        : flips.length === 1 && next === 0
          ? "Only reversal in this group"
          : "Find the next reversal",
    );
  }
  function transfer(q) {
    const sets = [
      [
        "One program",
        [
          [0, 0],
          [0, 1],
          [0, 2],
          [0, 3],
        ],
      ],
      [
        "With Binary",
        [
          [0, 0],
          [1, 0],
          [2, 0],
          [3, 0],
        ],
      ],
      [
        "With Fold",
        [
          [0, 0],
          [1, 0],
          [2, 0],
          [4, 0],
        ],
      ],
    ];
    const tab = table(["Search", "Left pick", "Left (ps)", "Right (ps)"]);
    for (const [name, rows] of sets) {
      const pair = rows.reduce((x, y) =>
        q[y[0]][0][y[1]] < q[x[0]][0][x[1]] ? y : x,
      );
      const [r, j] = pair;
      const tr = addRow(tab, name),
        pick = element("td", labels[r]);
      pick.append(element("span", types[j]));
      tr.append(pick);
      for (const h of [0, 1]) {
        const v = q[0][h][0] - q[r][h][j];
        tr.append(
          element("td", signed(v), v === 0 ? "" : v > 0 ? "leads" : "deficit"),
        );
      }
    }
    $("search").replaceChildren(tab);
    write(
      "searchInfo",
      "One program uses four versions of Signed. The other searches use original netlists for Signed, Split, Direct and either Binary or Fold. " +
        (value("corner") === "tt"
          ? "This is the planned typical comparison."
          : "This diagnostic repeats selection at the chosen corner."),
    );
  }
  function groupReport() {
    const keys = data.groups[value("group")],
      corner = value("corner");
    let n = 0,
      flips = 0,
      loss = 0,
      hits = 0;
    for (const key of keys) {
      const r = data.rows[key];
      if (!r.views) continue;
      const { best, spans, pools } = compute(key, corner);
      n++;
      loss += ((spans[r.pick][1] - best) * 100) / best;
      if (spans[r.pick][1] === best) hits++;
      let found = false;
      for (let a = 0; a < 4; a++)
        for (let b = a + 1; b < 5; b++)
          if (reversal(diff(pools, a, b))) found = true;
      if (found) flips++;
    }
    const statement = n
      ? "Both rules attain the minimum on " +
        hits +
        " of " +
        n +
        " filters. Mean extra period is " +
        (loss / n).toFixed(3) +
        "%. At least one pair reverses on " +
        flips +
        " of " +
        n +
        " filters."
      : "No eligible filters.";
    write(
      "cohort",
      (n < keys.length ? "Full group withheld. Complete cases only. " : "") +
        statement,
    );
  }
  function render() {
    const id = value("task"),
      r = data.rows[id];
    $("missing").hidden = !!r.views;
    $("qualified").hidden = !r.views;
    if (!r.views) {
      write("reasons", r.issues.join(" · "));
    } else {
      const result = compute(id, value("corner"));
      drawRanges(r, result);
      pairView(result.pools);
      transfer(result.pools);
    }
    groupReport();
    const hash = [
      value("group"),
      id,
      value("corner"),
      value("first"),
      value("second"),
    ].join("/");
    if (location.hash !== "#" + hash)
      history.replaceState(null, "", "#" + hash);
  }
  function chooseTasks() {
    fill(
      "task",
      data.groups[value("group")].map((t) => [
        t,
        title(t) + (data.rows[t].views ? "" : " · withheld"),
      ]),
    );
  }
  function choosePair(which) {
    if (value("first") === value("second"))
      $(which === "first" ? "second" : "first").value = String(
        (+value(which) + 1) % 5,
      );
    render();
  }
  $("group").addEventListener("change", () => {
    chooseTasks();
    render();
  });
  for (const k of ["task", "corner"]) $(k).addEventListener("change", render);
  for (const k of ["first", "second"]) {
    fill(
      k,
      labels.map((l, i) => [String(i), l]),
    );
    $(k).addEventListener("change", () => choosePair(k));
  }
  $("flip").addEventListener("click", () => {
    const a = +value("first"),
      b = +value("second"),
      options = listFlips();
    if (!options.length) return;
    const i = options.findIndex(
      (z) =>
        z[0] === value("task") &&
        z[1] === Math.min(a, b) &&
        z[2] === Math.max(a, b),
    );
    const [t, x, y] = options[(i + 1) % options.length];
    $("task").value = t;
    $("first").value = x;
    $("second").value = y;
    render();
  });
  $("download").addEventListener("click", () => {
    const k = value("task"),
      item = data.rows[k];
    if (!item.views) return;
    const c = value("corner");
    const obj = {
      evidence_sha256: data.sha256,
      physical: false,
      approved: false,
      diagnostic_only: true,
      official: "withheld",
      group: value("group"),
      task: k,
      library: c,
      unit: "fs",
      shown: [m[+value("first")], m[+value("second")]],
      choice: m[item.pick],
      axes: [m, ["left", "right"], ["base", "names", "order", "both"]],
      period: item.views[c],
    };
    const url = URL.createObjectURL(
        new Blob([JSON.stringify(obj, null, 2) + "\n"], {
          type: "application/json",
        }),
      ),
      a = element("a");
    a.href = url;
    a.download = k + "-" + c + "-diagnostic.json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  });
  const [group, task, corner, first, second] = location.hash
    .slice(1)
    .split("/");
  if (["sample", "stress"].includes(group)) $("group").value = group;
  chooseTasks();
  if (data.groups[value("group")].includes(task)) $("task").value = task;
  if (["tt", "ss", "ff"].includes(corner)) $("corner").value = corner;
  $("first").value = /^[0-4]$/.test(first || "") ? first : "0";
  $("second").value = /^[0-4]$/.test(second || "") ? second : "1";
  choosePair("first");
  $("app").hidden = false;
  $("fallback").hidden = true;
})();
