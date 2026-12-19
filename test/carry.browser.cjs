"use strict";
const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const { pathToFileURL } = require("node:url");
const { mkdirSync, readFileSync } = require("node:fs");
const { resolve } = require("node:path");
const { createHash } = require("node:crypto");
const live = process.argv.includes("--live");
const base = live
  ? "https://nazeeh111.github.io/Silicon-Verdict/carry/"
  : pathToFileURL(resolve("docs/carry") + "/").href;
const here = "index.html" + (live ? "?v=" + process.env.GITHUB_SHA : "");
const label = "carry-" + (live ? "public" : "offline");
const screens = [
  320, 359, 375, 389, 420, 421, 500, 560, 650, 670, 671, 735, 768, 850, 851,
  920, 1024, 1031, 1180, 1320, 1440,
];
const hash = (b) => createHash("sha256").update(b).digest("hex");
async function run() {
  const browser = await chromium.launch({
    headless: true,
    executablePath: process.env.SV_CHROMIUM,
  });
  const context = await browser.newContext({ acceptDownloads: true });
  const page = await context.newPage();
  page.setDefaultTimeout(8500);
  const errors = [];
  page.on("pageerror", (e) => errors.push(String(e.message)));
  page.on("response", (r) => {
    if (r.status() >= 400) errors.push(r.status() + " " + r.url());
  });
  mkdirSync("build/ui", { recursive: true });
  const el = (s) => page.locator(s);
  const txt = (id) => el("#" + id).textContent();
  const shot = async (name, full = true) =>
    page.screenshot({
      path: resolve("build/ui/" + label + "-" + name + ".png"),
      fullPage: full,
    });
  const choose = (id, k) => el("#" + id).selectOption(k);
  const download = async (id) => {
    const waits = page.waitForEvent("download");
    await el("#" + id).click();
    const item = await waits;
    assert.equal(await item.failure(), null);
    return [item.suggestedFilename(), readFileSync(await item.path())];
  };
  async function inspect(width) {
    await page.setViewportSize({ width, height: 995 });
    await page.evaluate(
      () =>
        new Promise((r) =>
          requestAnimationFrame(() => requestAnimationFrame(r)),
        ),
    );
    const problems = await page.evaluate(() => {
      const result = [];
      if (document.documentElement.scrollWidth > innerWidth + 1)
        result.push(["page", document.documentElement.scrollWidth]);
      const sel =
        "header,main,section,div:not(.barspace),p,h1,h2,h3,td,th,fieldset,button,a,span:not(.tiles),summary,code";
      for (const n of document.querySelectorAll(sel)) {
        const b = n.getBoundingClientRect();
        if (
          b.width === 0 ||
          b.height === 0 ||
          (n.closest("details:not([open])") && !n.matches("summary")) ||
          n.classList.contains("skip")
        )
          continue;
        if (
          n.clientWidth > 0 &&
          n.scrollWidth > n.clientWidth + 2 &&
          !n.matches(".rail button,#before,#after")
        )
          result.push([
            n.className || n.id || n.tagName,
            n.scrollWidth,
            n.clientWidth,
            n.innerText.slice(0, 30),
          ]);
        if (b.right > innerWidth + 1 || b.left < 0)
          result.push([
            "bounds",
            n.className || n.id,
            n.innerText.slice(0, 30),
          ]);
      }
      const a = document.querySelector("#before").getBoundingClientRect();
      const b = document.querySelector("#lines").getBoundingClientRect();
      const c = document.querySelector("#after").getBoundingClientRect();
      if (
        Math.abs(a.height - b.height) > 1 ||
        Math.abs(a.height - c.height) > 1 ||
        b.width < 42
      )
        result.push(["curve", a.height, b.height, c.height, b.width]);
      return result;
    });
    assert.deepEqual(
      problems,
      [],
      width + "px " + JSON.stringify(problems.slice(0, 6)),
    );
  }
  try {
    if (live) {
      for (const name of [
        "index.html",
        "style.css",
        "data.js",
        "view.js",
        "sources.js",
      ]) {
        const response = await context.request.get(
          base + name + "?v=" + process.env.GITHUB_SHA,
        );
        assert(response.ok(), String(response.status()) + " " + name);
        assert.equal(
          hash(await response.body()),
          hash(readFileSync(resolve("docs/carry", name))),
          "public bytes " + name,
        );
      }
    }
    await page.goto(base + here);
    await el("#before button.current").waitFor();
    assert.equal(await txt("current"), "Skip 8");
    assert.equal(await txt("regret"), "+9.708%");
    assert.equal(await el("#policies tbody tr").count(), 19);
    await page.setViewportSize({ width: 1440, height: 980 });
    await shot("wide", false);
    await page.setViewportSize({ width: 390, height: 980 });
    await shot("phone");
    await page.setViewportSize({ width: 320, height: 980 });
    await shot("small");
    for (const width of screens) await inspect(width);
    await el("#opt").click();
    assert.equal(await txt("current"), "Stagger");
    assert.equal(await txt("regret"), "0%");
    await el("#pick").click();
    await choose("predict", "period");
    assert.equal(await txt("current"), "Neural");
    assert.equal(await txt("regret"), "+0.255%");
    await el('[data-end="left"]').click();
    const [nm, bytes] = await download("rtl");
    assert.equal(nm, "addsub-23-neural.v");
    assert.equal(hash(bytes), await txt("sha"));
    const [, text] = await download("save");
    const obs = JSON.parse(text);
    assert.equal(obs.physical, false);
    assert.equal(obs.approved, false);
    assert.equal(obs.view.side, "left");
    assert.equal(obs.case.meta.neural.sha, hash(bytes));
    const share = await el("#share").getAttribute("href");
    await page.goto(share);
    await page.reload();
    assert.equal(await txt("current"), "Neural");
    await el('[data-case="addsub-71"]').click();
    assert.equal(await txt("current"), "Ripple");
    assert.match(await txt("check"), /flagged/);
    assert.equal(await el("#compareTable .flag").textContent(), "Timing");
    await el("#arms [data-arm=reference]").click();
    await el("#clean").check();
    await choose("sort", "0");
    assert.match(await txt("armText"), /^10 of 12 /);
    await el("summary").click();
    await inspect(850);
    await shot("check");
    await inspect(320);
    await el("[data-case='addsub-39']").click();
    assert.equal(await txt("current"), "KS");
    assert.equal(await txt("regret"), "0%");
    await el("#before button").first().focus();
    await page.keyboard.press("ArrowDown");
    assert.equal(
      await page.evaluate(
        () =>
          document.activeElement ===
          document.querySelector("#before button.current"),
      ),
      true,
    );
    await inspect(1120);
    await shot("choices");
    const cross = await page.evaluate(() => {
      let checks = 0;
      for (const k of Object.keys(globalThis.SV_CARRY.cases)) {
        const task = globalThis.SV_CARRY.cases[k];
        function choose(id, value) {
          const ref = document.getElementById(id);
          ref.value = value;
          ref.dispatchEvent(new Event("change"));
        }
        choose("case", k);
        for (const f of Object.keys(task.before)) {
          choose("predict", f);
          if (
            document.querySelector("#before button.current").dataset.method !==
            task.choices[f]
          )
            throw Error(k + " " + f + " choice");
          for (const side of ["cost", "left", "right"]) {
            document.querySelector('[data-end="' + side + '"]').click();
            const order = Array.from(
              document.querySelectorAll("#after button"),
              (n) => n.dataset.method,
            );
            if (order.join() !== task.after[side].order.join())
              throw Error("wrong rank");
            checks++;
          }
        }
      }
      return checks;
    });
    assert.equal(cross, 504);
    await page.goto(
      base +
        here +
        "#task=constructor&rule=__proto__&side=constructor&program=toString",
    );
    assert.equal(await txt("current"), "Skip 8");
    assert.deepEqual(errors, []);
    console.log(
      label,
      screens.length,
      "widths, 504 rankings, links, RTL, JSON and keyboard",
    );
  } catch (e) {
    console.log(
      "::error title=Carry explorer::" +
        String(e.message).slice(0, 660).replace(/\n/g, " "),
    );
    await shot("error");
    throw e;
  } finally {
    await browser.close();
  }
}
run().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
