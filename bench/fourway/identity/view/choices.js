"use strict";
(() => {
  const names = ["Direct", "Signed", "Binary", "Skew"];
  const short = ["D", "S", "B", "K"];
  const pref = [2, 3, 0, 1];
  const ensure = (q) => {
    if (!q) throw Error("Invalid label study");
  };
  const fmt = (x) => x.toLocaleString("en-US");
  const ps = (n) => (n / 1000).toFixed(3);
  const label = (x) => x.toString(16).toUpperCase();
  const initial = {
    family: "duplicated",
    menu: "any",
    budget: 4,
    off: 0,
    layout: "exchange4",
    corner: "ss",
    radius: 25000,
  };
  const key = (s) => s.family + "/" + s.menu;
  function state(doc, query) {
    const p = new URLSearchParams(query);
    const take = (k, set) => {
      const v = set.find((x) => String(x) === p.get(k));
      return v === undefined || p.getAll(k).length !== 1 ? initial[k] : v;
    };
    const family = take("family", ["duplicated", "released"]),
      menu = take("menu", ["any", "balanced", "issued"]);
    const budget = take(
      "budget",
      doc.curves[family + "/" + menu].rows.map((r) => r.seq.length),
    );
    const off = take(
      "off",
      Array.from({ length: 1 << budget }, (_, i) => i),
    );
    return {
      family,
      menu,
      budget,
      off,
      layout: take("layout", ["four", "exchange4"]),
      corner: take("corner", ["ff", "tt", "ss"]),
      radius: take("radius", [0, 25000]),
    };
  }
  const href = (s) => "?" + new URLSearchParams(s);
  function enumerate() {
    const counts = [2, 2, 2, 2],
      out = [],
      stack = [];
    function step() {
      if (stack.length === 8) {
        out.push(stack.slice());
        return;
      }
      for (let i = 0; i < 4; i++)
        if (counts[i]) {
          counts[i]--;
          stack.push(i);
          step();
          stack.pop();
          counts[i]++;
        }
    }
    step();
    ensure(out.length === 2520);
    return out;
  }
  const all = enumerate();
  function allowed(known, schedule, family, maps) {
    const words = names.map((_, bit) => schedule.map((m) => (m >> bit) & 1));
    const edge = words.map((x) =>
      words.map((y) => x.reduce((k, u, i) => k + (u !== y[i]), 0)),
    );
    const options = family === "duplicated" ? all : maps;
    return options.filter((a) => a.every((u, i) => edge[u][known[i]] <= 3));
  }
  function periods(t, mapping) {
    const a = [0, 0, 0, 0];
    for (let i = 0; i < 8; i++) a[mapping[i]] = Math.max(a[mapping[i]], t[i]);
    return a;
  }
  function evaluate(doc, s, masks) {
    const maps = [doc.vectors["four/tt"][0], doc.vectors["exchange4/tt"][0]];
    const feasible = maps.map((m) => allowed(m, masks, s.family, maps));
    let worst = 0,
      sum = 0;
    const rows = {};
    for (const [name, [labels, t]] of Object.entries(doc.vectors)) {
      const options = feasible[Number(name.startsWith("exchange4"))];
      ensure(options.length > 0);
      const values = [-Infinity, -Infinity, -Infinity, -Infinity],
        witness = [null, null, null, null];
      for (const alt of options) {
        const times = periods(t, alt);
        for (let i = 0; i < 4; i++) {
          let rival = Infinity;
          for (let j = 0; j < 4; j++)
            if (i !== j) rival = Math.min(rival, times[j]);
          if (times[i] - rival > values[i]) {
            values[i] = times[i] - rival;
            witness[i] = alt;
          }
        }
      }
      for (const r of [0, 25000]) {
        const loss = values.map((x) => Math.max(0, x + 2 * r));
        const price = Math.min(...loss),
          pick = pref.find((i) => loss[i] === price);
        const id = name + "/" + r;
        rows[id] = {
          price,
          loss,
          pick,
          labels,
          periods: periods(t, labels),
          adverse: price ? witness[pick] : labels,
          rivalPeriods: periods(t, price ? witness[pick] : labels),
          count: options.length,
        };
        sum += price;
        worst = Math.max(price, worst);
      }
    }
    return { worst, sum, rows };
  }
  function solve(doc, s) {
    ensure(
      doc.physical === false &&
        doc.decision === "HOLD" &&
        Number.isSafeInteger(s.off) &&
        s.off >= 0 &&
        s.off < 1 << s.budget,
    );
    const curve = doc.curves[key(s)],
      row = curve.rows[s.budget],
      allMasks = row.seq;
    const used = allMasks.filter((m, i) => !(s.off & (1 << i)));
    const table = evaluate(doc, s, used);
    const target = curve.rows[used.length].worst;
    ensure(table.worst >= target);
    if (!s.off) ensure(table.worst === row.worst && table.sum === row.sum);
    const local = table.rows[s.layout + "/" + s.corner + "/" + s.radius];
    ensure(local && local.price <= table.worst);
    return { table, curve, allMasks, used, local, target };
  }
  if (typeof module !== "undefined" && module.exports) {
    module.exports = {
      state,
      href,
      enumerate,
      allowed,
      solve,
      evaluate,
      initial,
    };
    return;
  }

  const $ = (id) => document.getElementById(id);
  const put = (id, v) => {
    $(id).textContent = v;
  };
  const doc = JSON.parse($("data").textContent);
  let s = state(doc, location.search),
    last;
  const palette = {
    ink: "#102b3e",
    muted: "#526974",
    teal: "#006d60",
    other: "#b5d7ce",
  };
  function chart() {
    const svg = $("chart"),
      group = $("series");
    if (!last) return;
    const width = Math.max(240, Math.round(svg.getBoundingClientRect().width));
    const mobile = width < 406,
      h = mobile ? 192 : 212;
    const y0 = h - 41,
      left = mobile ? 32 : 45,
      dx = (width - left - 5) / last.curve.rows.length;
    const y = (v) => y0 - ((y0 - 24) * v) / 900000;
    svg.setAttribute("viewBox", "0 0 " + width + " " + h);
    const make = (tag, props, text) => {
      const a = document.createElementNS("http://www.w3.org/2000/svg", tag);
      for (const [k, v] of Object.entries(props)) a.setAttribute(k, String(v));
      if (text !== undefined) a.textContent = text;
      group.append(a);
    };
    const line = (x1, y1, x2, y2, stroke, w) =>
      make("line", { x1, y1, x2, y2, stroke, "stroke-width": w });
    const text = (
      x,
      p,
      str,
      anchor = "middle",
      fill = palette.muted,
      size = 12,
      weight = 530,
    ) =>
      make(
        "text",
        {
          x,
          y: p,
          fill,
          "text-anchor": anchor,
          "font-size": size,
          "font-weight": weight,
        },
        str,
      );
    group.replaceChildren();
    for (let q = 0; q <= 900; q += 300) {
      line(left, y(q * 1000), width - 4, y(q * 1000), "#d3dfdc", 1);
      text(left - 5, y(q * 1000) + 4, q, "end");
    }
    text(left - 5, 10, "ps", "end", palette.ink, 12, 600);
    const rows = last.curve.rows;
    for (const [j, r] of rows.entries()) {
      const x = left + (j + 0.5) * dx,
        w = dx * 0.7,
        value = r.worst,
        z = y(value),
        selected = s.budget === j;
      const hue = selected ? palette.teal : palette.other;
      make("rect", {
        x: x - w / 2,
        y: value ? z : y0 - 3,
        width: w,
        height: Math.max(3, y0 - z),
        rx: 2,
        fill: hue,
      });
      if (value === 0)
        text(x, y0 - 7, "0", "middle", palette.teal, 12, selected ? 720 : 520);
      if (selected) {
        line(x - w / 2, y0 + 6, x + w / 2, y0 + 6, palette.teal, 2);
        if (value)
          text(
            x,
            z - 7,
            ps(value),
            x < 65 ? "start" : x > width - 60 ? "end" : "middle",
            palette.teal,
            mobile ? 11 : 13,
            730,
          );
      }
      text(
        x,
        y0 + 23,
        j,
        "middle",
        selected ? palette.teal : palette.muted,
        13,
        selected ? 720 : 500,
      );
    }
    text(
      (width + left) / 2,
      h - 1,
      "Diagnostic packets",
      "middle",
      palette.ink,
      12,
      650,
    );
    put(
      "graph-desc",
      rows.map((v, i) => i + " packets, " + ps(v.worst) + " ps").join(". "),
    );
  }
  function elem(name, txt, cls) {
    const item = document.createElement(name);
    if (txt !== undefined) item.textContent = txt;
    if (cls) item.className = cls;
    return item;
  }
  function showMasks() {
    const box = $("board"),
      table = elem("table"),
      thead = elem("thead"),
      tbody = elem("tbody"),
      tr = elem("tr");
    box.replaceChildren();
    $("restore").disabled = s.off === 0;
    put(
      "remainder",
      last.used.length + " of " + last.allMasks.length + " packets kept",
    );
    if (!s.budget) {
      box.append(elem("p", "Only the all-enabled reference remains."));
      return;
    }
    table.setAttribute("aria-label", "Enable masks by method");
    tr.append(elem("th", "Mask"));
    last.allMasks.forEach((mask, j) => {
      const removed = Boolean(s.off & (1 << j));
      const button = elem("button", label(mask));
      button.setAttribute(
        "aria-label",
        "Skip packet " + (j + 1) + ", mask " + label(mask),
      );
      button.setAttribute("aria-pressed", String(removed));
      button.id = "skip" + j;
      button.onclick = () => {
        s.off ^= 1 << j;
        render();
        $("skip" + j).focus({ preventScroll: true });
      };
      const cell = elem("th");
      cell.scope = "col";
      cell.append(button);
      tr.append(cell);
    });
    thead.append(tr);
    names.forEach((name, i) => {
      const row = elem("tr"),
        h = elem("th", name);
      h.scope = "row";
      row.append(h);
      last.allMasks.forEach((m, j) => {
        const removed = s.off & (1 << j),
          lit = (m >> i) & 1;
        const b = elem(
          "span",
          removed ? "–" : lit ? "1" : "0",
          removed ? "removed" : lit ? "lit" : "",
        );
        b.setAttribute(
          "aria-label",
          removed ? "Removed" : lit ? "Update" : "Hold",
        );
        const td = elem("td");
        td.append(b);
        row.append(td);
      });
      tbody.append(row);
    });
    table.append(thead, tbody);
    box.append(table);
  }
  function local() {
    const row = last.local;
    put(
      "left",
      fmt(row.count) + (row.count === 1 ? " possible map" : " possible maps"),
    );
    const pick = names[row.pick];
    put(
      "policy",
      pick +
        " minimizes the worst loss here at " +
        ps(row.price) +
        " ps. " +
        (row.price === 0
          ? "No other choice can beat it under the remaining assignments."
          : "A different labeling can still make it lose."),
    );
    const body = $("payoffs");
    body.replaceChildren();
    names.forEach((name, i) => {
      const tr = elem("tr", undefined, i === row.pick ? "rank" : ""),
        h = elem("th", name);
      h.scope = "row";
      tr.append(h, elem("td", ps(row.periods[i])));
      const td = elem("td"),
        bar = elem("div", undefined, "bar"),
        track = elem("span", undefined, "track"),
        fill = elem("span", undefined, "fill");
      fill.style.width = row.loss[i] / 9000 + "%";
      track.append(fill);
      bar.append(track, elem("b", ps(row.loss[i])));
      td.append(bar);
      tr.append(td);
      body.append(tr);
    });
    const head = $("wire");
    head.replaceChildren(elem("th", "Label"));
    for (let j = 6; j <= 13; j++) head.append(elem("th", j));
    const table = $("labels");
    table.replaceChildren();
    for (const [label, order] of [
      ["Filed", row.labels],
      ["Alternative", row.adverse],
    ]) {
      const tr = elem("tr");
      tr.append(elem("th", label));
      order.forEach((x, i) => {
        const diff = x !== row.labels[i];
        tr.append(
          elem("td", short[x] + (diff ? "*" : ""), diff ? "change" : ""),
        );
      });
      table.append(tr);
    }
    if (row.price) {
      const alt = row.rivalPeriods.map(
        (v, i) => v + (i === row.pick ? s.radius : -s.radius),
      );
      const winner = alt.indexOf(Math.min(...alt));
      put(
        "rival",
        "One way to reach the worst loss is to shift " +
          pick +
          " later and the others earlier by " +
          ps(s.radius) +
          " ps each under this assignment. " +
          names[winner] +
          " needs " +
          ps(alt[winner]) +
          " ps and " +
          pick +
          " needs " +
          ps(alt[row.pick]) +
          " ps.",
      );
    } else
      put(
        "rival",
        "No competing assignment in the selected model can produce a positive loss. The filed map is shown twice.",
      );
    put(
      "channel",
      "A label can change only if its enable patterns differ on at most three retained packets. One missing observation and one wrong symbol in each explanation can then hide all differences.",
    );
  }
  function render() {
    last = solve(doc, s);
    for (const id of ["family", "menu", "layout", "corner", "radius"])
      $(id).value = String(s[id]);
    $("budget").max = last.curve.rows.length - 1;
    $("budget").value = s.budget;
    put("amount", s.budget);
    put("stop", $("budget").max);
    const best = last.curve.rows[s.budget].worst;
    put("hero", ps(best) + " ps");
    put("minimum", "Zero loss at " + last.curve.zero + " packets");
    put(
      "why",
      s.budget >= last.curve.zero
        ? "Every tested timing table has a protected choice. The actual circuit identity still needs a verified build record."
        : "At this budget, at least one table still admits a costly labeling error.",
    );
    put("actual", ps(last.table.worst) + " ps worst loss");
    const gap = last.table.worst - last.target;
    put(
      "cost",
      s.off
        ? "The best schedule with " +
            last.used.length +
            " packets reaches " +
            ps(last.target) +
            " ps. " +
            (gap
              ? "Changing to the best masks removes " +
                ps(gap) +
                " ps of worst loss."
              : "The remaining masks are still optimal at this budget.")
        : "These masks are optimal for the full set of tables. Including the reference, the test needs " +
            fmt(256 * (s.budget + 1)) +
            " stopped reads at one site.",
    );
    $("share").href = href(s);
    showMasks();
    chart();
    local();
    if (location.protocol === "https:" || location.protocol === "http:")
      history.replaceState(null, "", href(s));
  }
  for (const id of ["family", "menu", "layout", "corner", "radius", "budget"]) {
    $(id).addEventListener(id === "budget" ? "input" : "change", () => {
      s[id] = ["radius", "budget"].includes(id)
        ? Number($(id).value)
        : $(id).value;
      if (["family", "menu", "budget"].includes(id)) {
        s.off = 0;
        s.budget = Math.min(s.budget, doc.curves[key(s)].rows.length - 1);
      }
      render();
    });
  }
  $("reset").onclick = () => {
    s = { ...initial };
    render();
  };
  $("restore").onclick = () => {
    s.off = 0;
    render();
  };
  window.addEventListener("resize", chart);
  render();
})();
