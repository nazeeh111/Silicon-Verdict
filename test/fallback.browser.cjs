// Test the actual standalone export and its published copy with identical controls.
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const { resolve } = require("node:path");
const { pathToFileURL } = require("node:url");
const { chromium } = require("playwright");
const { execFileSync } = require("node:child_process");

async function test() {
  const live = process.argv.includes("--live");
  const file = resolve("docs/fallback/index.html");
  const out = resolve("build/ui/fallback-" + (live ? "published" : "file"));
  fs.mkdirSync(out, { recursive: true });
  const url = new URL(
    live
      ? "https://nazeeh111.github.io/Silicon-Verdict/fallback/"
      : pathToFileURL(file),
  );
  if (live) url.searchParams.set("sha", process.env.GITHUB_SHA);
  const browser = await chromium.launch({
    executablePath: process.env.SV_CHROMIUM,
    headless: true,
  });
  try {
    const ctx = await browser.newContext({
      acceptDownloads: true,
      reducedMotion: "reduce",
    });
    if (live) {
      const response = await ctx.request.get(url.href);
      assert.equal(response.status(), 200);
      assert(
        (await response.body()).equals(fs.readFileSync(file)),
        "published file differs",
      );
    } else await ctx.setOffline(true);
    const page = await ctx.newPage(),
      errors = [];
    page.setDefaultTimeout(8500);
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("response", (res) => {
      if (res.status() >= 400) errors.push(res.status() + " " + res.url());
    });
    const cell = (a) => page.locator('[data-site="' + a + '"]');
    const str = (s) => page.locator(s).innerText();
    const count = async (n) =>
      assert.equal(await str("#count"), n.toLocaleString("en-US"));
    const addresses = async (ids) =>
      assert.deepEqual(
        await page.locator("#roles td:not(:last-child)").allTextContents(),
        ids.map(String),
      );
    const focus = () => page.locator(":focus").getAttribute("data-site");
    const choose = async (k) => {
      if (await page.locator("#scenario").isVisible())
        await page.selectOption("#scenario", k);
      else await page.locator('[data-case="' + k + '"]').click();
      assert.equal(await page.inputValue("#scenario"), k);
    };
    async function fits(width) {
      const box = await page.evaluate(() => {
        const all = [...document.querySelectorAll("button.cell")].filter(
          (n) => n.offsetWidth,
        );
        const heading = document.createRange();
        heading.selectNodeContents(document.querySelector("h1"));
        const title = heading.getBoundingClientRect(),
          actions = document
            .querySelector(".reset-controls")
            .getBoundingClientRect();
        return {
          page: document.documentElement.scrollWidth,
          narrow: Math.min(...all.map((n) => n.getBoundingClientRect().width)),
          short: Math.min(...all.map((n) => n.getBoundingClientRect().height)),
          halves: document.querySelectorAll(".half[aria-hidden=false]").length,
          overlap:
            title.bottom > actions.top + 1 && title.right > actions.left + 1,
          clipped: all
            .filter((n) => {
              // The square outline deliberately straddles the gap. Check the
              // rendered digits against all four edges, excluding decoration.
              const label = document.createRange();
              label.selectNodeContents(n);
              const r = label.getBoundingClientRect();
              const b = n.getBoundingClientRect();
              return (
                r.width <= 0 ||
                r.height <= 0 ||
                r.left < b.left ||
                r.right > b.right ||
                r.top < b.top ||
                r.bottom > b.bottom
              );
            })
            .map((n) => n.textContent),
        };
      });
      assert(
        box.page <= width &&
          box.narrow >= 24 &&
          box.short >= 24 &&
          !box.overlap,
        JSON.stringify({ width, box }),
      );
      assert.equal(box.halves, width < 720 ? 1 : 2);
      assert.deepEqual(box.clipped, [], "tile labels at " + width + "px");
    }
    async function download(key) {
      const [event] = await Promise.all([
        page.waitForEvent("download"),
        page.click("#export"),
      ]);
      const dest = resolve(out, key + ".json");
      await event.saveAs(dest);
      const raw = fs.readFileSync(dest);
      const doc = JSON.parse(raw);
      assert.equal(
        event.suggestedFilename(),
        "site-loss-" + doc.selected + "-" + doc.lost.length + ".json",
      );
      assert.equal(doc.decision, "HOLD");
      assert(!doc.physical && !doc.approved && !doc.assigned && !doc.submitted);
      assert.equal(doc.selected, await page.inputValue("#policy"));
      assert.equal(doc.lost.join(", "), await page.inputValue("#list"));
      await count(doc.policies[doc.selected].panels);
      execFileSync(
        "python3",
        [
          "-B",
          "-m",
          "characterization.shuttle27.expanded.branches.routes.explorer",
          "--verify",
          dest,
        ],
        { stdio: "inherit" },
      );
      return doc;
    }
    for (const width of [1440, 1081, 1080, 768, 720, 719, 390, 376, 320]) {
      await page.setViewportSize({ width, height: 900 });
      await page.goto(url.href);
      await page.locator("#count").waitFor();
      await count(4800);
      await addresses([420, 484, 544, 608, 800, 864, 307, 371]);
      assert.equal(await page.locator("button.cell").count(), 170);
      assert.match(await str("#scope"), /27 Dec 2026/);
      assert.equal(await cell(354).count(), 0);
      assert.equal(await page.locator(".cell.removed").count(), 14);
      assert.equal(await page.locator(".cell.anchor").count(), 8);
      assert.equal(await page.locator(".cell.partner").count(), 6);
      assert.equal(
        await page.locator(".cell[tabindex='0']:visible").count(),
        1,
      );
      assert.match(
        await str("#provenance"),
        /Digital simulation.*No physical measurements/,
      );
      assert.match(await str("#changes"), /1 branch pair, 2 addresses/);
      await fits(width);
      if (![1440, 768, 390, 320].includes(width)) continue;
      await page.screenshot({
        path: resolve(out, width + ".png"),
        fullPage: true,
      });
      if (width === 1440)
        assert.equal((await download("forced")).lost.length, 14);
      await page.click("#reset");
      await count(158400);
      await addresses([420, 484, 544, 608, 800, 864, 674, 738]);
      assert(await page.locator("#reset").isDisabled());
      await cell(545).focus();
      await page.keyboard.press("End");
      assert.equal(
        await cell(await focus()).evaluate((node) =>
          node.closest(".half").getAttribute("aria-label"),
        ),
        "Right half",
      );
      await page.keyboard.press("Home");
      const first = await focus();
      await page.keyboard.press("ArrowRight");
      assert.notEqual(await focus(), first);
      await page.keyboard.press("ArrowLeft");
      assert.equal(await focus(), first);
      await cell(545).focus();
      await page.keyboard.press("Space");
      assert.equal(await focus(), "545");
      assert.equal(await cell(545).getAttribute("aria-pressed"), "true");
      await count(143320);
      await addresses([420, 484, 544, 608, 800, 864, 678, 742]);
      await page.click('[data-policy="fixed"] button');
      await count(0);
      assert.match(await str("#finding"), /Other policies/);
      await page.selectOption("#policy", "three");
      await count(143320);
      if (width < 720) {
        await page.click("#right");
        assert(await cell(609).isVisible());
        assert(!(await cell(545).isVisible()));
        await page.click("#left");
      }
      await cell(545).click();
      await count(158400);
      await page.click("#undo");
      await count(143320);
      await choose("only_new_lower_route");
      await addresses([293, 357, 544, 608, 800, 864, 674, 738]);
      await choose("all_blocked");
      await count(0);
      assert.equal(await page.locator(".cell.anchor,.cell.partner").count(), 0);
      assert.equal(await str("#provenance"), "");
      assert.match(await str("#finding"), /No arrangement/);
      await fits(width);
      if (width === 390)
        assert.deepEqual((await download("blocked")).policies.any.sites, []);
      await page.click("#undo");
      await addresses([293, 357, 544, 608, 800, 864, 674, 738]);
      if (width <= 1080) await page.click("#editList");
      for (const [bad, reason] of [
        ["420,420", /twice/],
        ["421", /not free/],
        ["420.0", /whole/],
      ]) {
        await page.fill("#list", bad);
        assert(await page.isDisabled("#export"));
        await page.click("#apply");
        assert.match(await str("#invalid"), reason);
        assert(await page.isDisabled("#export"));
        await addresses([293, 357, 544, 608, 800, 864, 674, 738]);
      }
      if (width <= 1080) {
        await page.click("#editList");
        assert(!(await page.isDisabled("#export")));
        await page.click("#editList");
        assert.equal((await page.inputValue("#list")).split(", ").length, 14);
      }
      await page.fill("#list", "545, 420");
      await page.click("#apply");
      assert.equal(await page.inputValue("#list"), "420, 545");
      assert.equal(await page.inputValue("#scenario"), "custom");
      assert(!(await page.isDisabled("#export")));
      if (width === 320)
        assert.deepEqual((await download("custom")).lost, [420, 545]);
      await page.click("#clean");
      await count(158400);
      await page.click("#method summary");
      assert.match(await str("#proof"), /12,096/);
      await fits(width);
    }
    const preset = new URL(url);
    preset.searchParams.set("case", "no_loss");
    preset.searchParams.set("policy", "any");
    await page.goto(preset.href);
    await count(4276800);
    await page.setViewportSize({ width: 1240, height: 900 });
    await page.waitForSelector(
      ".half[aria-hidden=false] + .spine + .half[aria-hidden=false]",
    );
    await fits(1240);
    assert.match(await str("#scope"), /No reservation/);
    await page.setViewportSize({ width: 390, height: 840 });
    await page.waitForSelector(".half[aria-hidden=true]", {
      state: "attached",
    });
    await fits(390);
    assert.deepEqual(errors, []);
    console.log(
      live ? "Published" : "Offline",
      "planner, nine widths, keyboard and pointer use, errors, undo, links and three independent download checks. HOLD.",
    );
  } finally {
    await browser.close();
  }
}
test().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
