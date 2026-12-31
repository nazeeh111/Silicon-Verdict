(() => {
  "use strict";
  const T = Timing,
    $ = (id) => document.getElementById(id),
    list = (s) => [...document.querySelectorAll(s)];
  const original = "<!doctype html>\n" + document.documentElement.outerHTML;
  const make = (tag, cls, text) => {
    const x = document.createElement(tag);
    if (cls) x.className = cls;
    if (text != null) x.textContent = text;
    return x;
  };
  function message(id, text = "") {
    $(id).hidden = !text;
    $(id).textContent = text;
  }
  function text(id, value) {
    $(id).textContent = value;
  }
  let flash;
  function toast(value) {
    message("feedback", value);
    clearTimeout(flash);
    flash = setTimeout(() => message("feedback"), 4200);
  }
  function save(blob, name) {
    const a = make("a");
    const url = URL.createObjectURL(blob);
    a.href = url;
    a.download = name;
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
  }
  const initial = { fpga: "05-15", device: "72", own: "own" };
  const cache = new Map();
  let state,
    view,
    entry,
    valid = false;
  function scaleLabel(n) {
    const v = new T.Q(n, 10000).places(4);
    return v.replace(/\.?0+$/, "") || "0";
  }
  const pct = (n) =>
    n === null
      ? "Unbounded"
      : BigInt(n) > 999999999n
        ? ">99,999%"
        : scaleLabel(n) + "%";
  const unit = () =>
    state.mode === "fpga"
      ? "ns"
      : state.mode === "device"
        ? "scaled 1/f"
        : "units";
  const period = (value) => String(value) + " " + unit();
  const dollars = (n) => n + " effort unit" + (n === 1 ? "" : "s");
  function small(v, mode = "round") {
    if (!v || !v.n) return "0";
    const x = Number(v.n) / Number(v.d);
    if (x < 0.001 || x >= 100000) return x.toExponential(2);
    if (v.d === 1n) return String(v);
    return v.places(x < 1 ? 5 : 3, mode);
  }
  function exact(v) {
    const round = small(v, "up");
    return round.includes("e") ? "the exact threshold below" : period(round);
  }
  function parsePercent(id) {
    const val = $(id).value.trim();
    if (!/^[0-9]{1,4}(?:\.[0-9]{0,4})?$/.test(val))
      throw Error("Use a percentage with up to four decimal places.");
    const [whole, fraction = ""] = val.split(".");
    const n = Number(whole) * 10000 + Number(fraction.padEnd(4, "0"));
    if (id === "limit" ? n > 10000000 : n >= 1000000)
      throw Error(
        id === "limit"
          ? "Use an allowed excess from 0% to 1,000%."
          : "Use an error from 0% to 99.9999%.",
      );
    return n;
  }
  function defaultCase(mode, key, raw) {
    const fpga = mode === "fpga",
      device = mode === "device",
      sample = fpga ? DEMOS.circuits[key] : null;
    const full = fpga ? sample.complete : device ? DEMOS.devices[key] : raw;
    const start = fpga ? sample.selective : full;
    const table = T.parse(start);
    const history = [];
    if (fpga) {
      const scratch = T.parse(start);
      for (const row of scratch.values())
        for (const cell of row.values()) cell.v = null;
      for (const [m, k] of sample.sequence) {
        history.push(T.csv(scratch));
        scratch.get(m).get(k).v = table.get(m).get(k).v;
      }
      if (T.csv(scratch) !== T.csv(table))
        throw Error("The frozen sequence does not match the menu.");
    }
    return {
      mode,
      key,
      start,
      table,
      all: T.parse(full),
      history,
      fixed: null,
      limit: fpga || mode === "own" ? 20100 : 0,
      local: 0,
      common: device ? 50000 : 0,
      split: !device,
    };
  }
  function activate(mode, key = initial[mode], raw = null, reset = false) {
    clearTimeout(flash);
    message("feedback");
    $("links").open = false;
    const id = mode + "." + key;
    if (mode === "own" && !raw && !cache.has(id)) {
      openData();
      return;
    }
    if (raw || reset || !cache.has(id))
      cache.set(id, defaultCase(mode, key, raw || cache.get(id)?.start));
    state = cache.get(id);
    initial[mode] = key;
    for (const btn of list("[data-mode]"))
      btn.setAttribute("aria-pressed", String(btn.dataset.mode === mode));
    const picker = $("example");
    picker.replaceChildren();
    $("choosecase").hidden = mode === "own";
    if (mode === "fpga")
      for (const k of Object.keys(DEMOS.circuits).sort())
        picker.add(
          new Option("Filter " + k.split("-").map(Number).join(", "), k),
        );
    if (mode === "device")
      for (const k of Object.keys(DEMOS.devices))
        picker.add(new Option("Supply label " + k, k));
    picker.value = key;
    $("fixed").replaceChildren(
      new Option("Automatic · least evidence cost", ""),
    );
    for (const name of state.table.keys())
      $("fixed").add(new Option(name, name));
    $("fixed").value = state.fixed || "";
    text(
      "source",
      mode === "fpga"
        ? "iCE40 · Routing estimates"
        : mode === "device"
          ? "DaRUS · Archived readings"
          : "Local data · Unverified",
    );
    $("provenance").replaceChildren();
    if (mode === "fpga") {
      const w = DEMOS.circuits[key].winner;
      text(
        "provenance",
        "A four-sample smoothing filter with coefficients " +
          key.split("-").map(Number).join(" and ") +
          ". The original queue selected " +
          w +
          " after six nextpnr runs at 2.01% tolerance. The other six jobs ran later for audit. This page replays those reports. It contains no measured chip or board frequencies.",
      );
    } else if (mode === "device") {
      text(
        "provenance",
        "Five measured devices at identical archived setting codes. The table uses 10⁹ divided by recorded frequency, with no claim about units or electrical limits. Common scale errors are hypothetical. Derived from Tim Strobel’s ring oscillator measurements, ",
      );
      for (const [label, href] of [
        ["DaRUS V1", "https://doi.org/10.18419/DARUS-5866"],
        ["CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/"],
      ]) {
        const a = make("a", "", label);
        a.href = href;
        $("provenance").append(a, label === "DaRUS V1" ? ", " : ".");
      }
    } else {
      text(
        "provenance",
        "This table stays in page memory. Save a CSV or a proof before closing the tab. Check equivalence, source units, timing calibration and the complete job list independently.",
      );
    }
    for (const k of ["limit", "local", "common"])
      $(k).value = scaleLabel(state[k]);
    $("matrix").scrollLeft = 0;
    render();
  }
  function remember() {
    const buf = T.csv(state.table);
    if (state.history.at(-1) !== buf) state.history.push(buf);
    if (state.history.length > 64) state.history.shift();
  }
  function change(name, key, v) {
    const task = state.table.get(name).get(key);
    if (String(task.v) !== String(v)) {
      remember();
      task.v = v;
    }
    render();
  }
  function inspect(name, key) {
    const cell = state.table.get(name).get(key);
    if (state.mode !== "own") {
      const earlier = cell.v !== null;
      change(name, key, earlier ? null : state.all.get(name).get(key).v);
      toast((earlier ? "Hid " : "Restored ") + name + " · " + key);
      $("matrix")
        .querySelectorAll("button")
        .forEach((btn) => {
          if (btn.dataset.name === name && btn.dataset.key === key)
            btn.focus({ preventScroll: true });
        });
    } else {
      entry = [name, key];
      text("jobName", name + " · " + key + " · " + dollars(cell.w));
      $("reading").value = cell.v ? String(cell.v) : "";
      $("clearJob").disabled = !cell.v;
      message("jobError");
      text(
        "explainJob",
        "Enter a positive decimal or a fraction. A failed or censored reading stays unknown.",
      );
      $("entry").showModal();
      $("reading").focus();
      $("reading").select();
    }
  }
  function matrix(report, next, total) {
    const box = $("matrix"),
      scroll = [box.scrollLeft, box.scrollTop];
    const table = make("table");
    table.setAttribute(
      "aria-label",
      "Readings by design and job, in " + unit(),
    );
    const labels = [
      ...new Set([...state.table.values()].flatMap((m) => [...m.keys()])),
    ];
    const wide = labels.length > 64;
    const tr = table.createTHead().insertRow();
    const titles = wide
      ? ["Design", "Case", "Effort", "Period"]
      : ["Design", ...labels.map(displayKey)];
    for (const label of titles) {
      const h = make("th", "", label);
      h.scope = "col";
      tr.append(h);
    }
    const body = table.createTBody();
    function cell(tr, name, row, key) {
      const dest = tr.insertCell(),
        z = row.get(key);
      if (!z) {
        dest.append(make("span", "na", "—"));
        return;
      }
      const need = report.keep?.[name]?.includes(key),
        isNext = next && next[0] === name && next[1] === key;
      const val = z.v && small(z.v);
      const label =
        val || (isNext ? "Next" : state.mode === "own" ? "Enter" : "Reveal");
      const b = make(
        "button",
        need ? "essential" : isNext ? "requested" : !val ? "hiddenVal" : "",
        label,
      );
      const action = state.mode === "own" ? "Edit" : val ? "Hide" : "Reveal";
      b.dataset.name = name;
      b.dataset.key = key;
      b.setAttribute(
        "aria-label",
        action +
          " " +
          name +
          " " +
          key +
          (val ? " " + period(val) : "") +
          (need ? ", retained in proof" : ""),
      );
      b.title =
        action +
        " · " +
        name +
        " · " +
        key +
        " · " +
        (z.v ? String(z.v) : "unknown") +
        " · " +
        dollars(z.w);
      b.onclick = () => inspect(name, key);
      dest.append(b);
    }
    for (const [name, row] of state.table) {
      function first() {
        const tr = body.insertRow(),
          h = make("th", "", name);
        h.scope = "row";
        tr.append(h);
        return tr;
      }
      if (wide) {
        for (const [key, z] of row) {
          const tr = first();
          tr.insertCell().textContent = key;
          tr.insertCell().textContent = z.w;
          cell(tr, name, row, key);
        }
      } else {
        const tr = first();
        for (const key of labels) cell(tr, name, row, key);
      }
    }
    box.replaceChildren(table);
    [box.scrollLeft, box.scrollTop] = scroll;
    const n = report.choice ? report.candidates[report.choice] : null;
    text(
      "evidence",
      n ? n.jobs + " of " + total + " reports support this choice" : "",
    );
    text(
      "cost",
      n ? "Proof cost " + n.effort + " units" : "No certificate at this target",
    );
    text(
      "hint",
      state.mode === "own"
        ? "Edit a reading or mark it unknown. A dash means the job is absent."
        : "Select a reading to hide it. Reveal a stored result to bring it back.",
    );
  }
  function displayKey(k) {
    if (state.mode === "fpga") return "Seed " + k.slice(1);
    if (state.mode === "device") return k.split("_").slice(1).join(" / ");
    return k;
  }
  function graph(info, decision, id) {
    const e = state.local / T.M,
      r = state.common / T.M;
    const rows = info.map((s) => {
      const v = Number(s.low.n) / Number(s.low.d);
      return { ...s, v, lo: v * (1 - e) * (1 - r), hi: v * (1 + e) * (1 + r) };
    });
    const visible = rows.filter((x) => x.v);
    const left = Math.min(...visible.map((x) => x.lo)),
      right = Math.max(...visible.map((x) => x.hi));
    const span = visible.length ? Math.max(right - left, right * 0.075) : 1;
    const min = visible.length ? Math.max(0, left - span * 0.115) : 0;
    const max = visible.length ? right + span * 0.18 : 1;
    const percent = (v) => (100 * (v - min)) / (max - min);
    const root = $("chart");
    root.replaceChildren();
    const summary = [];
    const winner = decision.choice,
      rival = decision.candidates[id]?.witness_rival_case?.[0];
    for (const line of rows) {
      const incomplete = !!line.missing.length;
      const wrapper = make(
        "div",
        "markrow" +
          (winner === line.id
            ? " won"
            : !winner && rival === line.id
              ? " weak"
              : ""),
      );
      const baseline = make("div", "plotline");
      const value = line.v
        ? (incomplete ? "≥ " : "") + small(line.low)
        : "Unknown";
      summary.push(
        line.id +
          " " +
          (incomplete ? "lower bound " : "maximum ") +
          (line.v ? small(line.low) : "unknown"),
      );
      if (line.v) {
        const pos = percent(line.v);
        if (e || r) {
          const range = make("i", "range");
          range.style.left = percent(line.lo) + "%";
          range.style.width =
            percent(incomplete ? line.v : line.hi) - percent(line.lo) + "%";
          baseline.append(range);
        }
        if (incomplete) {
          const tail = make("i", "tail");
          tail.style.left = pos + "%";
          baseline.append(tail);
        }
        const pin = make("i", "pin" + (incomplete ? " open" : ""));
        pin.style.left = pos + "%";
        baseline.append(pin);
      }
      wrapper.append(
        make("div", "name", line.id),
        baseline,
        make("div", "value", value),
      );
      root.append(wrapper);
    }
    if (visible.length) {
      const axis = make("div", "axis"),
        ticks = make("div", "ticks");
      for (let i = 0; i <= 4; i++) {
        const n = min + (i * (max - min)) / 4;
        const label =
          n === 0
            ? "0"
            : n >= 10000 || n < 0.01
              ? n.toExponential(0)
              : n.toFixed(n >= 100 ? 0 : n >= 10 ? 1 : n >= 1 ? 2 : 3);
        const tick = make("span", "tick", label);
        tick.style.left = i * 25 + "%";
        ticks.append(tick);
      }
      axis.append(ticks);
      root.append(axis);
    }
    root.setAttribute("aria-label", summary.join(". "));
    text(
      "chartTitle",
      state.mode === "own"
        ? "Worst cost by design"
        : state.mode === "device"
          ? "Worst period by device"
          : "Worst period by design",
    );
    text("units", unit() + " · Lower is better");
    $("whisker").hidden = !(e || r);
    text(
      "plotNote",
      e || r
        ? "Markers show reported values. Ranges use individual extremes. " +
            (!state.split && r
              ? "A shared scale links matching jobs across rows."
              : "An unfinished row has no upper limit.")
        : "An arrow means unseen jobs can only raise the reported maximum.",
    );
  }

  function line(key, value) {
    const row = make("div", "line");
    row.append(make("span", "", key), make("b", "", value));
    $("numbers").append(row);
  }
  function status(type, description, title, lead) {
    const s = $("status");
    s.dataset.type = type;
    const b = make("b", "", type === "ok" ? "✓" : type === "warn" ? "!" : "›");
    b.setAttribute("aria-hidden", "true");
    s.replaceChildren(b, description);
    text("title", title);
    text("lead", lead);
    text("announce", description + ". " + title + ". " + lead);
  }
  function render() {
    message("bad");
    let ok = true;
    for (const id of ["limit", "local", "common"]) {
      $(id).removeAttribute("aria-invalid");
      try {
        state[id] = parsePercent(id);
      } catch (e) {
        ok = false;
        $(id).setAttribute("aria-invalid", "true");
        message("bad", e.message);
      }
    }
    for (const btn of list("[data-split]"))
      btn.setAttribute(
        "aria-pressed",
        String((btn.dataset.split === "yes") === state.split),
      );
    valid = ok;
    $("export").disabled = !ok;
    $("step").disabled = !ok;
    $("undo").disabled = !state.history.length;
    for (const id of [
      "chart",
      "story",
      "numbers",
      "links",
      "matrix",
      "evidence",
      "cost",
      "track",
    ])
      $(id).hidden = !ok;
    if (!ok) {
      status(
        "warn",
        "Decision paused",
        "Check your limits",
        "No conclusion or proof is available while a setting is invalid.",
      );
      text("seen", "Invalid settings");
      text("step", "Paused");
      text("stress", "Restore valid limits");
      return;
    }
    const { mode, table, limit, local, common, split, fixed } = state;
    const { info, total, done, spent } = T.summarize(table);
    const nominal = T.nominal(table, limit);
    const report = T.robust(table, limit, local, common, split, fixed);
    const c = report.candidates,
      selected = report.choice;
    const finite = info
      .filter((x) => !c[x.id].unbounded)
      .sort((a, b) =>
        new T.Q(...c[a.id].excess.split("/")).cmp(
          new T.Q(...c[b.id].excess.split("/")),
        ),
      );
    const id =
      selected ||
      fixed ||
      finite[0]?.id ||
      nominal.completed_best ||
      nominal.next?.[0] ||
      info[0].id;
    const rec = c[id],
      item = info.find((t) => t.id === id);
    const why = T.explain(table, id, limit, local, common, split);
    const empty = done === 0;
    const measured = info
      .filter((s) => s !== item && s.known.size)
      .sort((a, b) => a.low.cmp(b.low))[0];
    const certified = !!selected;
    let next = null,
      clue = "";

    const tests =
      mode === "fpga" ? "routes" : mode === "device" ? "readings" : "jobs";
    const unitCost = info.every((x) =>
      [...x.row.values()].every((z) => z.w === 1),
    );
    $("step").classList.add("primary");
    $("track").replaceChildren();
    $("numbers").replaceChildren();
    $("calibration").replaceChildren();
    text("seen", done + " of " + total + " " + tests + " known");
    $("rewind").disabled = empty;
    for (let k = 0; k < Math.min(24, total); k++)
      $("track").append(
        make(
          "i",
          k < Math.round((Math.min(24, total) * done) / total) ? "full" : "",
        ),
      );
    const currentStress = local === 10000 && common === 0 && limit === 0;
    text(
      "stress",
      !limit && !local && common === 50000
        ? "Compare " + (split ? "matched" : "separate") + " scales"
        : currentStress
          ? "Restore the starting rules"
          : mode === "device"
            ? "Try 5% scale error"
            : "Try 1% local error · exact target",
    );
    text(
      "limitsHelp",
      split
        ? "Each reading may vary separately, even at the same setting."
        : "Only match cases with a documented common multiplier. Labels alone do not prove a shared error.",
    );
    let desc, lead;
    if (certified) {
      const exactAnswer = rec.excess === "0";
      desc = exactAnswer
        ? "Exact minimum supported"
        : "Within the allowed excess";
      const win = period(small(item.low));
      if (!local && !common && measured && item.low.cmp(measured.low) < 0) {
        const gap = measured.low.sub(item.low);
        lead =
          "Its worst report is " +
          win +
          ". " +
          measured.id +
          ", the closest rival, already reaches " +
          period(small(measured.low)) +
          ". " +
          (total === done
            ? "All listed jobs are complete."
            : "Unseen jobs cannot overturn this choice.");
        clue =
          mode === "fpga"
            ? "The tightest observed gap is " +
              gap.mul(new T.Q(1000)).places(0, "down") +
              " ps, rounded down. "
            : "";
      } else {
        lead =
          "Its worst reported period is " +
          win +
          ". " +
          (exactAnswer
            ? "Every permitted completion and scale assignment preserves the minimum."
            : "The worst excess is at most " +
              pct(rec.limit_needed_ppm) +
              ", within the " +
              pct(limit) +
              " target.");
      }
      status("ok", desc, "Choose " + selected, lead);
      const cap = rec.local_radius;
      clue += cap
        ? cap.inclusive
          ? "The largest safe local error is " +
            pct(cap.max_integer_ppm) +
            " at the current scale setting, in whole ppm."
          : "All allowed local errors pass under these assumptions."
        : "";
      if (why.required.length)
        clue +=
          " The choice depends on matched scales for " +
          new Set(why.required.map((x) => x.job)).size +
          " case codes covering " +
          why.required.length +
          " comparisons.";
      else if (total > done) clue += " Try hiding a highlighted reading.";
      text("titleAudit", "What could change it?");
      if (mode !== "own" && total > done) {
        text(
          "step",
          mode === "fpga" && T.csv(table) === T.csv(T.parse(state.start))
            ? "Reveal 6 audit runs"
            : "Reveal all remaining",
        );
      } else text("step", "Review proof");
    } else {
      if (fixed && item.missing.length) next = [id, item.cheapest.key];
      else if (!fixed && nominal.next) next = nominal.next;
      else if (why.failures?.length && why.effort !== null) {
        const f = why.failures[0];
        next = [f.rival, f.tasks[0].key];
      } else if (!fixed && info.some((x) => x.missing.length)) {
        const possible = info.find((x) => x.missing.length);
        next = [possible.id, possible.cheapest.key];
      }
      if (next) {
        const n = info.find((x) => x.id === next[0]);
        const focus = displayKey(next[1]);
        const label = next[0] + " · " + focus;
        desc =
          mode === "own" ? "A result is still needed" : "More evidence needed";
        lead = "Check " + label + " next. ";
        if (fixed && item.missing.length)
          lead += id + " needs all its results before it can be chosen.";
        else if (rec.unbounded)
          lead +=
            "An incomplete choice or an untested rival leaves the possible loss unbounded.";
        else
          lead +=
            "The current data cannot establish the " +
            pct(limit) +
            " target for " +
            id +
            ".";
        status("wait", desc, "Keep testing", lead);
        text("step", mode === "own" ? "Enter result" : "Reveal next");
        const cut = why.failures
          ?.find((f) => f.rival === next[0])
          ?.tasks?.find((k) => k.key === next[1]);
        if (cut) {
          clue =
            "A reading of at least " +
            exact(cut.threshold) +
            " on " +
            label +
            " would settle this rival for " +
            id +
            ". ";
          clue +=
            why.failures.length > 1
              ? "Other rivals would still need evidence."
              : "A lower reading may require further tests.";
        } else {
          clue = "This job costs " + dollars(n.row.get(next[1]).w) + ". ";
          if (!fixed && !local && !common)
            clue +=
              "The policy asks for the cheapest job on the row with the smallest current lower bound.";
          else
            clue +=
              "This is a proposed next step. A result can help without settling the choice.";
        }
        text("titleAudit", "Why this job?");
      } else {
        const m = rec.limit_needed_ppm;
        desc = "No supported choice";
        const fail = rec.witness_rival_case;
        lead = fail
          ? "Under the stated errors, " +
            fail[0] +
            " can beat " +
            id +
            " by more than the allowed amount when " +
            displayKey(fail[1]) +
            " is unfavorable."
          : "The declared list cannot support this choice.";
        status("warn", desc, "Abstain", lead);
        clue =
          why.effort === null
            ? "At least one blocking rival has no unmeasured job. "
            : "";
        if (m != null)
          clue +=
            "For " +
            id +
            ", " +
            pct(m) +
            " is the smallest sufficient excess in whole ppm. Revisit calibration before changing a target.";
        text("step", "Review proof");
        text("titleAudit", "What blocks the choice?");
      }
    }
    const target = report.minimum_limit_ppm;
    if (!certified && !local && !common && !fixed && nominal.next) {
      line(
        "Best possible effort",
        nominal.best_case_effort + (unitCost ? " jobs" : " units"),
      );
      line(
        "Worst remaining effort",
        nominal.worst_case_effort + (unitCost ? " jobs" : " units"),
      );
    } else {
      line(
        fixed ? "Required excess for " + fixed : "Least sufficient excess",
        pct(target),
      );
      if (certified)
        line("Local error limit", pct(rec.local_radius.max_integer_ppm));
      else if (why.effort !== null && why.effort != null && why.effort > 0)
        line("Favorable cost for " + id, String(why.effort));
      else
        line(
          "Local error limit",
          rec.local_radius
            ? pct(rec.local_radius.max_integer_ppm)
            : "Insufficient at 0%",
        );
    }
    if (!unitCost) line("Known job cost", String(spent));
    text("story", clue);
    const out = $("calibration");
    let count = 0;
    if (why.required)
      for (const link of why.required) {
        out.append(
          make(
            "p",
            "",
            "Keep " +
              displayKey(link.job) +
              " matched between " +
              id +
              " and " +
              link.rival +
              ".",
          ),
        );
        count++;
      }
    if (why.failures)
      for (const f of why.failures) {
        const msg = f.tasks.length
          ? f.tasks
              .map(
                (t) =>
                  displayKey(t.key) +
                  " ≥ " +
                  String(t.threshold) +
                  " (" +
                  dollars(t.w) +
                  ")",
              )
              .join(" or ")
          : "No pending job can close this gap.";
        out.append(make("p", "", f.rival + " · " + msg));
        count++;
      }
    $("links").hidden = !count;
    text(
      "dependency",
      why.failures?.length
        ? "Exact thresholds and requirements"
        : "Required comparisons · " + count,
    );
    if (!count) $("links").open = false;
    $("undo").disabled = !state.history.length;
    graph(info, report, id);
    matrix(report, next, total);
    view = { nominal, report, next, desc };
  }
  function openData() {
    $("paste").value = cache.has("own.own")
      ? T.csv(cache.get("own.own").table)
      : DEMOS.weighted;
    message("parseError");
    $("data").showModal();
  }
  function seeded() {
    const mode = state.mode;
    state.limit = mode === "device" ? 0 : 20100;
    state.local = 0;
    state.common = mode === "device" ? 50000 : 0;
    state.split = mode !== "device";
  }
  for (const b of list("[data-mode]"))
    b.onclick = () => {
      if (b.dataset.mode === "own" && state.mode === "own") {
        openData();
        return;
      }
      activate(b.dataset.mode);
    };
  $("example").onchange = (ev) => activate(state.mode, ev.target.value);
  for (const b of list("dialog .close"))
    b.onclick = () => b.closest("dialog").close();
  for (const id of ["ruleshelp", "help"])
    $(id).onclick = () => $("learn").showModal();
  $("import").onclick = openData;
  $("file").onchange = async () => {
    const f = $("file").files[0];
    if (!f) return;
    try {
      if (f.size > 3000000) throw Error("Keep the file below 3 MB.");
      const str = new TextDecoder("utf-8", { fatal: true }).decode(
        await f.arrayBuffer(),
      );
      T.parse(str);
      $("paste").value = str;
      message("parseError");
    } catch (e) {
      message("parseError", "File was not loaded. " + e.message);
    } finally {
      $("file").value = "";
    }
  };
  $("exampleJob").onclick = () => {
    $("paste").value = DEMOS.weighted;
    message("parseError");
  };
  $("exampleClock").onclick = () => {
    $("paste").value = DEMOS.matched;
    message("parseError");
  };
  $("tableForm").onsubmit = (ev) => {
    ev.preventDefault();
    try {
      const raw = $("paste").value;
      T.parse(raw);
      activate("own", "own", raw);
      $("data").close();
      toast("Table loaded locally. Check the decision rules.");
    } catch (e) {
      message("parseError", e.message);
    }
  };
  $("jobForm").onsubmit = (ev) => {
    ev.preventDefault();
    try {
      const v = T.number($("reading").value.trim());
      change(...entry, v);
      $("entry").close();
      toast("Reading stored in this tab.");
    } catch (e) {
      message("jobError", e.message);
    }
  };
  $("clearJob").onclick = () => {
    change(...entry, null);
    $("entry").close();
  };
  $("fixed").onchange = () => {
    state.fixed = $("fixed").value || null;
    render();
  };
  for (const id of ["limit", "local", "common"]) $(id).oninput = render;
  for (const btn of list("[data-split]"))
    btn.onclick = () => {
      state.split = btn.dataset.split === "yes";
      render();
    };
  $("stress").onclick = () => {
    if (!valid || (state.local === 10000 && !state.common && !state.limit))
      seeded();
    else if (!state.local && state.common === 50000 && !state.limit)
      state.split = !state.split;
    else {
      state.limit = 0;
      state.local = state.mode === "device" ? 0 : 10000;
      state.common = state.mode === "device" ? 50000 : 0;
      state.split = state.mode !== "device";
    }
    for (const k of ["limit", "local", "common"])
      $(k).value = scaleLabel(state[k]);
    render();
  };
  $("undo").onclick = () => {
    if (!state.history.length) return;
    state.table = T.parse(state.history.pop());
    render();
    toast("Previous readings restored.");
  };
  $("reset").onclick = () => {
    activate(state.mode, state.key, null, true);
    toast("Starting table and rules restored.");
  };
  $("rewind").onclick = () => {
    remember();
    for (const row of state.table.values())
      for (const z of row.values()) z.v = null;
    render();
    $("step").focus();
  };
  function openProof() {
    if (!valid) return;
    text("summary", $("title").textContent + ". " + view.desc + ".");
    $("save").showModal();
  }
  $("step").onclick = () => {
    if (!valid) return;
    if (view.next) {
      inspect(...view.next);
      return;
    }
    if (
      state.mode !== "own" &&
      view.report.choice &&
      T.summarize(state.table).done < T.summarize(state.table).total
    ) {
      remember();
      state.table = T.parse(T.csv(state.all));
      render();
      toast(
        "All archived values revealed. Undo returns to the earlier evidence.",
      );
      return;
    }
    openProof();
  };
  $("export").onclick = openProof;
  $("packet").onclick = () => {
    const origin =
      $("provenance").innerText +
      (state.mode === "device"
        ? "\nhttps://doi.org/10.18419/DARUS-5866  https://creativecommons.org/licenses/by/4.0/"
        : "");
    save(
      Packet.create(T, READERS, origin, view.nominal, view.report),
      "timing-proof.zip",
    );
    $("save").close();
    toast("Proof archive prepared.");
  };
  $("csv").onclick = () =>
    save(
      new Blob([T.csv(state.table)], { type: "text/csv;charset=utf-8" }),
      "menu.csv",
    );
  $("offline").onclick = () => {
    save(
      new Blob([original], { type: "text/html;charset=utf-8" }),
      "timing-decisions.html",
    );
    toast(
      "The offline page includes the public examples. Save your own table separately.",
    );
  };
  try {
    activate("fpga");
  } catch (e) {
    message(
      "fatal",
      "Could not load the planner. Reopen the complete offline file.",
    );
    $("workspace").hidden = true;
    throw e;
  }
})();
