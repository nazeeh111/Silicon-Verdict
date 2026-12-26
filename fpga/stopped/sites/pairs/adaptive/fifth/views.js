"use strict";
(() => {
  const $ = (id) => document.getElementById(id);
  const asText = (id, content) => ($(id).textContent = content);
  const asHTML = (id, content) => ($(id).innerHTML = content);
  const show = (id, on) => ($(id).hidden = !on);
  const comma = (n) => n.toLocaleString("en-US");
  const disabled = (id, on) => ($(id).disabled = on);
  const labelOf = (m) => (m === "four" ? "First" : "Exchange");
  const wireAddress = [6, 7, 8, 9, 10, 11, 12, 13];
  const names = {
    probe: [
      "The fifth probe",
      "Three cases passed four one-edge checks. A longer check caught one. Input 266 caught all three.",
    ],
    frames: [
      "Serial frames",
      "Compare a single edge with the slow sequence. Each recorded transaction contains 296 wire bytes.",
    ],
    coverage: [
      "Coverage",
      "Compare the same probe budget on two remapped images. A transcript can be unique, tied or unsupported.",
    ],
    sequence: [
      "Calibrated sequence",
      "Run one fixed order across four dictionaries. Introduce a known loss or a wrong eight-byte word.",
    ],
  };
  const titles = {
    joint: "Joint policy",
    healthy: "Healthy first",
    greedy: "Greedy",
    order: "Ordered list",
    short: "Short list",
    protected: "Protected list",
  };
  const command = ["Reset", "Preload", "Hold", "Arithmetic"];
  const state = {
    view: "probe",
    x: 266,
    fault: 0,
    byte: 0,
    frame: 7,
    cap: 5,
    wireX: 266,
    stage: 0,
    siteIDs: "macos",
    cls: 19,
    where: 3,
  };
  let api, data, download;
  const hex = (n) => api.byte(n);
  const asBits = (n) => n.toString(2).padStart(8, "0").split("");
  const bitsLabel = (arr) => (arr.length > 1 ? "Sites " + arr.join(" + ") : "Site " + arr[0]);
  const caseLabel = (i) => bitsLabel(data.cases[i][state.siteIDs]);
  const probeName = (x) => "Input " + x + ", A " + (x & 255) + ", Q " + (x >>> 8);
  const str = (a) => '<span class="mono">' + a + "</span>";
  function buttons(id, values) {
    asHTML(
      id,
      values
        .map(
          (n) =>
            '<button type="button" data-choice="' + n + '" aria-pressed="false">' + n + "</button>",
        )
        .join(""),
    );
  }
  function selected(id, value) {
    for (const button of $(id).querySelectorAll("button")) {
      button.setAttribute("aria-pressed", +button.dataset.choice === value);
    }
  }
  function status(message) {
    asText("message", message);
    show("message", !!message);
  }
  function openTab(view) {
    if (!Object.hasOwn(names, view)) return;
    state.view = view;
    disabled("download", false);
    $("operand").value = state.x & 255;
    $("prior").value = state.x >>> 8;
    if (view === "frames") {
      state.wireX = data.steps.includes(state.x) ? state.x : state.wireX;
      state.frame = 7;
    }
    for (const id of Object.keys(names)) show(id, id === view);
    for (const button of $("rail").querySelectorAll("button"))
      button.setAttribute("aria-pressed", button.dataset.view === view);
    asText("title", names[view][0]);
    asText("finding", names[view][1]);
    document.title = names[view][0] + " · Silicon Verdict";
    status("");
    ({
      probe: renderProbe,
      frames: renderFrames,
      coverage: renderCoverage,
      sequence: renderSequence,
    })[view]();
    window.scrollTo(0, 0);
  }
  function input(x) {
    state.x = x;
    $("operand").value = String(x & 255);
    $("prior").value = String(x >>> 8);
    if (data.steps.includes(x)) state.wireX = x;
    status("");
    disabled("download", false);
    renderProbe();
  }
  function renderProbe() {
    const { x, a, q, y, clean, rows, count } = api.read(state.x);
    selected("saved", x);
    asText(
      "equation",
      "Address " + comma(x) + " · (21 × " + a + " + 25 × " + q + ") mod 256 = " + y,
    );
    asHTML("exposed", "<strong>" + count + "/3</strong> exposed");
    const top =
      '<div class="row"><span>Source</span>' +
      wireAddress.map((n) => "<b>" + n + "</b>").join("") +
      "</div>";
    const good =
      '<div class="row"><span>Healthy<small>Both images</small></span>' +
      clean
        .slice(0, 8)
        .map((v) => '<span class="word">' + hex(v) + "</span>")
        .join("") +
      "</div>";
    const actual = rows
      .map((r, i) => {
        const t = data.cases[i];
        const short = bitsLabel(t[state.siteIDs]);
        return (
          '<div class="row"><span>' +
          '<span class="noun">' +
          (t[state.siteIDs].length > 1 ? "Sites " : "Site ") +
          "</span>" +
          t[state.siteIDs].join(" + ") +
          "<small>" +
          labelOf(t.mode) +
          "</small></span>" +
          r
            .slice(0, 8)
            .map((v, k) => {
              const active = i === state.fault && k === state.byte,
                changed = v !== y;
              const title =
                short +
                ", lane " +
                (6 + k) +
                ", " +
                hex(v) +
                (changed ? ", changed from " + hex(y) : ", unchanged");
              return (
                '<button class="word' +
                (changed ? " changed" : "") +
                '" data-fault="' +
                i +
                '" data-byte="' +
                k +
                '" aria-label="' +
                title +
                '" aria-pressed="' +
                active +
                '" title="' +
                title +
                '">' +
                hex(v) +
                "</button>"
              );
            })
            .join("") +
          "</div>"
        );
      })
      .join("");
    asHTML("matrix", top + good + actual);
    const available = data.steps.includes(state.x);
    show("toFrames", available);
    show("noFrames", !available);
    const v = rows[state.fault][state.byte],
      delta = v ^ y;
    const pos = asBits(delta).flatMap((bit, i) => (bit === "1" ? [7 - i] : []));
    function bitRow(c) {
      return asBits(c)
        .map((b, j) => '<b class="' + (pos.includes(7 - j) ? "changed" : "") + '">' + b + "</b>")
        .join("");
    }
    asHTML(
      "bits",
      '<div class="line"><h3>Lane ' +
        (state.byte + 6) +
        " · " +
        caseLabel(state.fault) +
        "</h3>" +
        str(hex(y) + " → " + hex(v)) +
        "</div>" +
        '<div class="bits"><span>Bit</span>' +
        [7, 6, 5, 4, 3, 2, 1, 0].map((i) => "<i>" + i + "</i>").join("") +
        "<span>Healthy</span>" +
        bitRow(y) +
        "<span>Observed</span>" +
        bitRow(v) +
        '</div><p class="hint">' +
        (pos.length
          ? "Changed " + (pos.length === 1 ? "bit " : "bits ") + pos.join(", ") + "."
          : "This byte matches healthy arithmetic.") +
        " Select any trial byte to inspect its bits.</p>",
    );
    drawMap(a, q);
    download = () => [
      [
        "address",
        "A",
        "Q",
        "configuration",
        "route_numbering",
        "sites",
        ...wireAddress.map((v) => "lane_" + v + "_hex"),
        "echo_0_hex",
        "echo_5_hex",
        "serial_capture",
      ],
      ...[clean, ...rows].map((v, i) => [
        x,
        a,
        q,
        i ? data.cases[i - 1].mode : "both",
        state.siteIDs,
        i ? data.cases[i - 1][state.siteIDs].join("+") : "healthy",
        ...v.map(hex),
        available,
      ]),
    ];
  }
  let cachedQ = -1;
  function drawMap(a, q) {
    const container = $("map");
    const pos = (k) => [20 + 20 * (k & 15), 20 + 20 * (k >>> 4)];
    if (cachedQ !== q) {
      let html = '<svg viewBox="0 0 340 340" aria-hidden="true" focusable="false">';
      let total = 0;
      for (let j = 0; j < 16; j++) {
        const label = j.toString(16).toUpperCase(),
          n = 29 + 20 * j;
        html +=
          '<text x="' +
          n +
          '" y="8">' +
          label +
          '</text><text x="8" y="' +
          n +
          '">' +
          label +
          "</text>";
      }
      for (let k = 0; k < 256; k++) {
        const [x, y] = pos(k),
          t = api.read(256 * q + k).count;
        if (t === 3) total++;
        html +=
          '<rect class="cell" x="' +
          x +
          '" y="' +
          y +
          '" width="18" height="18" rx="2" data-a="' +
          k +
          '" data-count="' +
          t +
          '"><title>A ' +
          k +
          " · " +
          t +
          " exposed</title></rect>";
      }
      container.innerHTML =
        html +
        '<g id="marker" pointer-events="none"><rect width="18" height="18" rx="2" class="ring"/><rect x="2" y="2" width="14" height="14" rx="1" class="inner"/></g></svg>';
      asText("mapCaption", "At Q = " + q + ", " + total + " of 256 values expose all three.");
      cachedQ = q;
    }
    asText("spot", "A = 0x" + hex(a));
    $("marker").setAttribute("transform", "translate(" + pos(a).join(" ") + ")");
    container.setAttribute("aria-valuenow", a);
    container.setAttribute("aria-valuetext", a + ", exposes " + api.read(state.x).count + " of 3");
  }

  function renderFrames() {
    const x = state.wireX;
    asHTML(
      "fault",
      data.cases
        .map(
          (r, j) =>
            '<option value="' +
            j +
            '">' +
            labelOf(r.mode) +
            " · " +
            caseLabel(j) +
            " (" +
            (state.siteIDs === "macos" ? "macOS" : "Linux") +
            ")</option>",
        )
        .join(""),
    );
    $("fault").value = String(state.fault);
    selected("savedFrames", x);
    $("capture").value = String(state.stage);
    const frames = api.replies(state.fault, x, state.stage);
    const stop = api.firstStop(state.fault);
    const trial = state.stage ? 4 * data.steps.indexOf(x) + state.stage : null;
    const phase = state.stage === 0 ? "isolated" : state.stage === 4 ? "repeat" : "slow";
    const fate = !trial
      ? "separate series"
      : trial > stop.ordinal
        ? "after stop"
        : trial === stop.ordinal
          ? "first rejection"
          : "before stop";
    asText(
      "stopLead",
      "First failed slow trial at input " +
        stop.x +
        " after " +
        stop.stage +
        " " +
        (stop.stage === 1 ? "edge" : "edges") +
        ".",
    );
    asText(
      "stopNote",
      trial && trial > stop.ordinal
        ? "This transaction came after the required stop. It ran only in simulation."
        : trial === stop.ordinal
          ? "Stop here. All later transactions belong only to simulation."
          : "The slow test checks one, two and three edges with a new reset each time.",
    );
    $("goStop").disabled = trial === stop.ordinal && state.frame === 7;
    const record = api.read(x);
    const mismatch = frames.some((f) => f.differences.length);
    asText("strict", mismatch ? "Trial rejected" : "Trial passed");
    asText(
      "wireSummary",
      "A = " +
        record.a +
        " · Q = " +
        record.q +
        " · " +
        (mismatch ? "A reply differs from healthy." : "All eight frames match healthy."),
    );
    const frameName = (i) => command[i >>> 1] + " · " + (i % 2 ? "SEAL" : "ARM");
    asHTML(
      "framesList",
      frames
        .map((f, j) => {
          const k = f.differences.length;
          return (
            '<button class="frame" data-frame="' +
            j +
            '" aria-pressed="' +
            (j === state.frame) +
            '"><span>' +
            (j + 1) +
            "</span><span>" +
            frameName(j) +
            "</span><span>" +
            hex(f.tx[3]) +
            " " +
            hex(f.tx[4]) +
            '</span><span class="' +
            (k ? "diff" : "") +
            '">' +
            (k ? k + " differ" : "Identical") +
            "</span></button>"
          );
        })
        .join(""),
    );
    const picked = frames[state.frame];
    asText("chosenFrame", frameName(state.frame));
    asText("crc", picked.ok ? "CRC valid" : "Check failed");
    function draw(items, start) {
      const here = Array.from(items, (v, j) => {
        const changed = picked.differences.includes(start + j);
        const title =
          "Offset " +
          j +
          " · " +
          hex(v) +
          (changed ? " · expected " + hex(picked.clean[start + j]) : "");
        return (
          '<span class="token' +
          (changed ? " changed" : "") +
          '" aria-label="' +
          title +
          '" title="' +
          title +
          '">' +
          hex(v) +
          "</span>"
        );
      }).join("");
      return (
        '<div class="byteArray">' +
        [0, 1, 2, 3, 4, 5, 6, 7].map((j) => '<span class="tokenhead">+' + j + "</span>").join("") +
        here +
        "</div>"
      );
    }
    const changes = picked.differences.map(
      (n) =>
        (n >= 8 ? "RX " + (n - 8) : "TX " + n) +
        " · " +
        hex(picked.clean[n]) +
        " → " +
        hex(n >= 8 ? picked.rx[n - 8] : picked.tx[n]),
    );
    asHTML(
      "bytes",
      "<h3>Request · 8 bytes</h3>" +
        draw(picked.tx, 0) +
        "<h3>Reply · 29 bytes</h3>" +
        draw(picked.rx, 8) +
        '<p class="mono">' +
        (changes.length ? changes.join("<br>") : "No changed bytes") +
        "</p>",
    );
    download = () => [
      [
        "image",
        "site_numbering",
        "sites",
        "address",
        "recording",
        "edges",
        "series_order",
        "stop_status",
        "frame",
        "direction",
        "offset",
        "healthy_hex",
        "observed_hex",
        "equal",
      ],
      ...frames.flatMap((r, k) =>
        [...r.tx, ...r.rx].map((v, n) => [
          data.cases[state.fault].mode,
          state.siteIDs,
          data.cases[state.fault][state.siteIDs].join("+"),
          x,
          phase,
          api.width[state.stage],
          trial || data.steps.indexOf(x) + 1,
          fate,
          k + 1,
          n < 8 ? "TX" : "RX",
          n < 8 ? n : n - 8,
          hex(r.clean[n]),
          hex(v),
          r.clean[n] === v,
        ]),
      ),
    ];
  }
  function renderCoverage() {
    const mode = $("image").value;
    const unit = +$("unit").value;
    const pop = unit ? "labels" : "classes";
    const { rows, extended } = api.coverage(mode, unit, state.cap);
    selected("budget", state.cap);
    const n = rows[0].n;
    asText("denominator", comma(n) + " " + pop + " · up to " + state.cap + " probes");
    const labels = ["Unique", "Tied", "Unsupported", "Total probes"];
    let content =
      '<div class="comparison labels"><span>Method</span><span>Outcome</span>' +
      labels.map((t) => "<b>" + t + "</b>").join("") +
      "</div>";
    for (const [i, r] of rows.entries()) {
      const color = ['data-count="3"', 'data-count="1"', 'class="stripe"'];
      content +=
        '<div class="comparison" data-key="' +
        r.key +
        '"><div class="name">' +
        titles[r.key] +
        "<small>" +
        (i < 3 ? "Adaptive" : "Fixed") +
        "</small></div>" +
        '<div class="bar" aria-hidden="true">' +
        [r.unique, r.tied, r.missing]
          .map((v, j) => "<span " + color[j] + ' style="width:' + (v / r.n) * 100 + '%"></span>')
          .join("") +
        "</div>" +
        [r.unique, r.tied, r.missing, r.cost]
          .map(
            (v, j) =>
              '<span class="amount" aria-label="' +
              labels[j] +
              " " +
              v +
              '"><i>' +
              labels[j] +
              "</i>" +
              comma(v) +
              "</span>",
          )
          .join("") +
        "</div>";
    }
    asHTML("coverageTable", content);
    const best = Math.max(...rows.map((r) => r.unique));
    const winners = rows.filter((r) => r.unique === best).map((r) => titles[r.key]);
    asHTML(
      "coverageNote",
      "<p><strong>" +
        comma(best) +
        " / " +
        comma(n) +
        "</strong> " +
        pop +
        " with a unique transcript at this cap · " +
        winners.join(" and ") +
        "</p>" +
        '<p class="hint">With a separate eight-probe budget, the protected list separates ' +
        comma(extended.unique) +
        " of " +
        comma(n) +
        " " +
        pop +
        " using " +
        comma(extended.cost) +
        " probes.</p>",
    );
    download = () => [
      ["image", "weighting", "policy", "cap", "unique", "tied", "unsupported", "probes", "open"],
      ...[...rows, extended].map((r) => [
        mode,
        pop,
        r.key,
        r.limit,
        r.unique,
        r.tied,
        r.missing,
        r.cost,
        r.open,
      ]),
    ];
  }
  function renderSequence() {
    const name = $("bank").value,
      test = $("scenario").value;
    const book = data.books[name];
    const many = book.groups.length;
    const length = test === "double" ? 12 : data.limits[test];
    const positional = ["wrong", "loss"].includes(test);
    disabled("where", !positional);
    disabled("sample", test === "double");
    $("sample").max = many - 1;
    state.cls = Math.max(0, Math.min(many - 1, state.cls));
    if (positional) state.where = Math.min(length - 1, state.where);
    const where = positional ? state.where : 0;
    asHTML(
      "where",
      positional
        ? Array.from(
            { length },
            (_, j) => '<option value="' + j + '">' + (j + 1) + "</option>",
          ).join("")
        : '<option value="0">Auto</option>',
    );
    $("where").value = String(where);
    const d = api.demonstrate(name, state.cls, test, where);
    $("sample").value = String(d.k);
    asText("sequenceCap", length + " probes · " + many + " classes");
    const head =
      '<div class="codeRow caption"><span>Step</span><span>Input</span><span>A</span><span>Q</span><span class="reference">Reference</span><span>Received</span></div>';
    asHTML(
      "codes",
      head +
        d.observed
          .map((word, i) => {
            const x = data.schedule[i];
            const changed = word !== d.reference[i];
            const original = d.reference[i];
            return (
              '<div class="codeRow"><span>' +
              (i + 1) +
              "</span><span>" +
              x +
              "</span><span>" +
              (x & 255) +
              "</span><span>" +
              (x >>> 8) +
              '</span><span class="reference">' +
              original +
              '</span><span class="observed' +
              (changed ? " changed" : "") +
              '" title="Reference ' +
              original +
              '">' +
              (word === null ? "Erasure" : word) +
              "</span></div>"
            );
          })
          .join(""),
    );
    const ok = d.answer === d.k;
    const detectable = !d.compatible.includes(0);
    const take =
      test === "detect"
        ? detectable
          ? "Different function"
          : "Healthy function"
        : d.answer === null
          ? "Abstain"
          : ok
            ? "Class " + d.answer
            : "Wrong class " + d.answer;
    const selected = test === "detect" ? d.k : d.answer;
    let explanation = "";
    if (test === "detect")
      explanation =
        d.compatible.length +
        " compatible " +
        (d.compatible.length === 1 ? "class." : "classes.") +
        " Only detection is guaranteed here.";
    else if (test === "double")
      explanation =
        "Class " +
        d.k +
        " was sent. Words " +
        book.stress.changed_steps.join(" and ") +
        " were replaced. The decoder accepts class " +
        d.answer +
        " because it lies one word away.";
    else if (test === "clean")
      explanation = "All six input responses agree with this dictionary entry.";
    else if (test === "loss")
      explanation =
        "Step " + (where + 1) + " is withheld. Seven received words determine the class.";
    else
      explanation =
        "Step " +
        (where + 1) +
        " is changed. Only one dictionary entry lies within a distance of one word.";
    let result =
      '<h3 class="' +
      (ok && test !== "detect" ? "positive" : "") +
      '">' +
      take +
      "</h3><p>" +
      explanation +
      "</p>";
    if (selected !== null) {
      const aliases = book.groups[selected];
      const list = aliases
        .map(([a, b]) => (a ? (b ? "(" + a + ", " + b + ")" : "Site " + a) : "No inversion"))
        .join(" · ");
      result +=
        '<p class="hint">' +
        (test === "detect" ? "Source" : "Decoded") +
        " class " +
        selected +
        " · " +
        aliases.length +
        (aliases.length === 1 ? " label" : " labels") +
        '</p><div class="aliases">' +
        list +
        "</div>";
    }
    if (test === "double") result += '<p class="hint">This exceeds the one-word guarantee.</p>';
    asHTML("decision", result);
    download = () => [
      [
        "dictionary",
        "source",
        "test",
        "step",
        "input",
        "A",
        "Q",
        "expected_word_hex",
        "observed_word_hex",
        "nearest_distance",
        "decoded_class_or_status",
      ],
      ...d.observed.map((v, k) => [
        name,
        d.k,
        test,
        k + 1,
        data.schedule[k],
        data.schedule[k] & 255,
        data.schedule[k] >>> 8,
        d.reference[k],
        v === null ? "erasure" : v,
        d.nearest,
        test === "detect" ? take : d.answer === null ? "abstain" : d.answer,
      ]),
    ];
  }

  function save() {
    if (!download || $("download").disabled) return;
    const escape = (value) => '"' + String(value).replaceAll('"', '""') + '"';
    const csv =
      download()
        .map((row) => row.map(escape).join(","))
        .join("\r\n") + "\r\n";
    const link = document.createElement("a");
    const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
    link.href = url;
    link.download = "digital-" + state.view + ".csv";
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
  }
  function bind() {
    buttons("saved", data.steps);
    buttons("savedFrames", data.steps);
    buttons("budget", [1, 2, 3, 4, 5]);
    $("download").addEventListener("click", save);
    $("rail").addEventListener("click", (e) => {
      const btn = e.target.closest("button");
      if (btn) {
        openTab(btn.dataset.view);
      }
    });
    for (const id of ["saved", "savedFrames", "budget"]) {
      $(id).addEventListener("click", (e) => {
        const b = e.target.closest("button");
        if (!b) return;
        const v = +b.dataset.choice;
        if (id === "saved") input(v);
        else if (id === "budget") {
          state.cap = v;
          renderCoverage();
        } else {
          state.wireX = v;
          renderFrames();
        }
      });
    }
    for (const id of ["operand", "prior"]) {
      $(id).addEventListener("input", () => {
        const a = $("operand"),
          q = $("prior");
        if (!a.validity.valid || !q.validity.valid) {
          status("Choose whole numbers from 0 to 255. The last valid result is still displayed.");
          disabled("download", true);
          return;
        }
        const saved = $(id).value;
        input(a.valueAsNumber + q.valueAsNumber * 256);
        $(id).value = saved;
      });
    }
    $("first").addEventListener("click", () => input(266));
    $("origin").addEventListener("change", (e) => {
      state.siteIDs = e.target.value;
      renderProbe();
    });
    $("matrix").addEventListener("click", (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      state.fault = +b.dataset.fault;
      state.byte = +b.dataset.byte;
      renderProbe();
      $("matrix").querySelector('[aria-pressed="true"]').focus({ preventScroll: true });
    });
    $("map").addEventListener("click", (e) => {
      const cell = e.target.closest("[data-a]");
      if (cell) input((state.x & 65280) + Number(cell.dataset.a));
    });
    $("map").addEventListener("keydown", (e) => {
      const a = state.x & 255;
      const shifts = {
        ArrowDown: 16,
        ArrowUp: -16,
        ArrowLeft: -1,
        ArrowRight: 1,
        Home: -a,
        End: 255 - a,
      };
      if (!Object.hasOwn(shifts, e.key)) return;
      e.preventDefault();
      input((state.x & 65280) + Math.min(255, Math.max(0, a + shifts[e.key])));
    });
    $("toFrames").addEventListener("click", () => {
      state.stage = 0;
      openTab("frames");
      $("fault").focus({ preventScroll: true });
    });
    $("fault").addEventListener("change", (e) => {
      state.fault = Number(e.target.value);
      renderFrames();
    });
    $("capture").addEventListener("change", () => {
      state.stage = Number($("capture").value);
      state.frame = 7;
      renderFrames();
    });
    $("goStop").addEventListener("click", () => {
      const stop = api.firstStop(state.fault);
      state.wireX = stop.x;
      state.stage = stop.stage;
      state.frame = 7;
      renderFrames();
      $("capture").focus({ preventScroll: true });
    });
    $("framesList").addEventListener("click", (e) => {
      const btn = e.target.closest("button");
      if (btn) {
        state.frame = Number(btn.dataset.frame);
        renderFrames();
        $("framesList").querySelector('[aria-pressed="true"]').focus({ preventScroll: true });
      }
    });
    $("image").addEventListener("change", renderCoverage);
    $("unit").addEventListener("change", renderCoverage);
    $("sample").addEventListener("input", () => {
      const input = $("sample");
      if (!input.validity.valid) {
        status(
          "Class must be an integer between 0 and " +
            input.max +
            ". The last valid result is still displayed.",
        );
        disabled("download", true);
        return;
      }
      status("");
      disabled("download", false);
      state.cls = input.valueAsNumber;
      renderSequence();
    });
    for (const id of ["bank", "scenario", "where"]) {
      $(id).addEventListener("change", (e) => {
        if (id === "where") state.where = +e.target.value;
        if (id === "bank") state.cls = 0;
        status("");
        disabled("download", false);
        renderSequence();
      });
    }
  }
  try {
    data = JSON.parse($("observations").textContent);
    api = makeInstrument(data);
    bind();
    show("active", true);
    disabled("download", false);
    openTab("probe");
  } catch (error) {
    show("active", false);
    disabled("download", true);
    for (const b of $("rail").querySelectorAll("button")) b.disabled = true;
    status("The embedded data could not be verified. Reopen a complete copy of this page.");
    console.error(error);
  }
})();
