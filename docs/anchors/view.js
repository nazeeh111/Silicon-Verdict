/* Local, static sensitivity viewer. Render data as text, with no requests. */
(() => {
  "use strict";
  const study = globalThis.CalibrationRecords,
    model = globalThis.CalibrationModel;
  const id = (s) => document.getElementById(s);
  const svg = id("graph");
  const all = document.querySelectorAll("[data-x]");
  const label = (name, s) => {
    id(name).textContent = s;
  };
  const plain = (x, d = 3) => Math.abs(x).toFixed(d);
  const signed = (x, d = 3) => (x < 0 ? "−" : x > 0 ? "+" : "") + plain(x, d);
  const counts = (n) => n.toLocaleString("en-US");
  const code = (i) => String(i).padStart(2, "0");
  const side = (x) =>
    x > 0 ? "Fit wins" : x < 0 ? "Decision wins" : "Equal loss";
  const blank = () => document.createDocumentFragment();
  const width = () => Math.floor(svg.getBoundingClientRect().width);
  let selected = model.tick(0),
    record;
  let sheet = 0;
  const pageSize = 8;
  let projection, cursor, traces, lastCohort, lastScore;
  const switches = [];

  function node(name, attrs = {}, txt) {
    const el = document.createElementNS("http://www.w3.org/2000/svg", name);
    for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
    if (txt !== undefined) el.textContent = txt;
    return el;
  }
  function row(group, columns) {
    const el = document.createElement("tr");
    columns.forEach((v, index) => {
      const cell = document.createElement(index === 0 ? "th" : "td");
      if (index === 0) cell.scope = "row";
      if (v instanceof Node) cell.append(v);
      else cell.textContent = v;
      el.append(cell);
    });
    group.append(el);
  }
  function chart() {
    const w = width(),
      h = Math.floor(svg.getBoundingClientRect().height);
    if (!w || !h) return;
    if (record.omit !== lastCohort || record.scoring?.x !== lastScore) {
      traces = model.curves(record.omit, record.scoring);
      lastScore = record.scoring?.x;
      lastCohort = record.omit;
    }
    const group = blank();
    svg.setAttribute("viewBox", "0 0 " + w + " " + h);
    const l = w < 455 ? 42 : 51,
      r = w - 19,
      t = 17,
      bot = h - 28;
    const x = (v) => l + ((v + model.radius) / (model.radius * 2)) * (r - l);
    const scale = record.omit && record.included ? 1.7 : 1;
    const y = (v) => bot - ((v / scale + 184) / 868) * (bot - t);
    const line = (cls, x1, y1, x2, y2) =>
      node("line", { x1, y1, x2, y2, class: cls });
    const dot = (cls, p, r = 4) =>
      node("circle", { cx: x(p[0]), cy: y(p[1]), r, class: cls });
    const path = (cls, points) =>
      node("polyline", {
        class: cls,
        points: points.map(([a, b]) => x(a) + "," + y(b)).join(" "),
      });
    const tick = (x, y, text, anchor) =>
      node("text", { x, y, "text-anchor": anchor }, text);
    for (const label of scale === 1
      ? [-150, 0, 150, 300, 450, 600]
      : [-250, 0, 250, 500, 750, 1000]) {
      group.append(
        line(label ? "grid" : "zero", l, y(label), r, y(label)),
        tick(l - 9, y(label) + 4, String(label).replace("-", "−"), "end"),
      );
    }
    for (const p of [-2, -1, 0, 1, 2])
      group.append(
        tick(x(p * 1e9), h - 6, p === 0 ? "0" : signed(p / 10, 1), "middle"),
      );
    if (record.included) {
      for (const b of study.breaks) {
        const px = x(model.crossing(b.index).x);
        group.append(line("cut", px, t, px, bot));
      }
    }
    // The fixed trace can coincide with one full recalculated interval.
    // The dashed overlay keeps both visible there.
    if (record.included) {
      traces.fresh.forEach((points, i) => {
        group.append(path("updated", points));
        if (i > 0) group.append(dot("limit", points[0]));
        if (i < traces.fresh.length - 1)
          group.append(dot("tie", points.at(-1), 4.6));
      });
    } else group.append(path("updated", traces.fixed));
    group.append(path("published", traces.fixed));
    cursor = node("g", { id: "cursor" });
    group.append(cursor);
    svg.replaceChildren(group);
    projection = { l, r };
    projection.highlight = () => {
      const u = record.state.x;
      const here = x(u);
      const coincide = Math.abs(record.fixed - record.fresh) < 1e-7;
      cursor.replaceChildren(line("marker", here, t, here, bot));
      if (!coincide)
        cursor.append(
          node("rect", {
            class: "old",
            x: here - 5,
            y: y(record.fixed) - 5,
            width: 10,
            height: 10,
            rx: 1,
          }),
        );
      const mark = dot(
        "point" + (coincide ? " match" : ""),
        [u, record.fresh],
        5.5,
      );
      if (record.state.after && record.included)
        mark.setAttribute("style", "fill:white;stroke:var(--reissue)");
      cursor.append(mark);
      svg.setAttribute(
        "aria-label",
        "Current excess loss in parts per million. Original choices " +
          signed(record.fixed) +
          ". Recalculated " +
          signed(record.fresh) +
          ".",
      );
    };
    projection.highlight();
  }

  function paging() {
    const selected = id("group").value;
    const filtered = record.rows.filter(
      (r) =>
        selected === "all" ||
        (selected === "old"
          ? r.publishedA !== r.publishedB
          : r.decision !== r.fit),
    );
    const value = selected === "old" ? "initial" : "delta";
    filtered.sort((a, b) => Math.abs(b[value]) - Math.abs(a[value]));
    const n = filtered.length;
    const start = sheet * pageSize;
    const stop = Math.min(start + pageSize, n);
    const list = blank();
    for (const r of filtered.slice(start, stop))
      row(list, [
        [r.v, r.n, r.p].join(", ").replace("-", "−"),
        r.a + " / " + r.b,
        code(r.publishedA) + " / " + code(r.publishedB),
        code(r.decision) + " / " + code(r.fit),
        signed(r.initial),
        signed(r.delta),
      ]);
    for (const tr of list.children) {
      for (const [parent, child] of [
        [0, 1],
        [2, 4],
        [3, 5],
      ]) {
        const compact = document.createElement("span");
        compact.className = "compact-value";
        compact.textContent = tr.cells[child].textContent;
        tr.cells[parent].append(compact);
      }
    }
    id("rows").replaceChildren(list);
    id("scroll").hidden = n === 0;
    id("rowTools").hidden = !record.included;
    id("empty").hidden = n > 0;
    label(
      "empty",
      record.included
        ? "Both rules select the same device at all 204 settings."
        : "Omitting this device removes pair 07 / 09. The remaining choices agree everywhere.",
    );
    id("prev").disabled = sheet === 0;
    id("next").disabled = stop >= n;
    label("position", n ? start + 1 + "–" + stop + " of " + n : "0 rows");
    label(
      "rowCount",
      record.included
        ? "Pair 07 / 09 accounts for all " +
            record.issued +
            " original and " +
            record.differences +
            " recalculated disagreements. Rows are sorted by absolute contribution."
        : "No disagreement remains.",
    );
    id("download").disabled = !record.included;
  }

  function render(axes = false) {
    const omit = Number(id("omit").value);
    const linked = !id("split").checked;
    const score = linked ? null : model.tick(Number(id("score").value) * 1e6);
    id("scoreInput").hidden = linked;
    id("linkedGuide").hidden = !linked;
    id("separateGuide").hidden = linked;
    label("xname", linked ? "Signed gain" : "Calibration gain");
    label(
      "haxis",
      linked
        ? "Signed gain on pair 07 / 09 (%)"
        : "Calibration gain on pair 07 / 09 (%)",
    );
    if (!linked) {
      const summary = signed(score.x / 1e10, 4) + "%";
      label("scoreValue", summary);
      id("score").setAttribute("aria-valuetext", summary);
      for (const [control, x] of [
        ["noScore", 0],
        ["scoreBelow", 665],
        ["scoreAbove", 666],
      ]) {
        id(control).setAttribute("aria-pressed", score.x === x * 1e6);
      }
    }
    record = model.compare(selected, omit, true, score);
    const { x, key, after } = selected;
    id("gain").value = Math.round(x / 1e6);
    const readout =
      (key !== null ? "≈ " : "") + signed(x / 1e10, key !== null ? 8 : 4) + "%";
    label("indicator", readout);
    id("gain").setAttribute(
      "aria-valuetext",
      readout +
        (key === null
          ? ""
          : (after ? " just above threshold " : " at threshold ") + key),
    );
    for (const btn of all)
      btn.setAttribute(
        "aria-pressed",
        key === null && Number(btn.dataset.x) * 1e6 === x,
      );
    label("fixed", signed(record.fixed));
    label("fresh", signed(record.fresh));
    label("oldWinner", "ppm · " + side(record.fixed));
    label("newWinner", "ppm · " + side(record.fresh));
    label(
      "change",
      record.included
        ? "Over " +
            counts(record.denominator) +
            " comparisons, Decision changes " +
            record.movedA +
            " choices and Fit changes " +
            record.movedB +
            ". They now disagree " +
            record.differences +
            " times."
        : "Both rules agree in all " +
            counts(record.denominator) +
            " remaining comparisons. The only pair that could separate them is absent.",
    );
    for (const item of switches) {
      item.btn.disabled = !record.included;
      item.btn.setAttribute(
        "aria-pressed",
        item.index === key && item.after === after,
      );
      const ppm = model.compare(
        model.crossing(item.index, item.after),
        omit,
        false,
        score,
      ).fresh;
      item.btn.textContent = signed(ppm, 2);
      item.btn.setAttribute(
        "aria-label",
        "Index " +
          item.index +
          (item.after ? ", just above, " : ", at tie, ") +
          signed(ppm) +
          " ppm",
      );
    }
    label(
      "detail",
      !record.included
        ? "Include devices 07 and 09 to inspect the switches."
        : key === null
          ? "Choose any table value to see its excess loss in ppm."
          : (after ? "Right limit at index " : "Exact tie at index ") +
            key +
            " · " +
            record.differences +
            " disagreements · " +
            signed(record.fresh) +
            " ppm.",
    );
    sheet = 0;
    paging();
    if (axes || !projection) chart();
    else projection.highlight();
  }
  function choose(state) {
    selected = state;
    render();
  }
  for (const b of study.breaks) {
    const index = b.index;
    const controls = [false, true].map((after) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.id = "jump-" + index + (after ? "-above" : "-at");
      btn.addEventListener("click", () => choose(model.crossing(index, after)));
      switches.push({ btn, index, after });
      return btn;
    });
    row(id("switches"), [
      index,
      signed(model.crossing(index).x / 1e10, 6),
      ...controls,
    ]);
  }
  for (const [name, num, wrong, mean, max] of study.summary)
    row(id("policiesBody"), [
      name,
      num,
      wrong,
      plain(mean),
      max.toLocaleString("en-US", {
        maximumFractionDigits: 1,
        minimumFractionDigits: 1,
      }),
    ]);
  const guards = Array.from(document.querySelectorAll(".controlStudy input"));
  function updateControls() {
    const fixed = guards.filter((b) => b.checked).map((b) => Number(b.value));
    const { rows, lower, upper, nominal } = model.controls(fixed);
    const table = blank();
    const center = (pair) => signed((pair[0] + pair[1]) / 2e6);
    for (const r of rows) {
      row(table, [
        r.choose09.map((b) => (b ? "09" : "07")).join(" / "),
        center(r.nominal),
        center(r.lower),
        center(r.upper),
      ]);
      if (nominal.every((v, k) => r.choose09[k] === v))
        table.lastChild.className = "observed";
    }
    id("outcomes").replaceChildren(table);
    label(
      "certainty",
      lower < 0
        ? "Either rule can win"
        : lower === 0
          ? "Fit can tie but cannot lose"
          : "Fit wins for every allowed error",
    );
    label(
      "interval",
      rows.length +
        " possible " +
        (rows.length === 1 ? "pattern" : "patterns") +
        ". The full range is " +
        signed(lower / 1e6) +
        " to " +
        signed(upper / 1e6) +
        " ppm, rounded.",
    );
  }
  for (const input of guards) input.addEventListener("change", updateControls);
  updateControls();
  id("policies").hidden = false;
  id("gain").addEventListener("input", (e) =>
    choose(model.tick(Number(e.target.value) * 1e6)),
  );
  id("omit").addEventListener("change", () => render(true));
  id("split").addEventListener("change", () => render(true));
  id("score").addEventListener("input", () => render(true));
  for (const [control, x] of [
    ["noScore", 0],
    ["scoreBelow", 665],
    ["scoreAbove", 666],
  ]) {
    id(control).addEventListener("click", () => {
      id("score").value = x;
      render(true);
    });
  }
  id("group").addEventListener("change", () => {
    sheet = 0;
    paging();
  });
  for (const btn of all)
    btn.addEventListener("click", () =>
      choose(model.tick(Number(btn.dataset.x) * 1e6)),
    );
  svg.addEventListener("click", (e) => {
    const { l, r } = projection;
    const at = (e.clientX - svg.getBoundingClientRect().left - l) / (r - l);
    choose(
      model.tick(
        Math.min(2000, Math.max(-2000, Math.round(4000 * at - 2000))) * 1e6,
      ),
    );
  });
  id("prev").addEventListener("click", () => {
    sheet--;
    paging();
  });
  id("next").addEventListener("click", () => {
    sheet++;
    paging();
  });
  id("download").addEventListener("click", () => {
    const file = new Blob([model.csv(record)], {
      type: "text/csv;charset=utf-8",
    });
    const a = document.createElement("a");
    a.download = "strobel-darus-5866-v1-cc-by-4.0-07-09-perturbed.csv";
    a.href = URL.createObjectURL(file);
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  });
  id("experiment").hidden = false;
  render(true);
  id("fallback").hidden = true;
  new ResizeObserver(chart).observe(svg);
})();
