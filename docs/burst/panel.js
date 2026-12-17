"use strict";
(() => {
  const by = (key) => document.getElementById(key),
    book = globalThis.BurstBook,
    logic = globalThis.BurstReader;
  const two = (x) => String(x).padStart(2, "0"),
    X = logic.hex;
  function cell(type, value, cls) {
    const t = document.createElement(type);
    if (value != null) t.textContent = value;
    if (cls) t.className = cls;
    return t;
  }
  const initial = {
    layout: "four",
    trial: "uart-6",
    index: 3,
    reg: 6,
    pulses: 17,
  };
  let state;
  function parse() {
    const q = new URLSearchParams(location.hash.slice(1));
    const pick = (k, list) =>
      list.find((x) => q.get(k) === String(x)) ?? initial[k];
    const trial = pick("trial", ["uart-6", "uart-40"]);
    return {
      layout: pick("layout", ["four", "exchange4"]),
      trial,
      index: pick("index", trial === "uart-6" ? [0, 1, 2, 3] : [0, 1, 2, 3, 4]),
      reg: pick(
        "reg",
        Array.from({ length: 16 }, (_, i) => i),
      ),
      pulses: pick("pulses", [1, 17, 33]),
    };
  }
  function select(patch) {
    const focus = document.activeElement?.id;
    state = { ...state, ...patch };
    history.replaceState(null, "", "#" + new URLSearchParams(state));
    render();
    if (focus) by(focus)?.focus({ preventScroll: true });
  }
  function stageText(stage, t) {
    if (stage.cmd === 0)
      return [
        "Reset the bank",
        "One edge clears all 15 data registers. The status byte stays at 160.",
      ];
    if (stage.cmd === 31)
      return [
        "Preload " + t.start,
        "A single broadcast writes the same starting byte to every data and control register.",
      ];
    if (stage.cmd === 48)
      return [
        "Clear the activity flag",
        "The bank’s own pulse counter returns to zero. This leaves the arithmetic data intact.",
      ];
    if (stage.cmd === 47)
      return [
        "Advance twice",
        "All four methods update on both edges. Two stopped scans follow, with no extra bank clock.",
      ];
    return [
      "Write only register " + t.slot,
      "The starting byte at this address changes from " +
        t.start +
        " to " +
        t.value +
        ". All other lane values stay fixed.",
    ];
  }
  function resetExample() {
    const v = logic.fault(state.pulses);
    for (const b of document.querySelectorAll("[data-pulse]"))
      b.setAttribute("aria-pressed", String(Number(b.dataset.pulse) === v.n));
    by("input-stamps").replaceChildren(
      ...Array.from({ length: 33 }, (_, i) =>
        cell("i", null, i < v.n ? "on" : ""),
      ),
    );
    by("old-state").textContent = v.newPass ? "Accepted" : "False acceptance";
    by("old-state").className = v.newPass ? "pass" : "warn";
    by("old-detail").textContent =
      "Phase 07 → " +
      X(v.phase) +
      " · Total 00. The reply is identical for 1, 17 and 33 edges.";
    by("new-state").textContent = v.newPass ? "Accepted" : "Rejected";
    by("new-state").className = "pass";
    by("new-detail").textContent =
      "Local code " +
      v.stamp.toString(2).padStart(4, "0") +
      ". " +
      (v.newPass
        ? "Exactly one counted edge."
        : "Four or more edges. The controller withholds the reply and latches a fault.");
  }
  function frame(label, s, highlight = -1) {
    const tr = cell("section");
    tr.append(cell("h3", label));
    const v = cell("div", null, "bytes");
    s.match(/../g).forEach((b, i) =>
      v.append(cell(i === highlight ? "mark" : "span", b.toUpperCase())),
    );
    tr.append(v);
    by("hex").append(tr);
  }
  function render() {
    const { layout, trial, index, reg } = state;
    const board = book.layouts[layout],
      t = board.trials[trial],
      step = t.steps[index],
      record = logic.trial(book, layout, trial)[index];
    const role = (i) =>
      i >= 6 && i < 14
        ? ["Direct", "Signed", "Binary", "Skew"][board.roles[i - 6]]
        : i === 15
          ? "Status"
          : "Control";
    by("layout").value = layout;
    by("trial").value = trial;
    by("url").hidden = true;
    by("steps").replaceChildren();
    t.steps.forEach((r, j) => {
      const button = cell("button");
      button.type = "button";
      button.id = "step-" + j;
      button.append(cell("small", two(j + 1)), cell("span", r.name));
      button.setAttribute("aria-pressed", String(j === index));
      button.onclick = () => select({ index: j });
      by("steps").append(button);
    });
    const [title, explanation] = stageText(record, t);
    by("progress").textContent =
      "Stage " + (index + 1) + " of " + t.steps.length;
    by("title").textContent = title;
    by("narrative").textContent = explanation;
    by("observed").textContent = String(record.n);
    by("phase").textContent = X(record.from) + " → " + X(record.phase);
    by("cmd").textContent = "0x" + X(record.cmd);
    by("code").replaceChildren(
      ...record.mark
        .toString(2)
        .padStart(4, "0")
        .split("")
        .map((x) => cell("span", x, x === "1" ? "on" : "")),
    );
    by("witness-text").textContent =
      "Token " +
      record.token +
      " · " +
      record.n +
      " requested, " +
      record.n +
      " observed";
    by("registers").replaceChildren();
    const { prior, values } = record;
    const changed = prior ? values.filter((v, i) => v !== prior[i]).length : 0;
    by("changes").textContent = prior
      ? changed + " of 16 changed"
      : "Initial state";
    values.forEach((v, i) => {
      const diff = prior && v !== prior[i];
      const b = cell("button", null, diff ? "changed" : "");
      b.type = "button";
      b.id = "reg-" + i;
      b.setAttribute("aria-pressed", String(i === reg));
      b.setAttribute(
        "aria-label",
        "Register " +
          i +
          ", " +
          role(i) +
          ", " +
          v +
          (diff ? ", previously " + prior[i] : ""),
      );
      b.append(
        cell("span", two(i)),
        cell("strong", String(v)),
        cell("small", role(i)),
      );
      b.onclick = () => select({ reg: i });
      by("registers").append(b);
    });
    const description = cell("div");
    const heading = cell("strong", "Register " + two(reg) + " · " + role(reg));
    const info = cell(
      "span",
      prior
        ? "Previous " + prior[reg] + " → " + values[reg]
        : "After reset " + values[reg],
    );
    description.append(heading, info);
    let msg = "The archived response matches the independently computed byte.";
    if (reg === 15)
      msg =
        "High nibble A identifies the status byte. Bit 3 records other activity. The three low bits show the bank sample count.";
    else if (reg < 6 || reg === 14)
      msg =
        "This control has a known response. An unexpected value would invalidate the trial.";
    else if (record.cmd === 47) {
      const first = (21 * t.a + 25 * prior[reg]) % 256;
      msg =
        "At each edge, keep the low byte of 21 × " +
        t.a +
        " + 25 × Q. Starting at " +
        prior[reg] +
        ", this gives " +
        first +
        " then " +
        values[reg] +
        ".";
    }
    by("detail").replaceChildren(description, cell("p", msg));
    by("hex").replaceChildren();
    frame("Arm request", step.arm[0]);
    frame("Arm acknowledgement", step.arm[1]);
    frame("Seal request", step.seal[0]);
    frame("Seal readback", step.seal[1], 12 + reg);
    by("record").href =
      "https://github.com/nazeeh111/Silicon-Verdict/blob/7b2ab9e041ee0e4c7073e02d133e1b52e611c1a3/fpga/stopped/records/" +
      layout +
      "/uart.json";
    by("run").href = board.run;
    by("announce").textContent = title + ". " + by("changes").textContent;
    resetExample();
    by("waiting").hidden = true;
    by("loaded").hidden = false;
  }
  function start() {
    for (const layout of ["four", "exchange4"])
      for (const trial of ["uart-6", "uart-40"])
        logic.trial(book, layout, trial);
    state = parse();
    by("layout").onchange = (e) => select({ layout: e.target.value });
    by("trial").onchange = (e) => {
      const trial = e.target.value;
      select({
        trial,
        index: book.layouts[state.layout].trials[trial].steps.length - 1,
        reg: trial === "uart-40" ? 12 : 6,
      });
    };
    for (const el of document.querySelectorAll("[data-pulse]"))
      el.onclick = () => select({ pulses: Number(el.dataset.pulse) });
    by("copy").onclick = async () => {
      const u = new URL(location.href);
      u.hash = new URLSearchParams(state);
      try {
        await navigator.clipboard.writeText(u.href);
        by("copy").textContent = "Copied";
        setTimeout(() => (by("copy").textContent = "Copy link"), 1400);
      } catch {
        by("url").value = u.href;
        by("url").hidden = false;
        by("url").select();
      }
    };
    by("download").onclick = () => {
      const chip = book.layouts[state.layout];
      const payload = {
        evidence: book.evidence,
        physical: false,
        approved: false,
        build: book.version,
        run: chip.run,
        image_sha256: chip.image,
        uart_sha256: chip.uart_sha256,
        selection: state,
        trial: chip.trials[state.trial],
      };
      const link = cell("a");
      link.download = "burst-" + state.layout + "-" + state.trial + ".json";
      link.href = URL.createObjectURL(
        new Blob([JSON.stringify(payload, null, 2) + "\n"], {
          type: "application/json",
        }),
      );
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 3000);
    };
    window.addEventListener("hashchange", () => {
      state = parse();
      render();
    });
    render();
  }
  try {
    start();
  } catch (e) {
    by("waiting").textContent =
      "The archived frames could not be verified. Reopen the complete distribution.";
    by("loaded").hidden = true;
    console.error(e);
  }
})();
