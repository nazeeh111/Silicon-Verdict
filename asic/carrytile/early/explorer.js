"use strict";
(() => {
  const $ = (id) => document.getElementById(id),
    model = DirectTiming;
  const data = JSON.parse($("paths").textContent);
  const form = $("choices");
  const corners = {
    ff: "Fast · 1.32 V · −40 °C",
    tt: "Typical · 1.20 V · 25 °C",
    ss: "Slow · 1.08 V · 125 °C",
  };
  const lanes = ["Direct first", "Neural first"];
  const integer = (x) => x.toLocaleString("en-US");
  const ps = (v, signed = false) =>
    (v < 0 ? "−" : signed && v > 0 ? "+" : "") +
    (Math.abs(v) / 1000).toLocaleString("en-US", {
      minimumFractionDigits: 3,
      maximumFractionDigits: 3,
    });
  function item(tag, txt, cls) {
    const a = document.createElement(tag);
    if (txt !== undefined) a.textContent = txt;
    if (cls) a.className = cls;
    return a;
  }
  function tr(node, cols, head = false) {
    const r = item("tr");
    cols.forEach((v, i) => {
      const c = item(head || !i ? "th" : "td", v);
      if (head || !i) c.scope = head ? "col" : "row";
      r.append(c);
    });
    node.append(r);
    return r;
  }
  const rec = (order, depth, t) => data.layouts[order + "-b" + depth + "/" + t];
  const population = new Map();
  function pop(depth, t) {
    const key = depth + "/" + t;
    if (!population.has(key))
      population.set(
        key,
        model.enumerate(
          ["carrytile", "carryfliptile"].map((o) => rec(o, depth, t)),
        ),
      );
    return population.get(key);
  }
  const showFraction = (f) => {
    if (!f || f === "0") return "No hits";
    const parts = f.split("/");
    return parts.length === 1
      ? f
      : integer(BigInt(parts[0])) + " in " + integer(BigInt(parts[1]));
  };
  const percent = (v) => {
    if (v === 0n) return "0%";
    const p = (Number(v) * 100) / Number(model.population);
    return (p < 0.000001 ? p.toExponential(2) : Number(p.toPrecision(5))) + "%";
  };
  const clocks = (row, shared = false) =>
    row?.requests_ps?.length
      ? shared
        ? integer(row.requests_ps[0])
        : row.requests_ps.map(integer).join(" / ")
      : "—";
  const displayClasses = (row) => {
    if (!row?.mass)
      return "No clock setting separates the two orders under these requirements.";
    const labels = [...row.classes.keys()].map((k) => k.split("/"));
    const len = [...new Set(labels.map((pair) => Number(pair[1])))].sort(
      (a, b) => a - b,
    );
    const carry = [...new Set(labels.map((pair) => Number(pair[0])))].sort();
    return (
      (len.length === 1 ? "Carry length " : "Carry lengths ") +
      len.join(", ") +
      ". " +
      (carry.length === 1
        ? "Starting carry " + carry[0] + "."
        : "Both starting carries.")
    );
  };
  const field = (name) => form.elements.namedItem(name);
  let active = "";
  let curves = [];
  function drawForecast(o, t, c, rule) {
    const graph = $("chart");
    graph.replaceChildren();
    $("rows").replaceChildren();
    const points = [112, 108].map((tap) => {
      const id = o + "-b" + tap + "/" + t + "/" + c;
      const result = model.extreme(rec(o, tap, t), c);
      if (result.clearance !== data.observed[id])
        throw Error("Report and model differ");
      return { ...result, tap, estimate: data.predicted[id][rule] };
    });
    const target = 250000;
    const low = -2600000,
      high = 1500000;
    const where = (v) => (100 * (v - low)) / (high - low) + "%";
    const spot = (node, v) => {
      node.style.left = where(v);
      return node;
    };
    graph.style.setProperty("--goal", where(target));
    graph.style.setProperty("--zero", where(0));
    for (const row of points) {
      const track = item("div", undefined, "track");
      track.append(item("span", "Tap " + row.tap, "tap"));
      const link = spot(
        item("i", undefined, "join"),
        Math.min(row.clearance, row.estimate),
      );
      link.style.width =
        (100 * Math.abs(row.clearance - row.estimate)) / (high - low) + "%";
      const p = spot(item("i", undefined, "mark forecast"), row.estimate),
        s = spot(item("i", undefined, "mark routed"), row.clearance);
      if (Math.abs(row.clearance - row.estimate) / (high - low) < 0.075) {
        p.style.top = "32%";
        s.style.top = "68%";
        link.style.display = "none";
      }
      track.append(link, p, s);
      graph.append(track);
      const pass = row.clearance >= target;
      const r = tr($("rows"), [
        row.tap,
        ps(row.estimate, true),
        ps(row.clearance, true),
        pass ? "Met" : "Missed",
      ]);
      r.lastChild.className = pass ? "pass" : "loss";
    }
    for (const x of [-2000000, 0, 1000000])
      graph.append(
        spot(
          item(
            "span",
            x === 0 ? "0" : (x > 0 ? "+" : "−") + integer(Math.abs(x / 1000)),
            "axis",
          ),
          x,
        ),
      );
    graph.append(spot(item("span", "+250 ps", "tlab"), target));
    const [control, newer] = points;
    $("condition").textContent =
      corners[t] +
      " · " +
      lanes[+(o === "carryfliptile")] +
      " · " +
      (c ? "falling" : "rising") +
      " carry";
    $("difference").textContent =
      ps(newer.clearance - control.clearance, true) + " ps";
    $("judgement").textContent =
      "Tap 108 clears the 250 ps design target by " +
      ps(newer.clearance - target) +
      " ps in this comparison.";
    const math = $("math");
    math.replaceChildren();
    for (const [key, val] of [
      ["Fastest arithmetic", ps(newer.fastest)],
      ["Longest bypass", ps(newer.latest)],
      ["Clearance at 108", ps(newer.clearance, true)],
    ]) {
      const div = item("div");
      div.append(item("span", key), item("span", val + " ps"));
      math.append(div);
    }
    const x = newer.sumPin,
      y = newer.copyPin;
    $("pins").textContent =
      "The extremes occur in lane " +
      x.lane +
      " at arithmetic bit " +
      x.position +
      " and lane " +
      y.lane +
      " at bypass bit " +
      y.position +
      ". They may involve different inputs.";
    const errors = data.errors[rule];
    $("errors").textContent =
      "The selected rule’s mean absolute error over the twelve stage-108 comparisons is " +
      ps(errors.mae) +
      " ps. It missed the 250 ps classification in " +
      errors.misses +
      " of 12.";
  }
  function card(depth, t, bit, common, tol) {
    const body = item("article", undefined, "cover");
    const h = item("h3", "Tap " + depth);
    const labels = {
      control: "Arithmetic",
      targets: "Target pins",
      word: "Whole bypass",
    };
    const results = Object.fromEntries(
      Object.keys(labels).map((k) => [
        k,
        model.optimize(pop(depth, t), k, bit, common, tol),
      ]),
    );
    const answer = results.word;
    h.append(item("span", percent(answer.mass), "tag"));
    body.append(h);
    body.append(
      item(
        "strong",
        showFraction(answer.fraction),
        answer.mass ? "pass" : "loss",
      ),
      item("p", displayClasses(answer), "blurb"),
    );
    const table = item("table");
    table.setAttribute("aria-label", "Tap " + depth + " clock solutions");
    tr(table.createTHead(), ["Requires", "Fraction", "Requests (ps)"], true);
    const list = table.createTBody();
    for (const k in results)
      tr(list, [labels[k], results[k].fraction, clocks(results[k], common)]);
    body.append(table);
    return body;
  }
  function distance() {
    const limit = Number(field("distance").value);
    $("dist").textContent = limit + " ps";
    for (const b of document.querySelectorAll("[data-point]"))
      b.setAttribute("aria-pressed", String(Number(b.dataset.point) === limit));
    const row = curves.filter((x) => x.separation_ps <= limit).at(-1);
    const next = curves.find((x) => x.separation_ps > limit);
    const el = $("partial");
    el.replaceChildren(item("p", showFraction(row?.fraction), "partialResult"));
    if (row)
      el.append(
        item(
          "p",
          "Requests of " +
            clocks(row) +
            " ps differ by " +
            row.separation_ps +
            " ps. " +
            displayClasses(row),
        ),
      );
    else el.append(item("p", "No solution within this separation."));
    $("explain").textContent = next
      ? "The next increase is at " +
        integer(next.separation_ps) +
        " ps, reaching " +
        showFraction(next.fraction) +
        "."
      : "No larger separation increases coverage at these settings.";
  }
  function draw() {
    const o = field("order").value,
      t = field("corner").value;
    const c = Number(field("carry").value),
      r = field("rule").value;
    const common = field("clock").value === "common";
    const bit = Number(field("floor").value),
      j = Number(field("tolerance").value);
    $("tol").textContent = "±" + j + " ps";
    drawForecast(o, t, c, r);
    const code = [t, bit, common, j].join("/");
    if (active !== code) {
      const cap = $("scope");
      cap.classList.toggle("alt", j !== 25);
      cap.textContent =
        (j === 25
          ? "Frozen error assumptions"
          : "Exploratory delivery tolerance") +
        " · " +
        corners[t] +
        ". Static threshold error remains ±25 ps.";
      $("coverage").replaceChildren(
        ...[112, 108].map((d) => card(d, t, bit, common, j * 1000)),
      );
      curves = model.frontier(pop(108, t), bit, j * 1000);
      active = code;
    }
    distance();
  }
  form.addEventListener("submit", (e) => e.preventDefault());
  form.addEventListener("input", (e) =>
    e.target.name === "distance" ? distance() : draw(),
  );
  $("defaults").onclick = () => {
    form.reset();
    draw();
  };
  document.querySelectorAll("[data-point]").forEach(
    (b) =>
      (b.onclick = () => {
        field("distance").value = b.dataset.point;
        distance();
      }),
  );
  const original = "<!doctype html>\n" + document.documentElement.outerHTML;
  $("download").onclick = () => {
    const url = URL.createObjectURL(
      new Blob([original], { type: "text/html;charset=UTF-8" }),
    );
    const a = item("a");
    a.download = "silicon-verdict-bypass.html";
    a.href = url;
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
  };
  $("fingerprint").textContent = "Timing table SHA-256 · " + data.sha;
  draw();
  $("missing").hidden = true;
  form.hidden = false;
  $("download").hidden = false;
})();
