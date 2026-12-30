"use strict";
(() => {
  const nt = NextTest;
  function compute(p, withRepair) {
    const doc = nt.engine(p).solve();
    return withRepair && doc.status === "impossible"
      ? Remedies.explore(doc)
      : doc;
  }
  if (typeof document === "undefined") {
    self.onmessage = ({ data }) => {
      try {
        self.postMessage({ doc: compute(data.p, data.repair) });
      } catch (e) {
        self.postMessage({ failure: e.message });
      }
    };
    return;
  }
  const sourceCode = document.currentScript.textContent;
  const el = (id) => document.getElementById(id);
  const put = (id, value) => {
    el(id).textContent = value;
  };
  function write(parent, name, txt, css) {
    const item = document.createElement(name);
    if (txt !== undefined) item.textContent = txt;
    if (css) item.className = css;
    parent.append(item);
    return item;
  }
  function button(parent, caption, css, id, fn) {
    const b = write(parent, "button", caption, css);
    if (id) b.id = id;
    b.type = "button";
    b.onclick = fn;
    return b;
  }
  const number = (x) => Number(x).toLocaleString("en-US");
  function pct(x) {
    const v = String(x).padStart(5, "0"),
      f = v.slice(-4).replace(/0+$/, "");
    return v.slice(0, -4) + (f ? "." + f : "") + "%";
  }
  const bound = (x) => (x === null ? "Unbounded" : pct(x));
  function ratio(v, base) {
    const x = String((BigInt(v) * 1000000000000n) / BigInt(base)).padStart(
      13,
      "0",
    );
    const f = x.slice(-12).replace(/0+$/, "");
    return x.slice(0, -12) + (f ? "." + f : "");
  }
  const label = (p, k) =>
    p.rows[k]
      .slice(0, 2)
      .map((i) => p.names[i])
      .join(" vs ");
  const readDoc = (doc) =>
    doc.format === "sv-remedies-1" ? doc.original : doc;
  let current,
    history = [],
    initial,
    which = "menu",
    worker,
    pending = false,
    serial = 0,
    waiting,
    selected = 0,
    loading = 0;
  const lost = (p) => p.rows.filter((r) => r[4] === "X").length;
  const options = ["limit", "errors", "losses"];
  function fromExample(key) {
    if (key === "large")
      return nt.parse(
        nt.generate("ABCDEFGHIJK".split("").map((a) => "Core " + a)),
        { limit: 40605 },
      );
    return nt.parse(SAMPLES[key === "edge" ? "menu" : key], {
      losses: ["partial", "repeat"].includes(key) ? 1 : 0,
      errors: key === "repeat" ? 1 : 0,
      limit: ["cycle", "edge"].includes(key) ? 20099 : 20100,
    });
  }
  function replaceRun(fn) {
    if (!current || (!history.length && which !== "custom")) return fn();
    waiting = fn;
    el("discard").showModal();
  }
  function stopWorker() {
    if (worker) worker.terminate();
    worker = null;
    serial++;
  }
  function execute(
    p,
    mode = "replace",
    key = which,
    notes = [],
    repair = false,
  ) {
    stopWorker();
    const seq = serial,
      last = current;
    function finish(msg) {
      if (seq !== serial) return;
      stopWorker();
      el("focus").removeAttribute("aria-busy");
      pending = false;
      if (msg.failure) {
        if (last) render();
        put("problem", "Calculation stopped. " + msg.failure);
        return;
      }
      if (mode === "replace") {
        history = [];
        initial = p;
        which = key;
      } else if (mode === "step") history.push(current);
      current = { p, doc: msg.doc, notes };
      selected = readDoc(msg.doc).audit.best;
      render();
      if (mode === "step" || (mode === "replace" && last)) focusCall();
      if (repair) el("summary").scrollIntoView({ block: "nearest" });
    }
    pending = true;
    el("focus").setAttribute("aria-busy", "true");
    put("problem", "");
    for (const b of document.querySelectorAll(
      "main button,header button,main select,main input",
    ))
      b.disabled = true;
    put("tag", repair ? "Checking alternatives…" : "Evaluating the menu…");
    if (last)
      button(el("actions"), "Cancel calculation", "secondary", "cancel", () => {
        stopWorker();
        pending = false;
        el("focus").removeAttribute("aria-busy");
        render();
      });
    let url;
    try {
      url = URL.createObjectURL(
        new Blob([sourceCode], { type: "text/javascript" }),
      );
      worker = new Worker(url);
      worker.onmessage = (e) => finish(e.data);
      worker.onerror = (e) => {
        e.preventDefault();
        fallback();
      };
      worker.postMessage({ p, repair });
    } catch {
      fallback();
    } finally {
      if (url) URL.revokeObjectURL(url);
    }
    function fallback() {
      if (seq !== serial) return;
      if (worker) worker.terminate();
      setTimeout(() => {
        if (seq !== serial) return;
        try {
          finish({ doc: compute(p, repair) });
        } catch (e) {
          finish({ failure: e.message });
        }
      }, 10);
    }
  }
  function focusCall() {
    el("call").tabIndex = -1;
    el("call").focus({ preventScroll: true });
    if (el("focus").getBoundingClientRect().top < 0)
      el("focus").scrollIntoView({ block: "start" });
  }
  function commit(k, z, values) {
    if (pending) return;
    const { p, notes } = current;
    const s = nt.replace(nt.initial(p), k, z);
    if (z === "X" && lost(p) >= p.losses) {
      history.push(current);
      const q = nt.parse(nt.csv({ ...p, losses: p.losses + 1 }, s), {
        ...p,
        losses: p.losses + 1,
      });
      // Keep the original allowance and original loss. No new proof is valid.
      current = { p: { ...q, losses: p.losses }, notes, blocked: true };
      render();
      focusCall();
      return;
    }
    const q = nt.parse(nt.csv(p, s), p);
    execute(q, "step", which, values ? [...notes, { k, z, values }] : notes);
  }
  function serialize(p) {
    return nt.csv({ ...p, losses: Math.max(p.losses, lost(p)) });
  }
  function ranges(holder, k) {
    const { p } = current,
      [a, b, r] = p.rows[k];
    const f = write(holder, "form");
    f.id = "ranges";
    f.hidden = true;
    const limits = [];
    for (const i of [a, b]) {
      const pair = write(f, "div", undefined, "pairinputs");
      write(pair, "span", p.names[i]);
      for (const what of ["Lower", "Upper"]) {
        const label = write(pair, "label", what);
        const box = write(label, "input");
        box.id = "value" + limits.length;
        box.setAttribute("aria-label", p.names[i] + " " + what.toLowerCase());
        box.inputMode = "decimal";
        box.maxLength = 40;
        box.autocomplete = "off";
        box.required = true;
        limits.push(box);
      }
    }
    write(
      f,
      "p",
      "Use simultaneous hard bounds in the same units. Omit units and thousands separators.",
    );
    const output = write(f, "p");
    output.id = "rangeanswer";
    output.setAttribute("role", "status");
    const apply = write(f, "button", "Record result", "secondary");
    apply.id = "record";
    apply.type = "submit";
    function interpret() {
      apply.disabled = true;
      const values = limits.map((x) => x.value);
      if (!values.every(Boolean)) {
        output.textContent = "Enter all four limits.";
        return;
      }
      try {
        const { side, both } = Desk.intervals(values, r);
        if (side === "X") {
          output.textContent =
            "Neither direction is supported. " +
            (lost(p) < p.losses
              ? "Record a loss for this attempt."
              : "A loss would exceed your allowance and stop this plan.");
          apply.textContent = "Record lost test";
        } else {
          const winner = p.names[side === "L" ? a : b];
          output.textContent = both
            ? "Either side fits. The tighter ratio wins. Exact ties go left."
            : "Only " + winner + " is supported.";
          apply.textContent = "Record " + winner;
        }
        apply.disabled = false;
        return { values, side };
      } catch (e) {
        output.textContent = e.message;
      }
    }
    f.oninput = interpret;
    interpret();
    f.onsubmit = (e) => {
      e.preventDefault();
      const reply = interpret();
      if (reply) commit(k, reply.side, reply.values);
    };
    return f;
  }
  function actionCard(d) {
    const { p, blocked } = current,
      t = el("call"),
      holder = el("actions");
    t.replaceChildren();
    holder.replaceChildren();
    const state = blocked ? "blocked" : d.status;
    el("focus").dataset.state = state;
    function ask(title, details) {
      write(t, "h2", title);
      write(t, "p", details);
    }
    if (state === "test") {
      const k = d.tree[d.history].test,
        [a, b, margin, fee] = p.rows[k];
      put(
        "tag",
        "Test " +
          (k + 1) +
          " · " +
          number(fee) +
          (fee === 1 ? " unit" : " units"),
      );
      ask(
        "Which side was reported?",
        "The reported circuit may cost up to " +
          pct(margin) +
          " more than the other. Select it to continue.",
      );
      const choices = write(holder, "div", undefined, "choicegrid");
      for (const [side, i] of [
        ["L", a],
        ["R", b],
      ]) {
        if (side === "R") write(choices, "span", "vs", "versus");
        const item = button(
          choices,
          "",
          "choice",
          side === "L" ? "left" : "right",
          () => commit(k, side),
        );
        const step = d.tree[nt.replace(d.history, k, side)];
        write(item, "span", side === "L" ? "Report left" : "Report right");
        write(item, "b", p.names[i]);
        write(
          item,
          "small",
          Object.hasOwn(step, "choose")
            ? "Then stop with " + p.names[step.choose]
            : "Next · " + label(p, step.test),
        );
      }
      const bar = write(holder, "div", undefined, "options");
      const toggle = button(
        bar,
        "Use measured ranges",
        "plain",
        "manual",
        () => {
          form.hidden = !form.hidden;
          toggle.setAttribute("aria-expanded", String(!form.hidden));
          toggle.textContent = form.hidden
            ? "Use measured ranges"
            : "Hide ranges";
          if (!form.hidden) el("value0").focus();
        },
      );
      toggle.setAttribute("aria-expanded", "false");
      toggle.setAttribute("aria-controls", "ranges");
      button(bar, "Mark lost", "plain", "lost", () => commit(k, "X"));
      const form = ranges(holder, k);
    } else if (state === "choose") {
      put("tag", "Target met");
      const j = d.audit.best;
      ask(
        "Choose " + p.names[j],
        "Worst excess is at most " +
          bound(d.audit.risk[j]) +
          " for a target of " +
          pct(p.limit) +
          ". No more tests are required under the stated assumptions.",
      );
      button(holder, "Inspect the bound", "secondary", "show", () =>
        showEvidence(j),
      );
    } else if (state === "impossible") {
      put("tag", "Abstain");
      ask(
        "No guaranteed choice",
        "Even completing every remaining test can leave all options outside the guarantee. One possible outcome is shown below.",
      );
      if (current.doc.format === "sv-remedies-1")
        button(holder, "Inspect what could change", "secondary", "show", () =>
          el("summary").scrollIntoView({ block: "start" }),
        );
      else
        button(holder, "Find a repair", "secondary", "repair", () =>
          execute(p, "repair", which, current.notes, true),
        );
    } else if (state === "blocked") {
      put("tag", "Abstain");
      ask(
        "Loss allowance exceeded",
        "The lost row is preserved. This plan has no valid guarantee. Save the CSV. Review the assumptions separately before changing any budget.",
      );
      button(holder, "Save interrupted CSV", "secondary", "capture", saveCSV);
    } else {
      put("tag", "Abstain");
      ask(
        "Search incomplete",
        d.reason +
          " The bound for each option still reflects the recorded reports.",
      );
      button(holder, "Inspect current bounds", "secondary", "show", () =>
        showEvidence(d.audit.best),
      );
    }
  }
  function effort(d) {
    const { p } = current,
      box = el("meters");
    box.replaceChildren();
    put("unit", d?.cost !== undefined ? "units" : "");
    if (d?.status === "test") {
      for (const [i, title, value] of [
        [0, "Adaptive plan", d.cost],
        [1, "Fixed panel", d.fixed.cost],
      ]) {
        const row = write(box, "div", undefined, "line");
        write(row, "span", title);
        write(row, "b", number(value), "meter");
        const track = write(box, "div", undefined, "track");
        write(
          track,
          "div",
          undefined,
          i ? "fill secondary" : "fill",
        ).style.width = (value * 100) / d.fixed.cost + "%";
      }
      write(
        box,
        "p",
        "Both values are worst-case minima. Earlier attempts are already paid for.",
      );
    } else
      write(
        box,
        "p",
        {
          choose: "Zero for either plan. Your recorded results are sufficient.",
          impossible:
            "No amount of effort on these rows guarantees the target.",
          blocked: "No valid budget remains under the original assumptions.",
          limited: "The least effort has not been proved.",
        }[d?.status || "blocked"],
      );
    const terms = el("terms");
    terms.replaceChildren();
    for (const [name, v] of [
      ["Target", pct(p.limit)],
      ["Possible mistakes", p.errors],
      ["Losses used", lost(p) + " of " + p.losses],
    ]) {
      const line = write(terms, "div");
      write(line, "dt", name);
      write(line, "dd", v);
    }
  }
  function ledger(d) {
    const { p } = current,
      rows = el("rows");
    const k = d?.status === "test" ? d.tree[d.history].test : -1;
    const paid = p.rows.filter((r) => r[4] !== ".");
    put(
      "context",
      (which === "custom" ? "Local input" : "Example") +
        " · " +
        paid.length +
        " of " +
        p.rows.length +
        " attempted · " +
        number(paid.reduce((t, r) => t + r[3], 0)) +
        " effort spent",
    );
    rows.replaceChildren();
    for (const [i, [a, b, r, c, z]] of p.rows.entries()) {
      const row = write(
        rows,
        "tr",
        undefined,
        i === k ? "current" : z === "." ? "" : "used",
      );
      const last =
        i === k ? "Next" : { ".": "Open", L: "Left", R: "Right", X: "Lost" }[z];
      for (const [j, cell] of [
        String(i + 1).padStart(2, "0"),
        p.names[a],
        p.names[b],
        pct(r),
        number(c),
        last,
      ].entries())
        write(row, "td", cell, j === 3 || j === 4 ? "num" : "");
    }
    if (k >= 0) {
      const table = rows.closest(".table");
      const distance =
        rows.children[k].getBoundingClientRect().top -
        table.getBoundingClientRect().top;
      if (distance < 30 || distance > table.clientHeight - 56)
        table.scrollTop += distance - 56;
    }
    const bounds = el("bounds");
    bounds.replaceChildren();
    if (!d) {
      write(bounds, "p", "Reassess the loss allowance first.");
      return;
    }
    d.audit.risk.forEach((v, i) => {
      const b = button(bounds, "", "", "inspect" + i, () => showEvidence(i));
      write(b, "span", p.names[i]);
      write(b, "span", bound(v) + "  ↘");
    });
  }
  function showEvidence(i) {
    selected = i;
    displayEvidence();
    el("witness").open = true;
    el("witness").scrollIntoView({ block: "nearest" });
  }
  function displayEvidence() {
    const { p, doc } = current,
      d = readDoc(doc),
      place = el("costs");
    place.replaceChildren();
    const pick = p.names[selected];
    function describe(a) {
      const w = a.witness[selected],
        v = a.risk[selected];
      if (!w) {
        write(
          place,
          "p",
          pick + " is guaranteed to tie or beat every other option.",
        );
        return;
      }
      write(
        place,
        "p",
        (v === null
          ? "There is no finite upper bound. This example gives one possible loss."
          : "The bound is " +
            bound(v) +
            ", rounded upward. The following costs attain the exact worst ratio.") +
          " Here " +
          p.names[w.against] +
          " costs one." +
          (w.ignored.length
            ? " Allow mistakes on rows " +
              w.ignored.map((k) => k + 1).join(", ") +
              "."
            : ""),
      );
      const row = write(place, "div", undefined, "values");
      w.values.forEach((x, i) => {
        const part = write(row, "div");
        write(part, "b", p.names[i]);
        write(part, "span", ratio(x, w.scale), "num");
      });
    }
    write(place, "h3", "If you chose " + pick + " now");
    describe(d.audit);
    if (d.status === "impossible") {
      write(place, "h3", "One blocking completion");
      const extra = [...d.completion]
        .map((z, k) =>
          d.history[k] === "."
            ? k + 1 + " " + { L: "left", R: "right", X: "lost" }[z]
            : null,
        )
        .filter(Boolean);
      write(
        place,
        "p",
        extra.length
          ? "Keep the old reports and suppose the open tests return " +
              extra.join(", ") +
              "."
          : "All results are already in.",
      );
      describe(d.final);
    }
    write(
      place,
      "p",
      "Each selection may have its own explanation. These are illustrative ratios, shown to at most 12 decimal places. Exact integers are in the proof.",
    );
    for (let i = 0; i < p.names.length; i++)
      el("inspect" + i).classList.toggle("selected", i === selected);
  }
  function repairs() {
    const { doc } = current;
    el("summary").hidden = doc?.format !== "sv-remedies-1";
    if (el("summary").hidden) return;
    const out = el("options");
    out.replaceChildren();
    for (const [name, description] of Remedies.lines(doc)) {
      const block = write(out, "section");
      write(block, "h3", name);
      write(block, "p", description);
      const key = {
        "Tighter measurements": "cap",
        "One extra comparison": "extra",
        "Different target": "target",
      }[name];
      const alt = doc[key]?.pass;
      if (alt)
        button(block, "Preview changed inputs", "link", "preview" + key, () =>
          editor(alt.problem, true),
        );
    }
  }
  function render() {
    const { p, doc, blocked } = current,
      d = doc ? readDoc(doc) : null;
    for (const b of document.querySelectorAll(
      "main button,header button,main select",
    ))
      b.disabled = false;
    put("problem", "");
    put("goal", pct(p.limit));
    el("example").value = which;
    el("undo").disabled = history.length === 0;
    el("reset").disabled = !history.length;
    el("export").disabled = !!blocked;
    el("witness").hidden = el("trace").hidden = !!blocked;
    actionCard(d);
    effort(d);
    ledger(d);
    repairs();
    el("witness").open = d?.status === "impossible";
    if (!d) return;
    displayEvidence();
    put(
      "command",
      "python3 -IB check.py --limit " +
        p.limit +
        " --errors " +
        p.errors +
        " --losses " +
        p.losses +
        " --notes notes.csv menu.csv proof.json",
    );
    put(
      "panel",
      d.fixed?.tests.length
        ? "The optimal fixed panel uses rows " +
            d.fixed.tests.map((k) => k + 1).join(", ") +
            ". All branch indices inside the JSON start at zero."
        : "Compare the three budgets with your original experiment. Only independently supported bounds justify a decision.",
    );
  }
  function preset(p) {
    el("source").value = serialize(p);
    for (const key of options) el(key).value = p[key];
  }
  function editor(p = current.p, alternate = false) {
    loading++;
    preset(p);
    el("new").hidden = true;
    el("file").value = "";
    put("invalid", "");
    put(
      "inputtitle",
      alternate ? "Preview a new plan" : "Set up an experiment",
    );
    put("apply", alternate ? "Start changed plan" : "Calculate plan");
    el("input").showModal();
  }
  function save(name, data, type) {
    const url = URL.createObjectURL(
      new Blob(Array.isArray(data) ? data : [data], { type }),
    );
    const a = write(document.body, "a");
    a.href = url;
    a.download = name;
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  }
  function saveCSV() {
    save("menu.csv", serialize(current.p), "text/csv");
  }
  el("csv").onclick = saveCSV;
  el("proof").onclick = () =>
    save("proof.json", JSON.stringify(current.doc) + "\n", "application/json");
  el("print").onclick = () => window.print();
  el("export").onclick = () => {
    try {
      const reader = Uint8Array.from(atob(CHECKER), (b) => b.charCodeAt(0));
      save(
        "comparison-kit.zip",
        Desk.kit(current.doc, reader, current.notes),
        "application/zip",
      );
    } catch (e) {
      put("problem", e.message);
    }
  };
  el("undo").onclick = () => {
    if (!history.length || pending) return;
    current = history.pop();
    selected = readDoc(current.doc).audit.best;
    render();
    focusCall();
  };
  el("example").onchange = (e) => {
    const key = e.target.value;
    e.target.value = which;
    replaceRun(() => execute(fromExample(key), "replace", key));
  };
  el("reset").onclick = () => replaceRun(() => execute(initial));
  el("help").onclick = () => el("info").showModal();
  el("open").onclick = el("edit").onclick = () => editor();
  document
    .querySelectorAll(".close")
    .forEach((b) => (b.onclick = () => b.closest("dialog").close()));
  el("confirm").onclick = () => {
    el("discard").close();
    waiting();
  };
  el("create").onclick = () => {
    el("new").hidden = !el("new").hidden;
    if (!el("new").hidden) el("names").focus();
  };
  el("fill").onclick = () => {
    try {
      el("source").value = nt.generate(
        el("names")
          .value.split(/[,\n]/)
          .map((s) => s.trim()),
        el("margin").value,
        el("count").value,
      );
      put("invalid", "");
    } catch (e) {
      put("invalid", e.message);
    }
  };
  el("file").onchange = async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    const seq = ++loading;
    try {
      if (file.size > 32000000) throw Error("Use a file below 32 MB.");
      const raw = await file.text();
      if (seq !== loading) return;
      if (raw.trimStart().startsWith("{"))
        preset(Desk.readProblem(JSON.parse(raw)));
      else {
        if (raw.length > 40000)
          throw Error("Use a menu below 40,001 characters.");
        el("source").value = raw;
      }
      put("invalid", "");
    } catch (e) {
      put("invalid", "Could not read this file. " + e.message);
    } finally {
      el("file").value = "";
    }
  };
  el("entry").onsubmit = (e) => {
    e.preventDefault();
    try {
      const p = nt.parse(
        el("source").value,
        Object.fromEntries(options.map((k) => [k, el(k).value])),
      );
      el("input").close();
      replaceRun(() => execute(p, "replace", "custom"));
    } catch (e) {
      put("invalid", e.message);
    }
  };
  execute(fromExample("menu"));
})();
