"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const { resolve } = require("node:path");
const { pathToFileURL } = require("node:url");
const { spawnSync } = require("node:child_process");
const { chromium } = require("playwright");
const nt = require("./next.cjs");
const pagePath = resolve("docs/next-test/index.html");
const base = "https://nazeeh111.github.io/Silicon-Verdict/next-test/index.html";

async function main() {
  const live = process.argv.includes("--live");
  const url = live
    ? base + "?rev=" + process.env.GITHUB_SHA
    : pathToFileURL(pagePath).href;
  fs.mkdirSync("build/ui", { recursive: true });
  const browser = await chromium.launch({
    headless: true,
    executablePath: process.env.SV_CHROMIUM,
  });
  try {
    const ctx = await browser.newContext({
      offline: !live,
      acceptDownloads: true,
      viewport: { width: 1280, height: 860 },
    });
    const page = await ctx.newPage();
    const problems = [],
      traffic = [];
    page.on("pageerror", (e) => problems.push(e.message));
    page.on("request", (req) => {
      if (/^https?:/.test(req.url())) traffic.push(req.url());
    });
    const response = await page.goto(url, { waitUntil: "load" });
    if (live) {
      assert.equal(response.status(), 200);
      assert.deepEqual(await response.body(), fs.readFileSync(pagePath));
    }
    const text = (id) => page.locator("#" + id).innerText();
    const done = async () => {
      await page.waitForFunction(
        () =>
          !document.querySelector("#focus").hasAttribute("aria-busy") &&
          document.querySelector("#focus").hasAttribute("data-state"),
      );
      assert.equal(await text("problem"), "");
    };
    const step = async (id) => {
      await page.locator("#" + id).click();
      await done();
    };
    const state = async (v) =>
      assert.equal(await page.getAttribute("#focus", "data-state"), v);
    const shot = (tag) =>
      page.screenshot({
        path: resolve("build/ui/next-" + tag + ".png"),
        fullPage: true,
      });
    async function example(key) {
      await page.selectOption("#example", key);
      if (await page.isVisible("#discard")) await page.click("#confirm");
      await done();
      assert.equal(await page.inputValue("#example"), key);
    }
    async function fit(width) {
      await page.setViewportSize({ width, height: 880 });
      const overflow = await page.evaluate(() => {
        const selectors = [
          "#focus",
          "#call",
          "#actions",
          "#tag",
          "#bounds",
          "#options",
          "header",
          "main",
          ".intro",
          ".setup",
          ".headrow",
          ".effort",
          "#input[open]",
          ".choice",
          "#meters",
        ];
        return [
          document.documentElement,
          ...document.querySelectorAll(selectors.join(",")),
        ]
          .filter(
            (e) =>
              e.getClientRects().length && e.scrollWidth > e.clientWidth + 2,
          )
          .map((e) => [
            e.id || e.className || e.tagName,
            e.scrollWidth,
            e.clientWidth,
          ]);
      });
      assert.deepEqual(
        overflow,
        [],
        String(width) + "px " + JSON.stringify(overflow),
      );
    }
    async function download(id, name) {
      const [dl] = await Promise.all([
        page.waitForEvent("download"),
        page.click("#" + id),
      ]);
      assert.equal(dl.suggestedFilename(), name);
      return fs.readFileSync(await dl.path());
    }
    async function verifyKit() {
      const raw = await download("export", "comparison-kit.zip");
      const p = spawnSync("python3", ["-IB", resolve(__dirname, "kit.py")], {
        input: raw,
        encoding: "utf8",
        timeout: 120000,
      });
      assert.equal(p.status, 0, p.stderr + p.stdout);
      return p.stdout;
    }
    await done();
    await state("test");
    assert.deepEqual(await page.locator(".meter").allTextContents(), [
      "3",
      "6",
    ]);
    assert.match(await text("left"), /Direct/);
    assert.match(await text("right"), /Signed/);
    for (const width of [
      1440, 1280, 1024, 961, 920, 841, 801, 800, 768, 620, 561, 560, 428, 390,
      381, 380, 360, 320,
    ]) {
      await fit(width);
      if ([1280, 390].includes(width)) await shot(width);
    }
    await page.click("#help");
    await page.keyboard.press("Escape");
    assert.equal(await page.isVisible("#info"), false);
    await step("lost");
    await state("blocked");
    assert.equal(await page.isDisabled("#export"), true);
    assert.match(
      (await download("capture", "menu.csv")).toString(),
      /10000,1,lost/,
    );
    await step("undo");
    await state("test");
    await page.click("#manual");
    await fit(320);
    for (const [i, s] of ["1", "1.010000000001", "1", "1.03"].entries())
      await page.fill("#value" + i, s);
    assert.match(await text("rangeanswer"), /Neither/);
    await page.fill("#value1", "1.01");
    assert.match(await text("record"), /Direct/);
    await step("record");
    assert.match(await verifyKit(), /Consistent interval entries 1 of 1/);
    await step("right");
    await step("left");
    await state("choose");
    const result = await text("call");
    assert.match(result, /Choose Direct/);
    await page.locator("#trace summary").click();
    const proof = await download("proof", "proof.json");
    assert.equal(JSON.parse(proof.toString()).cost, 0);
    assert.match(await verifyKit(), /Consistent interval entries 1 of 3/);
    await page.click("#show");
    assert.match(await text("costs"), /Direct/);
    await example("repeat");
    await step("lost");
    await step("left");
    await step("right");
    await step("right");
    await state("choose");
    assert.match(await text("call"), /Recoded/);
    await fit(1024);
    await example("partial");
    await state("test");
    assert.deepEqual(await page.locator(".meter").allTextContents(), [
      "10",
      "12",
    ]);
    assert.match(await text("tag"), /Test 3/);
    assert.match(await text("right"), /Recoded/);
    const loaded = await download("csv", "menu.csv");
    assert.deepEqual(
      loaded,
      fs.readFileSync(resolve(__dirname, "partial.csv")),
    );
    await example("edge");
    await state("impossible");
    await step("repair");
    assert.match(await text("options"), /9999 ppm/);
    assert.match(await text("options"), /No single/);
    assert.match(await verifyKit(), /Minimum changed target 20100/);
    await shot("repair");
    await page.click("#previewcap");
    assert.match(await page.inputValue("#source"), /9999,1,/);
    await page.keyboard.press("Escape");
    await state("impossible");
    await example("interrupted");
    await step("repair");
    assert.match(await text("options"), /North vs West/);
    await page.click("#previewextra");
    assert.match(await page.inputValue("#source"), /North,West,10000,1,/);
    await step("apply");
    await state("test");
    assert.match(await text("tag"), /Test 3/);
    await example("large");
    await state("test");
    assert.deepEqual(await page.locator(".meter").allTextContents(), [
      "10",
      "55",
    ]);
    await step("right");
    assert.deepEqual(await page.locator(".meter").allTextContents(), [
      "9",
      "45",
    ]);
    await page.selectOption("#example", "menu");
    await page.keyboard.press("Escape");
    assert.equal(await page.inputValue("#example"), "large");
    await example("menu");
    await page.click("#open");
    await page.fill("#source", nt.header + "\n<img>,Bad,0,1,\n");
    await page.click("#apply");
    assert.match(await text("invalid"), /distinct names/);
    await page.setInputFiles("#file", {
      name: "proof.json",
      mimeType: "application/json",
      buffer: proof,
    });
    await page.waitForFunction(() =>
      document.querySelector("#source").value.includes(",left"),
    );
    await step("apply");
    await state("choose");
    assert.equal(await text("call"), result);
    await page.click("#edit");
    await page.click("#create");
    const names = [
      "High-" + "A".repeat(35),
      "Low-" + "B".repeat(36),
      "Signed D",
    ];
    await page.fill("#names", names.join(", "));
    await page.click("#fill");
    await page.fill("#limit", "20100");
    assert.equal(await page.inputValue("#source"), nt.generate(names));
    await page.click("#apply");
    await step("confirm");
    for (const w of [1280, 801, 600, 390, 320]) await fit(w);
    await step("left");
    await step("right");
    await state("choose");
    await page.click("#inspect0");
    assert.match(await text("costs"), /High-A/);
    await page.click("#reset");
    await step("confirm");
    await state("test");
    await page.click("#open");
    await page.setInputFiles("#file", {
      name: "menu.csv",
      mimeType: "text/csv",
      buffer: loaded,
    });
    await page.waitForFunction(() =>
      document.querySelector("#source").value.includes(",lost"),
    );
    await page.click("#apply");
    assert.match(await text("invalid"), /lost/);
    await page.fill("#losses", "1");
    await page.click("#apply");
    await step("confirm");
    await state("test");
    assert.match(await text("tag"), /Test 3/);
    await page.locator("#right").focus();
    await page.keyboard.press("Enter");
    await done();
    assert.match(await text("context"), /3 of 7/);
    assert.deepEqual(traffic, live ? [url] : []);
    assert.deepEqual(problems, []);
    console.log(
      "PASS",
      live ? "deployed" : "offline",
      "23 layout checks, interval decisions, rollback, repair, proof resumption, keyboard input and three Python-checked downloads.",
    );
    await ctx.close();
  } finally {
    await browser.close();
  }
}
main().catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
