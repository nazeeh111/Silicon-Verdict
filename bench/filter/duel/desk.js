"use strict";
(() => {
  const $ = (id) => document.getElementById(id),
    put = (id, value) => ($(id).textContent = value),
    create = (tag, text, cls = "") =>
      Object.assign(document.createElement(tag), {
        textContent: text,
        className: cls,
      });
  const all = JSON.parse($("cases").textContent);
  const titles = {
    untested: "No tests",
    fixed: "Fixed pairs",
    adaptive: "Follow replies",
    meter: "Keep readings",
    loss: "Allow one loss",
    guard: "Reserve a third",
  };
  const desc = {
    reserve: "Reserve",
    phase: "Switchable",
    smoothing: "Smoothing",
    rtl: "Logic",
    panel: "Earlier filter",
  };
  const keys = [
    ...new Set(Object.keys(all).map((name) => name.split(".")[0])),
  ].sort();
  for (const name of keys) {
    const [group, ...label] = name.split("-");
    $("example").append(
      new Option(desc[group] + " · " + label.join("–"), name),
    );
  }
  const ppm = (x) => {
    const [n, d = 1n] = x.split("/").map(BigInt);
    return Number(((n - d) * 1000000n + d - 1n) / d);
  };
  const pct = (v) =>
    (v / 10000).toLocaleString("en-US", { maximumFractionDigits: 4 }) + "%";
  const fmt = (x) =>
    Number(x).toLocaleString("en-US", { maximumFractionDigits: 3 });
  let entry,
    model,
    plans,
    current,
    method = "adaptive",
    bits = [],
    readings = {};
  const menu = () => $("example").value + "." + $("mode").value;
  function refresh() {
    entry = all[menu()];
    model = entry.model;
    plans = {
      untested: entry.results.untested,
      fixed: entry.results.fixed,
      adaptive: entry.results.adaptive,
    };
    if (entry.meter)
      Object.assign(plans, { meter: entry.meter, loss: entry.loss });
    if (entry.guard) plans.guard = entry.guard;
    if (!plans[method]) method = "adaptive";
    pick(method, false);
  }
  function pick(which, focus) {
    bits = [];
    method = which;
    current = plans[method];
    const vals = Object.entries(plans).map(([k, d]) => [
      k,
      d.upper_ppm ?? ppm(d.ratio),
    ]);
    const high = Math.max(1, ...vals.map(([, v]) => v));
    $("bars").replaceChildren();
    for (const [k, v] of vals) {
      const row = create("button", "", "row"),
        label = create("span", "", "value"),
        track = create("span", "", "track"),
        bar = create("i", "");
      label.append(create("span", titles[k]), create("b", pct(v)));
      row.id = k;
      if (k === "untested") row.disabled = true;
      else {
        row.setAttribute("aria-pressed", String(k === method));
        row.onclick = () => pick(k, true);
      }
      bar.style.width = (v / high) * 100 + "%";
      if (v) bar.style.minWidth = "2px";
      track.append(bar);
      row.append(label, track);
      $("bars").append(row);
    }
    put(
      "foot",
      "Two tests at most. Bounds round up to one part per million." +
        (plans.guard ? " Reserve shows the first two tests only." : "") +
        (entry.meter ? "" : " Reading plans require independent ranges."),
    );
    let t = ppm(plans.fixed.ratio) - ppm(plans.adaptive.ratio);
    $("trade").replaceChildren(
      create(
        "strong",
        t > 0 ? "Following replies helps here. " : "Check the assumption. ",
      ),
      document.createTextNode(
        (t > 0
          ? "The second comparison can change with the first answer. "
          : "The two binary plans have the same displayed bound. ") +
          (entry.meter
            ? "Keeping the actual values requires calibrated units. Try removing one channel."
            : "Switch to independent ranges to test the cost of a missing reading."),
      ),
    );
    render(focus);
  }
  function button(label, fn) {
    const b = create("button", label);
    b.onclick = fn;
    return b;
  }
  function save(obj, name) {
    const link = document.createElement("a"),
      url = URL.createObjectURL(
        new Blob([JSON.stringify(obj, null, 2) + "\n"], {
          type: "application/json",
        }),
      );
    link.href = url;
    link.download = name;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  function pair(test, done = false) {
    const [i, j] = model.tests[test],
      row = create("div", "", "pair" + (done ? " done" : ""));
    row.append(
      create("b", model.names[i]),
      create("small", "vs"),
      create("b", model.names[j]),
    );
    $("steps").append(row);
  }
  function showReadings() {
    const d = current,
      n = model.names;
    put("question", d.lost ? "Remove one reading" : "Keep each value");
    put(
      "detail",
      d.read.length
        ? "Try the nominal periods below, in ps. Use calibrated upper readings within 0.1% of the true periods." +
            (d.lost ? " Clear one value to simulate a lost channel." : "")
        : "No readings improve the worst case here.",
    );
    const form = create("div", "", "fields"),
      out = create("p", "");
    out.id = "computed";
    out.setAttribute("role", "status");
    const inputs = [],
      m = 1000000n;
    function update() {
      readings = {};
      let loss = 0;
      const l = [],
        u = [];
      const fail = (t) => {
        out.textContent = "Hold · " + t;
        $("values").disabled = true;
      };
      for (let i = 0; i < n.length; i++) {
        const lines = model.lines[i];
        const max = (x) =>
          lines
            .map(([a, b]) => BigInt(a) * m + BigInt(b) * x)
            .reduce((a, b) => (a > b ? a : b));
        let lo = max(792000n) * 1001n,
          hi = max(1212000n) * 1001n;
        if (inputs[i]) {
          const value = inputs[i].value.trim();
          if (!value) loss++;
          else {
            if (!/^[0-9]{1,10}(?:\.[0-9]{1,6})?$/.test(value))
              return fail("use positive ps with at most six decimal places");
            const [a, b = ""] = value.split("."),
              v = BigInt(a) * m + BigInt(b.padEnd(6, "0"));
            if (v * 1000n > lo) lo = v * 1000n;
            if (v * 1001n < hi) hi = v * 1001n;
            if (lo > hi) return fail(n[i] + " is outside the modeled range");
            readings[n[i]] = value;
          }
        }
        l.push(lo);
        u.push(hi);
      }
      if (loss > d.lost) return fail("too many missing channels");
      let winner, top, base;
      for (let i = 0; i < n.length; i++) {
        const j = l
            .filter((_, idx) => idx !== i)
            .reduce((a, b) => (a < b ? a : b)),
          k = u[i] > j ? u[i] : j;
        if (!top || k * base < top * j) {
          winner = i;
          top = k;
          base = j;
        }
      }
      const bound = ppm(top + "/" + base);
      if (bound > d.upper_ppm) return fail("outside certificate");
      $("values").disabled = false;
      out.textContent =
        "Choose " + n[winner] + " · conditional excess ≤ " + pct(bound);
    }
    for (const i of d.read) {
      const label = create("label", n[i]),
        a = document.createElement("input");
      a.value = String(Math.max(...model.lines[i].map(([x, y]) => x + y)));
      a.inputMode = "decimal";
      a.id = "reading" + i;
      a.oninput = update;
      inputs[i] = a;
      label.append(a);
      form.append(label);
    }
    const download = button("Save readings ↓", () =>
      save(readings, "values.json"),
    );
    download.id = "values";
    $("steps").append(form, out, download);
    update();
  }
  function render(focus = false) {
    const d = current,
      n = model.names,
      previous = [];
    const met = !!d.read,
      guard = method === "guard";
    $("steps").replaceChildren();
    $("answers").replaceChildren();
    $("back").disabled = bits.length === 0;
    put(
      "protocol",
      titles[method] +
        " · " +
        pct(d.upper_ppm ?? ppm(d.ratio)) +
        " bound" +
        (guard ? " after two" : ""),
    );
    let next,
      choice,
      node = d.strategy,
      warning = "";
    if (met) showReadings();
    else if (guard) {
      bits.forEach((b, i) => {
        if (i < 2) previous.push(n[model.tests[d.tests[i]][b]]);
      });
      if (bits.length < 2) next = d.tests[bits.length];
      else {
        const i = d.choices[2 * bits[0] + bits[1]];
        const u = model.tests.findIndex(
          ([a, b]) => previous.includes(n[a]) && previous.includes(n[b]),
        );
        if (bits.length === 3) {
          choice = model.tests[u][bits[2]];
          previous.push(n[choice]);
        } else {
          next = u;
          warning =
            i === null
              ? "The answers conflict with the forecast. "
              : "The forecast alone suggests " + n[i] + ". ";
        }
      }
    } else {
      for (const b of bits) {
        previous.push(n[model.tests[node.test][b]]);
        node = node.branches[b];
      }
      next = node.test;
      choice = node.choose;
    }
    put("history", previous.map((v, i) => i + 1 + " · " + v).join("   →   "));
    if (!met && next !== undefined) {
      const t = model.tests[next],
        step = bits.length + 1;
      put("question", "Which has the shorter period?");
      put(
        "detail",
        guard
          ? warning +
              (step === 3
                ? "Compare both earlier winners. "
                : "The first pairs are disjoint. ") +
              "After three valid answers the bound is " +
              pct(ppm(d.fallback)) +
              " even if every cost forecast is wrong."
          : "Test " +
              step +
              " of 2. Choose a hypothetical report. " +
              (method === "fixed"
                ? "Both pairs were selected in advance."
                : "The plan can change with your answer."),
      );
      for (let bit = 0; bit < 2; bit++) {
        const b = button(n[t[bit]], () => {
          bits.push(bit);
          render(true);
        });
        b.id = "reply" + bit;
        if (!guard && !node.branches[bit]) {
          b.disabled = true;
          b.textContent += " · ruled out";
        }
        $("answers").append(b);
      }
      if (guard && step === 1) {
        $("steps").append(create("span", "Second pair"));
        pair(d.tests[1]);
      } else if (!guard && step === 1) {
        for (let k = 0; k < 2; k++) {
          const h = node.branches[k];
          if (!h) continue;
          const who = n[t[k]];
          $("steps").append(
            create(
              "div",
              "If " +
                who +
                " is reported" +
                (h.test === undefined
                  ? ", choose " + n[h.choose] + "."
                  : ", compare"),
            ),
          );
          if (h.test !== undefined) pair(h.test);
        }
      } else pair(next, true);
    } else if (!met) {
      put("question", "Choose " + n[choice]);
      put(
        "detail",
        (guard
          ? "After all three comparisons, no forecast is needed. "
          : "Conditional on this timing model and all reported answers. ") +
          "The plan limits worst excess to " +
          pct(ppm(guard ? d.fallback : d.ratio)) +
          ". " +
          (bits.length
            ? "This is the plan-wide bound."
            : "The planner can stop before testing."),
      );
      $("steps").append(
        create("span", bits.length + " tests used · no physical measurements"),
      );
    }
    const path = bits.map((i) => "LR"[i]).join("");
    const flags = met
      ? " --ppm 1000 --lost " + d.lost
      : path
        ? " --answers " + path
        : "";
    put(
      "command",
      "python3 -IB compare.pyz verify model.json proof.json" +
        flags +
        (met
          ? "\npython3 -IB compare.pyz read model.json proof.json values.json --calibrated" +
            flags
          : ""),
    );
    put(
      "evidence",
      met
        ? "A calibrated reading in ps is required. For an unknown common gain, use the separate relative command."
        : guard
          ? "The third test requires an additional unit of effort. Pairwise error limits and stable scores must still hold."
          : "A proof covers every feasible answer. An opposing set of examples rules out any lower worst-case loss within this budget.",
    );
    if (focus) $("status").focus({ preventScroll: true });
    if (focus && matchMedia("(max-width:840px)").matches)
      $("bench").scrollIntoView({ block: "nearest" });
  }
  $("back").onclick = () => {
    bits.pop();
    render(true);
  };
  $("retry").onclick = () => {
    bits = [];
    render(true);
  };
  $("proof").onclick = () => save(current, "proof.json");
  $("model").onclick = () => save(model, "model.json");
  $("mode").onchange = $("example").onchange = refresh;
  function reset() {
    method = "adaptive";
    $("example").value = "reserve-17-29";
    $("mode").value = "separate";
    refresh();
  }
  $("reset").onclick = reset;
  reset();
  const failures = JSON.parse($("archive").textContent);
  let incident, enabled;
  function inspect() {
    const d = incident;
    const names = d.model.names;
    const seen = names.filter((k) => enabled.has(k));
    const conflict = d.full.smallest_conflicts.filter((pair) =>
      pair.every((k) => enabled.has(k)),
    );
    put(
      "reportTitle",
      "The plan chose " +
        d.forecast_choice +
        " · " +
        d.realized_excess_pct +
        "% excess",
    );
    put(
      "timeline",
      (d.trajectory.length
        ? "A beat D, then B beat A. "
        : "No tests were requested. ") +
        "The forecast allowed " +
        d.conditional_excess_pct +
        "%. Setting " +
        d.recorded_best +
        " was fastest in the complete record.",
    );
    for (const k of names) {
      const el = $("point" + k),
        value = d.relative_cost[k].split("/").map(Number),
        ratio = value[0] / (value[1] || 1);
      el.setAttribute("aria-pressed", String(enabled.has(k)));
      el.replaceChildren(
        create("b", k),
        create(
          "small",
          enabled.has(k) ? ((ratio - 1) * 100).toFixed(3) + "%" : "Hidden",
        ),
      );
    }
    $("verdict").parentElement.dataset.bad = String(conflict.length > 0);
    put(
      "verdict",
      conflict.length
        ? "The forecast fails"
        : seen.length
          ? "These readings still fit"
          : "No readings to check",
    );
    put(
      "conflict",
      conflict.length
        ? "No change of units can reconcile the visible values with all the forecast intervals."
        : seen.length
          ? "Some common conversion fits all visible values. This test cannot clear the unseen settings."
          : "The model selected a winner without requesting a comparison.",
    );
    if (conflict.length)
      $("conflict").append(
        create(
          "span",
          "Smallest conflicts · " +
            conflict.map((s) => s.join(" + ")).join(", "),
        ),
      );
    put(
      "remedy",
      conflict.length
        ? "Hold the forecast-based decision. Inspect these measurements and their uncertainty. The conflict alone cannot identify a faulty channel."
        : !seen.length
          ? "Reveal the readings to see the error behind the apparent certainty."
          : d.trajectory.length
            ? "The original comparison order skipped C. Toggle C and one other reading."
            : "Toggle A and any other reading to check the original choice.",
    );
  }
  function restore() {
    incident = failures[$("incident").value];
    enabled = new Set(incident.trajectory.flatMap((row) => row.slice(0, 2)));
    $("reveal").replaceChildren();
    for (const name of incident.model.names) {
      const b = button(name, () => {
        if (enabled.has(name)) enabled.delete(name);
        else enabled.add(name);
        inspect();
      });
      b.id = "point" + name;
      $("reveal").append(b);
    }
    inspect();
  }
  $("tested").onclick = restore;
  $("revealAll").onclick = () => {
    enabled = new Set(incident.model.names);
    inspect();
  };
  $("incident").onchange = restore;
  restore();
})();
