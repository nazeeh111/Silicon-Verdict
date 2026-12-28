"use strict";
// Feed actual browser downloads into the same review command an entrant runs.
const assert = require("node:assert/strict");
const { execFileSync } = require("node:child_process");
const { createHash } = require("node:crypto");
const { mkdtempSync, readFileSync, readdirSync, rmSync } = require("node:fs");
const { tmpdir } = require("node:os");
const { join } = require("node:path");
const { pathToFileURL } = require("node:url");

const TARGETS = {
  add: [1, 1], sub: [1, -1], fir35: [3, 5], fir57: [5, 7],
  fir93: [9, 3], fir117: [11, 7], fir1311: [13, 11], fir197: [19, 7],
};

// Independent fixture builder. Use the binary expansion of each coefficient.
function program(x, y) {
  const steps = [];
  function emit(op, a, b) {
    steps.push([op, a, b]);
    return steps.length + 1;
  }
  function term(input, n) {
    const indices = [];
    for (let i = 0; i < 8; i++) {
      if (n & (1 << i)) indices.push(i ? emit("shl", input, i) : input);
    }
    return indices.reduce((a, b) => emit("add", a, b));
  }
  emit(y < 0 ? "sub" : "add", term(0, x), term(1, Math.abs(y)));
  return steps;
}

async function participant(page) {
  const root = mkdtempSync(join(tmpdir(), "sv open 01 "));
  const kit = join(root, "unpacked");
  const outbound = [];
  const observe = (req) => {
    if (/^https?:/.test(req.url())) outbound.push(new URL(req.url()).origin);
  };
  try {
    execFileSync("python3", ["-EsB", "-m", "unittest", "-q", "benchmark.preview.test_starter"]);
    execFileSync("python3", ["-EsB", "benchmark/preview/starter.py", "--exercise", "--extract", kit]);
    page.on("request", observe);
    await page.goto(pathToFileURL(join(kit, "docs/studio/index.html")).href);
    await page.locator("#trace button").first().waitFor();
    const tasks = await page.locator("#target option").evaluateAll((a) => a.map((n) => n.value));
    assert.deepEqual(tasks.sort(), Object.keys(TARGETS).sort());
    for (const [i, task] of tasks.entries()) {
      const id = "offline_" + task;
      const nodes = program(...TARGETS[task]);
      const choice = ["human", "conventional", "model", "hybrid"][i % 4];
      const stage = ["ice40_route", "ihp_extracted", "die_pair"][i % 3];
      const chance = ["0", "0.0001", "65.1234", "100"][i % 4];
      await page.selectOption("#target", task);
      await page.fill("#program", nodes.map((x) => x.join(" ")).join("\n"));
      assert.match(await page.locator("#check").textContent(), /65,536/, task);
      await page.selectOption("#source", choice);
      await page.selectOption("#stage", stage);
      for (const [key, text] of Object.entries({
        identity: id, creator: "local-test", version: "v1", period: "8765",
        direct: "9200", prob: chance,
      })) await page.fill("#" + key, text);
      const [download] = await Promise.all([
        page.waitForEvent("download"), page.click("#download"),
      ]);
      assert.equal(download.suggestedFilename(), id + ".json");
      const dest = join(root, id + ".json");
      await download.saveAs(dest);
      const raw = readFileSync(dest);
      const hash = createHash("sha256").update(raw).digest("hex");
      const input = JSON.parse(raw);
      assert.deepEqual(input.nodes, nodes);
      assert.equal(input.task, task);
      assert.equal(input.source, choice);
      assert.deepEqual(input.forecast, {
        stage, period_ps: 8765, direct_ps: 9200,
        win_ppm: [0, 1, 651234, 1000000][i % 4],
      });
      if (await page.evaluate(() => Boolean(globalThis.crypto?.subtle))) {
        await page.waitForFunction((h) => document.getElementById("payloadHash").textContent === h, hash);
      }
      const receipt = JSON.parse(execFileSync("python3", [
        "-EsB", "benchmark/preview/review.py", dest, "--public-fields",
        id, "local-test", "v1", "--sha256", hash, "--out", id,
      ], { cwd: kit }));
      assert.equal(receipt.payload_sha256, hash);
      assert.equal(receipt.evidence, "functional_enumeration");
      assert.equal(receipt.checked_inputs, 65536);
      assert.equal(receipt.would_add, "entries/" + id + ".json");
      assert.deepEqual(receipt.forecast, input.forecast);
      assert.deepEqual(readdirSync(join(kit, id)), ["entries"]);
      assert.deepEqual(readdirSync(join(kit, id, "entries")), [id + ".json"]);
      assert.ok(readFileSync(join(kit, id, receipt.would_add)).equals(raw));
    }
    assert.deepEqual(outbound, []);
    console.log("Verified 8 offline editor exports, 524288 input pairs, 3 tracks and byte-preserving review");
  } finally {
    page.off("request", observe);
    rmSync(root, { recursive: true, force: true });
  }
}
module.exports = participant;
