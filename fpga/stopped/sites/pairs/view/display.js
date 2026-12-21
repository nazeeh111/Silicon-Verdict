"use strict";
(async function () {
  const $ = (id) => document.getElementById(id);
  const api = PairLab,
    text = (id, t) => {
      $(id).textContent = t;
    };
  const node = (tag, content, cls) => {
    const el = document.createElement(tag);
    if (content !== undefined) el.textContent = content;
    if (cls) el.className = cls;
    return el;
  };
  const count = (n) => n.toLocaleString("en-US");
  const bytes = (b) =>
    Array.from(b, (x) => x.toString(16).padStart(2, "0")).join("");
  const save = (name, mime, body) => {
    const url = URL.createObjectURL(new Blob([body], { type: mime }));
    const tag = document.createElement("a");
    tag.download = name;
    tag.href = url;
    tag.click();
    setTimeout(() => URL.revokeObjectURL(url), 1500);
  };
  try {
    const db = JSON.parse($("payload").textContent);
    if (db.hardware !== false || db.decision !== "HOLD") throw Error("Scope");
    const raw = {},
      books = {};
    for (const mode of api.imageNames) {
      const im = db.designs[mode];
      const compressed = Uint8Array.from(atob(im.compressed), (c) =>
        c.charCodeAt(0),
      );
      const digest = bytes(
        new Uint8Array(await crypto.subtle.digest("SHA-256", compressed)),
      );
      if (
        digest !== im.digest ||
        im.map.length !== 863 ||
        im.statistics.length !== 820
      )
        throw Error("Bad archive");
      const stream = new Blob([compressed])
        .stream()
        .pipeThrough(new DecompressionStream("gzip"));
      raw[mode] = new Uint8Array(await new Response(stream).arrayBuffer());
      if (raw[mode].length !== im.columns * 65536) throw Error("Truncation");
      books[mode] = api.book(im, raw[mode], db.twelve);
    }
    let mode = "four",
      arm = "both",
      key = "diagnose",
      n = 5,
      trace,
      selection = "trace",
      example = "both_miss";
    let mutations = Array(12).fill("ok"),
      preset = 1;
    const im = () => db.designs[mode];
    const src = () => raw[mode];
    const number = (id) => $(id).valueAsNumber;
    function mark(selector, attribute, value) {
      document
        .querySelectorAll(selector)
        .forEach((b) =>
          b.setAttribute(
            "aria-pressed",
            String(b.dataset[attribute] === String(value)),
          ),
        );
    }
    function fill(id, low, high, v) {
      const all = Array.from(
        { length: high - low + 1 },
        (_, i) => new Option("#" + (i + low), String(i + low)),
      );
      $(id).replaceChildren(...all);
      $(id).value = String(v);
    }
    const site = (i) => {
      const [type, x, y, k] = im().labels[i - 1];
      return "#" + i + " · " + type + " " + x + "," + y + "," + k;
    };
    const caseName = (r) => {
      if (!r) return "Healthy";
      return im().map[r][1]
        ? "#" + im().map[r].slice(0, 2).join(" + #")
        : "Site #" + r;
    };
    const seq = () => (+$("start").value == 1 ? trace.active : 0);
    function updateSites() {
      const [left, right] = im().map[trace.index];
      text("firstSite", site(left));
      text("secondSite", site(right));
      text("fromTrace", caseName(trace.active) + " · trace");
      $("fromTrace").disabled = trace.active === 0;
      if (!trace.active) $("start").value = "0";
    }
    function meter(title, value, den) {
      const row = node("div", undefined, "meter"),
        bar = node("i"),
        line = node("em");
      row.append(node("span", title), bar, node("strong", count(value)));
      line.style.width = (value / den) * 100 + "%";
      if (value) line.style.minWidth = "2px";
      bar.append(line);
      return row;
    }
    function paint() {
      const t = trace;
      text("caseId", "Case " + t.active);
      text("status", api.statusWord(t));
      mark("#arms button", "arm", arm);
      $("bits").replaceChildren();
      let errors = 0;
      function line(label, row) {
        const group = node("div", undefined, "bitline");
        group.setAttribute("role", "row");
        if (row === -2) group.id = "index";
        if (row === -1) group.id = "gold";
        const append = (v, r, cls) => {
          const el = node("span", v, cls);
          el.setAttribute("role", r);
          group.append(el);
          return el;
        };
        append(label, "rowheader");
        const val = row < 0 ? t.gold : t.arithmetic[row];
        for (let k = 7; k >= 0; k--) {
          const bit = (val >> k) & 1,
            mismatch = row >= 0 && bit !== ((t.gold >> k) & 1);
          if (mismatch) errors++;
          const el = append(
            row === -2 ? k : bit,
            row === -2 ? "columnheader" : "cell",
            mismatch ? "off" : bit ? "one" : "",
          );
          if (mismatch)
            el.setAttribute("aria-label", bit + ", differs from expected");
        }
        append(
          row === -2 ? "DEC" : val,
          row === -2 ? "columnheader" : "cell",
          row >= 0 && val !== t.gold ? "changed" : "",
        );
        $("bits").append(group);
      }
      line("Bit", -2);
      line("Expect", -1);
      for (let j = 0; j < 8; j++) line("Lane " + (j + 1), j);
      text("bitCount", errors + " of 64 bits differ");
      for (const [i, name, expected] of [
        [8, "echoA", t.a],
        [9, "echoB", 255 - t.a],
      ]) {
        const same = t.bytes[i] === expected;
        text(name, t.bytes[i] + (same ? " · Pass" : " · Expected " + expected));
        $(name).classList.toggle("alert", !same);
      }
      text("full", t.wrong ? t.wrong + " wrong" : "8 correct");
      $("full").classList.toggle("alert", !!t.wrong);
      const phrase = t.missed
        ? "Both echoes match and the eight circuits agree. Comparing with the reference catches the error."
        : t.cancelled
          ? "Each intervention changes the result when applied alone. Enabling both restores all eight expected bytes."
          : !t.wrong
            ? "This vector cannot distinguish the selected condition from a healthy arithmetic response."
            : t.unanimous
              ? "A vote alone accepts the wrong value. At least one echo disagrees with its expected value."
              : "A vote sees conflicting answers. The reference identifies each wrong lane.";
      text(
        "story",
        "At A = " +
          t.a +
          " and Q = " +
          t.q +
          ", the correct byte is " +
          t.gold +
          ". " +
          phrase,
      );
      const a = im().statistics[t.index - 43];
      text("pairTitle", "Both sites on · 65,536 inputs");
      $("bars").replaceChildren(
        ...[
          "Any wrong lane",
          "Equal and wrong",
          "Both echoes miss",
          "Changes cancel",
        ].map((label, i) => meter(label, a[i], 65536)),
      );
      text(
        "scopeCount",
        "Both echoes miss " +
          count(im().totals.both_miss) +
          " unanimous errors across all 820 pairs on the " +
          api.title(mode).toLowerCase() +
          " image. Interventions are deliberate.",
      );
      updateSites();
      text(
        "source",
        api.title(mode) +
          " configuration · " +
          im().codes.length +
          " distinct arithmetic classes. The two compressed stores expand to 1,131,151,360 simulated bytes in acquisition order.",
      );
    }
    function seek(label, preserve = false) {
      example = label;
      const [j, x] = im().examples[label];
      const [left, right] = im().map[j];
      fill("left", 1, 40, left);
      fill("right", left + 1, 41, right);
      $("a").value = $("aSlide").value = x % 256;
      $("q").value = $("qSlide").value = x >> 8;
      if (!preserve) arm = "both";
      choose(false);
    }
    function choose(manual = true) {
      if (manual) example = "manual";
      $("example").value = example;
      let left = Number($("left").value),
        right = Number($("right").value);
      if (right <= left) right = left + 1;
      trace = api.sample(
        im(),
        src(),
        api.pair(left, right),
        number("a"),
        number("q"),
        arm,
      );
      paint();
    }
    function choosePanel(which) {
      mark(".tools button", "panel", which);
      selection = which;
      for (const k of ["trace", "budget", "recover"]) $(k).hidden = k !== which;
      if (which === "budget") budget();
      if (which === "recover") setPreset(preset === null ? 1 : preset);
    }
    function budget() {
      const state = api.costs(key, n);
      const probes = api.program(db.plans, key, n);
      mark("#policy button", "order", key);
      $("steps").value = n;
      $("minus").disabled = n === 1;
      $("plus").disabled = n === 32768;
      mark("#stops button", "n", n);
      Array.from($("order").children).forEach((btn, j) => {
        btn.classList.toggle("done", j < n);
        btn.setAttribute("aria-pressed", String(j + 1 === n));
        const v = db.plans[key][j];
        btn.querySelector("b").textContent = v;
        btn.setAttribute("aria-label", "Stop at " + (j + 1) + ", input " + v);
      });
      const last = probes[n - 1];
      text(
        "actualProbe",
        "Last input " +
          last +
          " · A = " +
          (last & 255) +
          ", Q = " +
          (last >> 8),
      );
      text("kCount", count(n) + " " + (n === 1 ? "input" : "inputs"));
      text(
        "stopState",
        state.distance
          ? "All response classes separate."
          : state.detected
            ? "Every detectable fault is caught. Some classes still tie."
            : "Some changed responses still look healthy.",
      );
      text("minimum", count(state.distance));
      text("losses", state.losses === null ? "—" : count(state.losses));
      text("bad", state.bad === null ? "—" : count(state.bad));
    }
    let inspected = 0;
    function inspectWord(i) {
      inspected = i;
      const cells = Array.from($("symbols").children);
      cells.forEach((button, k) =>
        button.setAttribute("data-selected", String(k === i)),
      );
      text("symbolInfo", "Input " + db.twelve[i] + " · " + cells[i].title);
    }
    function setPreset(k) {
      const r = api.nearest(books[mode], seq());
      preset = k;
      inspected = r.positions[0];
      mutations = Array(12).fill("ok");
      r.positions
        .slice(0, k <= 2 ? k : k - 1)
        .forEach((j) => (mutations[j] = k <= 2 ? "swap" : "lost"));
      recover();
    }
    function recover() {
      const r = api.challenge(books[mode], seq(), mutations);
      mark("#presets button", "preset", preset);
      Array.from($("symbols").children).forEach((el, i) => {
        const has = r.positions.includes(i),
          state = mutations[i];
        const name =
          state === "lost"
            ? "Lost"
            : state === "swap"
              ? "Rival"
              : has
                ? "Original"
                : "Same";
        el.className = state === "ok" && !has ? "equal" : state;
        el.querySelector("span").textContent = name;
        el.setAttribute(
          "aria-label",
          "Input " +
            db.twelve[i] +
            ", " +
            name +
            ". Change the received symbol.",
        );
        el.title =
          "Original " +
          r.own.words[i] +
          " · rival " +
          r.rival.words[i] +
          " · received " +
          (r.seen[i] || "erased");
      });
      inspectWord(inspected);
      text("sent", "Class " + r.own.id);
      text("rival", "Class " + r.rival.id);
      text("received", r.picked ? "Class " + r.picked.id : "Abstain");
      const clean = r.picked === r.own;
      $("outcome").className =
        clean && r.guarantee ? "" : r.picked && !clean ? "error" : "hold";
      text(
        "correction",
        !r.picked
          ? "No class satisfies the error limits."
          : !clean
            ? "The decoder selected the wrong class."
            : r.guarantee
              ? "The original class is recovered."
              : "A match outside the guarantee.",
      );
      text(
        "explain",
        r.changed +
          " changed, " +
          r.s +
          " lost. " +
          (r.guarantee
            ? "Twice the changes plus the losses is below three."
            : "This exceeds the guaranteed limit.") +
          " The two example classes differ at " +
          r.distance +
          " of the twelve inputs.",
      );
      const descriptors = r.own.members.map(caseName);
      text(
        "aliases",
        "Class " +
          r.own.id +
          " contains " +
          descriptors.length +
          (descriptors.length === 1
            ? " condition."
            : " conditions with identical arithmetic on all 65,536 inputs."),
      );
      text("members", descriptors.join(" · "));
    }
    $("controls").addEventListener("submit", (e) => e.preventDefault());
    document.querySelectorAll("[data-id]").forEach((btn) =>
      btn.addEventListener("click", () => {
        const next = btn.dataset.id;
        if (next === mode) return;
        mode = next;
        mark("[data-id]", "id", mode);
        if (example === "manual") choose();
        else seek(example, true);
        if (selection === "recover") setPreset(preset ?? 1);
      }),
    );
    for (const id of ["a", "q"]) {
      const numeric = $(id),
        slide = $(id + "Slide");
      slide.addEventListener("input", () => {
        numeric.value = slide.value;
        choose();
      });
      numeric.addEventListener("input", () => {
        if (numeric.validity.valid) {
          slide.value = numeric.value;
          choose();
        }
      });
      numeric.addEventListener("change", () => {
        if (!numeric.validity.valid) numeric.value = slide.value;
        choose();
      });
    }
    $("left").addEventListener("change", () => {
      const first = Number($("left").value);
      fill(
        "right",
        first + 1,
        41,
        Math.max(first + 1, Number($("right").value)),
      );
      choose();
    });
    $("right").addEventListener("change", () => choose());
    $("example").addEventListener("change", () => seek($("example").value));
    document.querySelectorAll("[data-arm]").forEach((btn) =>
      btn.addEventListener("click", () => {
        arm = btn.dataset.arm;
        choose(false);
      }),
    );
    document
      .querySelectorAll("[data-panel]")
      .forEach((btn) =>
        btn.addEventListener("click", () => choosePanel(btn.dataset.panel)),
      );
    document.querySelectorAll("[data-order]").forEach((btn) =>
      btn.addEventListener("click", () => {
        key = btn.dataset.order;
        budget();
      }),
    );
    $("steps").addEventListener("input", () => {
      if ($("steps").validity.valid) {
        n = number("steps");
        budget();
      }
    });
    $("steps").addEventListener("change", budget);
    $("minus").addEventListener("click", () => {
      n = Math.max(1, n - 1);
      budget();
    });
    $("plus").addEventListener("click", () => {
      n = Math.min(32768, n + 1);
      budget();
    });
    document.querySelectorAll("[data-n]").forEach((btn) =>
      btn.addEventListener("click", () => {
        n = Number(btn.dataset.n);
        budget();
      }),
    );
    document
      .querySelectorAll("[data-preset]")
      .forEach((btn) =>
        btn.addEventListener("click", () =>
          setPreset(Number(btn.dataset.preset)),
        ),
      );
    $("start").addEventListener("change", () => setPreset(preset ?? 1));
    for (let i = 0; i < 12; i++) {
      const btn = node("button");
      btn.append(node("small", "Step " + (i + 1)), node("b", ""));
      btn.addEventListener("click", () => {
        n = i + 1;
        budget();
      });
      $("order").append(btn);
      const cell = node("button");
      cell.append(
        node("small", "A"),
        node("b", db.twelve[i]),
        node("span", ""),
      );
      cell.addEventListener("focus", () => inspectWord(i));
      cell.addEventListener("click", () => {
        inspected = i;
        const ok = api.nearest(books[mode], seq()).positions.includes(i);
        mutations[i] =
          mutations[i] === "ok"
            ? ok
              ? "swap"
              : "lost"
            : mutations[i] === "swap"
              ? "lost"
              : "ok";
        preset = null;
        recover();
      });
      $("symbols").append(cell);
    }
    $("save").addEventListener("click", () => {
      const report = {
        model: "functional simulation",
        physical: false,
        decision: "HOLD",
        mode,
        ...trace,
        stream_sha256: im().samples,
        study: db.study,
      };
      save(
        "response-" + mode + "-" + trace.active + ".json",
        "application/json",
        JSON.stringify(report, null, 2) + "\n",
      );
    });
    $("schedule").addEventListener("click", () =>
      save(
        "schedule-" + key + "-" + n + ".csv",
        "text/csv",
        api.download(db.plans, key, n),
      ),
    );
    function enter(active) {
      $("start").value = String(active);
      preset = 1;
      choosePanel("recover");
      document.querySelector('[data-panel="recover"]').focus();
    }
    $("usePair").addEventListener("click", () => enter(trace.active ? 1 : 0));
    $("twelve").addEventListener("click", () => enter(0));
    seek(example);
    choosePanel("trace");
    $("load").hidden = true;
    $("app").hidden = false;
  } catch (e) {
    text(
      "load",
      "The embedded data could not be checked. Try a recent browser with gzip and Web Crypto support, or use the proof link above.",
    );
    console.error(e);
  }
})();
