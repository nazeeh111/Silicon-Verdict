"use strict";
// Regress the independent offline bundle and the public Pages deployment.
const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const { mkdirSync, readFileSync } = require("node:fs");
const { resolve } = require("node:path");
const { pathToFileURL } = require("node:url");
const { createHash } = require("node:crypto");
const live = process.argv.includes("--live");
const target = live
  ? "https://nazeeh111.github.io/Silicon-Verdict/one-tile/?v=" +
    process.env.GITHUB_SHA
  : pathToFileURL(resolve("docs/one-tile/index.html")).href;
const name = "build/ui/one-tile-" + (live ? "public" : "offline");
const widths = [
  320, 350, 375, 390, 420, 500, 600, 675, 676, 768, 810, 811, 900, 980, 1020,
  1021, 1080, 1180, 1190, 1280, 1440, 1536,
];
const digest = (data) => createHash("sha256").update(data).digest("hex");
async function main() {
  const browser = await chromium.launch({
    headless: true,
    executablePath: process.env.SV_CHROMIUM,
  });
  try {
    const page = await browser.newPage({
      viewport: { width: 1440, height: 920 },
      acceptDownloads: true,
    });
    const errors = [];
    page.on("pageerror", (err) => errors.push(err.message));
    page.on("response", (r) => {
      if (r.status() >= 400) errors.push(r.status() + " " + r.url());
    });
    mkdirSync("build/ui", { recursive: true });
    const get = (k) => page.locator(k);
    const shot = async (tag, fullPage = true) =>
      page.screenshot({ path: name + "-" + tag + ".png", fullPage });
    const press = async (sel) => get(sel).click({ timeout: 9000 });
    const content = async (sel) => get(sel).textContent();
    const tab = (k) => press('.pages button[data-value="' + k + '"]');
    const option = async (k, v) => get("#" + k).selectOption(v);
    const scan = async (section, width) => {
      await page.setViewportSize({ width, height: 900 });
      const problems = await page.evaluate(() => {
        const out = [];
        for (const selector of [
          "html",
          "header",
          "aside",
          "main",
          "h1",
          ".layout-title",
          ".layout",
          ".drawing",
          ".gap",
          ".class",
          ".cells",
          ".statline",
          ".word",
          ".track",
          ".line-label",
          ".legend",
          ".scale",
          ".slider",
          "#serial-view",
          ".bytes",
          ".transcript",
          ".choices",
          "dialog[open]",
          ".inspect",
        ]) {
          for (const e of document.querySelectorAll(selector)) {
            if (e.clientWidth && e.scrollWidth > e.clientWidth + 2)
              out.push([selector, e.scrollWidth, e.clientWidth]);
          }
        }
        for (const label of document.querySelectorAll(".line-label")) {
          if (
            label.offsetHeight >
            parseFloat(getComputedStyle(label).lineHeight) + 1
          )
            out.push(["wrapped polarity", label.textContent]);
        }
        return out;
      });
      if (problems.length)
        errors.push([section, width, ...problems.slice(0, 4)]);
    };
    await page.goto(target, { waitUntil: "load", timeout: 60000 });
    await get("#boards svg").first().waitFor({ timeout: 10000 });
    if (live) {
      for (const file of [
        "engine.js",
        "index.html",
        "style.css",
        "drawing.js",
        "app.js",
        "layouts.js",
        "experiment.js",
      ]) {
        const u = new URL(file, target);
        u.searchParams.set("v", process.env.GITHUB_SHA);
        const response = await page.request.get(u.href);
        assert(response.ok(), file + " not deployed");
        assert.equal(
          digest(await response.body()),
          digest(readFileSync(resolve("docs/one-tile", file))),
          file + " differs on Pages",
        );
      }
    }
    assert.equal(await get("#boards svg").count(), 2);
    assert.equal(await get("#strips button").count(), 66);
    assert.match(
      await content("#headline"),
      /Direct leads first. Neural leads/,
    );
    assert.match(await content("#boards"), /571\.063 ps/);
    assert.match(await content("#boards"), /247\.511 ps/);
    assert.match(await content("#frequency"), /8,589,934,592/);
    await shot("desktop");
    for (const w of widths) {
      await scan("paths", w);
      if (w === 390) await shot("phone");
      if (w === 900) await shot("tablet");
    }
    await page.setViewportSize({ width: 1312, height: 900 });
    await press("#toggle");
    assert.equal(await content("#q"), "7FFFFFFF");
    assert.match(await content("#headline"), /Direct leads in both/);
    assert.match(await content("#boards"), /67\.629 ps/);
    const selected = get('#strips [aria-pressed="true"]');
    await selected.focus();
    await page.keyboard.press("ArrowRight");
    assert.equal(await content("#q"), "FFFFFFFF");
    await page.keyboard.press("ArrowUp");
    assert.equal(
      await get("#carry [aria-pressed=true]").getAttribute("data-value"),
      "0",
    );
    await press("#reset");
    await press('#legend [data-group="Direct"]');
    await page.reload();
    assert.equal(
      await get('#legend [aria-pressed="true"]').getAttribute("data-group"),
      "Direct",
    );
    await press("#boards .layout:first-child .drawing");
    await press("#next-net");
    assert.match(await content("#net-details"), /segments/);
    const svg = page.waitForEvent("download");
    await press("#export");
    assert.match(
      readFileSync(await (await svg).path(), "utf8"),
      /viewBox="0 0 202080 154980"/,
    );
    await shot("wire", false);
    await scan("wire", 390);
    await page.keyboard.press("Escape");
    await tab("loads");
    assert.match(await content("#headline"), /100 of 911/);
    assert.match(await content("#boards"), /18 \/ 186/);
    assert.match(await content("#boards"), /16 \/ 186/);
    for (const w of [320, 390, 675, 810, 1021, 1440]) await scan("loads", w);
    await option("threshold", "4");
    assert.match(await content("#whole"), /17 of 2,801/);
    assert.match(await content("#boards"), /0 \/ 186/);
    await shot("loads");
    await option("threshold", "5");
    await press("#boards .layout:first-child .drawing");
    assert.equal(await get("#net").isDisabled(), true);
    await page.keyboard.press("Escape");
    await tab("serial");
    assert.equal(await get(".transcript .ok").count(), 2);
    await press('#fault [data-value="crc"]');
    assert.match(await content("#serials"), /Checksum error/);
    await press('#fault [data-value="bank"]');
    assert.match(await content("#serials"), /Incorrect bank/);
    assert.equal(await get(".bytes .changed").count(), 2);
    assert.match(await content("#headline"), /arithmetic check/);
    await page.reload();
    assert.match(await content("#headline"), /arithmetic check/);
    assert.equal(await get(".bytes .changed").count(), 2);
    for (const w of [320, 390, 675, 676, 800, 1019, 1021, 1280])
      await scan("serial", w);
    await shot("serial");
    await tab("paths");
    for (const pair of ["carrytile", "carryrace", "carrybase"]) {
      await option("pair", pair);
      for (const corner of ["ff", "tt", "ss"]) {
        await press('#corner button[data-value="' + corner + '"]');
        for (const rule of ["strict", "cofactor"]) {
          await option("rule", rule);
          await press("#closest");
          assert.equal(await get("#boards svg").count(), 2);
          assert.equal(
            await get("#strips button[aria-pressed=true]").count(),
            1,
          );
          await scan(pair + corner + rule, 1024);
        }
      }
    }
    const before = await content("#boards");
    await page.reload();
    assert.equal(await content("#boards"), before);
    const csv = page.waitForEvent("download");
    await press("#csv");
    const raw = readFileSync(await (await csv).path(), "utf8");
    const lines = raw.trim().split("\n");
    assert.equal(lines.length, 67);
    assert.equal(
      lines.slice(1).reduce((n, l) => n + BigInt(l.split(",")[8]), 0n),
      1n << 65n,
    );
    await press("#reset");
    await get(".class.missing").first().click();
    assert.match(await content("#headline"), /endpoint is missing/);
    await get(".class.open").first().click();
    assert.match(await content("#headline"), /too small/);
    await press(".notes summary");
    assert.equal(await get("#archives a").count(), 2);
    assert.deepEqual(errors, []);
    console.log(
      "Verified 22 widths, 18 views, both one-bit cases, route and CSV exports, missing paths and two serial corruptions",
      live ? "deployed" : "offline",
    );
  } finally {
    await browser.close();
  }
}
main().catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
