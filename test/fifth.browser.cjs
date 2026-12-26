"use strict";
// A native browser tests the committed HTML and its actual downloads.
const { chromium } = require("playwright");
const { readFileSync, writeFileSync, mkdirSync } = require("node:fs");
const { resolve } = require("node:path");
const { pathToFileURL } = require("node:url");
const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const file = resolve("docs/fifth/index.html");
const remote = "https://nazeeh111.github.io/Silicon-Verdict/fifth/";
const out = "build/ui/fifth";
const tabs = ["probe", "frames", "coverage", "sequence"];
const visit = process.argv[2] || "all";
const compareLive = process.argv.includes("--live");
const sha = (bytes) => createHash("sha256").update(bytes).digest("hex");
assert(visit === "all" || tabs.includes(visit));
mkdirSync(out, { recursive: true });

async function picture(page, name, log) {
  const bytes = await page.screenshot({ fullPage: true, animations: "disabled" });
  writeFileSync(out + "/" + name + ".png", bytes);
  const parts = bytes.toString("base64").match(/.{1,3456}/g);
  const hash = sha(bytes);
  console.log(name, bytes.length, hash, parts.length);
  if (log)
    for (const [i, data] of parts.entries())
      console.log("FifthPreview", name, hash, i + 1, parts.length, data);
}

async function assess(page, tab, width) {
  const evidence = await page.evaluate(() => {
    const visible = (el) =>
      el.getClientRects().length && getComputedStyle(el).visibility !== "hidden";
    const bad = [];
    for (const el of document.querySelectorAll(
      "button,select,input,.paper,.matrix,.codeRow,.comparison,.bits,.controls,.scale,.byteArray,.word,.token,.hint,.observed,.amount,header,footer",
    )) {
      if (!visible(el)) continue;
      const r = el.getBoundingClientRect();
      if (
        r.left < -1 ||
        r.right > innerWidth + 1 ||
        (el.tagName !== "INPUT" && el.scrollWidth > el.clientWidth + 2)
      )
        bad.push([
          el.className,
          el.id,
          el.textContent.slice(0, 20),
          el.scrollWidth,
          el.clientWidth,
          Math.round(r.left),
          Math.round(r.right),
        ]);
    }
    const ids = Array.from(document.querySelectorAll("[id]"), (el) => el.id);
    const rail = document.querySelector("#rail").getBoundingClientRect();
    return {
      bad: bad.slice(0, 14),
      overflow: document.documentElement.scrollWidth - innerWidth,
      repeated: ids.length - new Set(ids).size,
      bottom: Math.abs(innerHeight - rail.bottom) < 1,
      rail: rail.width,
    };
  });
  console.log(tab, width, evidence);
  assert.equal(evidence.repeated, 0);
  assert.deepEqual(evidence.bad, [], tab + " at " + width + " clips data");
  assert(evidence.overflow <= 1 && evidence.bottom);
  assert.equal(evidence.rail, width <= 860 ? width : 56);
}

async function save(page, tab) {
  const promise = page.waitForEvent("download");
  await page.locator("#download").click();
  const item = await promise;
  assert.equal(item.suggestedFilename(), "digital-" + tab + ".csv");
  const data = readFileSync(await item.path(), "utf8")
    .trim()
    .split(/\r?\n/);
  assert.equal(data.length, { probe: 5, frames: 297, coverage: 8, sequence: 9 }[tab]);
  console.log("download", tab, data.length - 1, sha(data.join("\n")));
  return data;
}

async function operate(page, tab) {
  const loc = (s) => page.locator(s);
  const text = (s) => loc(s).innerText();
  const hit = (s) => loc(s).first().click();
  if (tab === "probe") {
    assert.match(await text("#exposed"), /3\/3/);
    assert.equal(await loc("#matrix .word.changed").count(), 6);
    await hit("#saved [data-choice='79']");
    assert.match(await text("#exposed"), /0\/3/);
    await loc("#operand").fill("10");
    assert.match(await text("#exposed"), /2\/3/);
    await loc("#operand").fill("256");
    assert(await loc("#download").isDisabled());
    await hit("#first");
    assert(await loc("#download").isEnabled());
    await loc("#origin").selectOption("linux");
    assert.match(await text("#matrix"), /17 \+ 28/);
    await hit('[data-fault="1"][data-byte="1"]');
    assert.match(await text("#bits"), /Changed bit 5/);
    await loc("#map").focus();
    await page.keyboard.press("ArrowRight");
    assert.equal(await loc("#operand").inputValue(), "11");
    assert(!(await loc("#toFrames").isVisible()));
    await hit('rect[data-a="10"]');
    await hit("#toFrames");
    assert.equal(await loc("#fault").inputValue(), "1");
    assert.match(await text("#strict"), /rejected/);
    await hit('[data-view="probe"]');
  } else if (tab === "frames") {
    for (const item of ["0", "1", "2"]) {
      await loc("#fault").selectOption(item);
      await hit('#savedFrames [data-choice="266"]');
      assert.match(await text("#strict"), /rejected/);
      assert.match(await text("#crc"), /CRC valid/);
      assert((await loc("#bytes .changed").count()) >= 2);
      await hit('[data-frame="0"]');
      assert.equal(await loc("#bytes .changed").count(), 0);
      await hit('#savedFrames [data-choice="28"]');
      assert.match(await text("#strict"), /passed/);
      await hit('[data-frame="7"]');
    }
    await loc("#fault").selectOption("1");
    await hit('#savedFrames [data-choice="79"]');
    await loc("#capture").selectOption("0");
    assert.match(await text("#strict"), /passed/);
    await hit("#goStop");
    assert.equal(await loc("#capture").inputValue(), "2");
    assert.match(await text("#strict"), /rejected/);
    assert.match(await text("#stopLead"), /79 after 2 edges/);
    assert(await loc("#goStop").isDisabled());
    await assess(page, tab, 320);
    const receipt = await save(page, tab);
    assert(receipt[1].includes('"79","slow","2","2","first rejection"'));
    await loc("#capture").selectOption("4");
    assert.match(await text("#stopNote"), /after the required stop/);
    await loc("#fault").selectOption("0");
    await hit("#goStop");
    assert.equal(await loc("#capture").inputValue(), "1");
    assert.match(await text("#stopLead"), /266 after 1 edge/);
    assert.match(await text("#strict"), /rejected/);
  } else if (tab === "coverage") {
    const row = () =>
      loc('[data-key="joint"] .amount').evaluateAll((els) =>
        els.map((el) => el.lastChild.nodeValue),
      );
    assert.deepEqual(await row(), ["301", "196", "353", "1,622"]);
    await hit('#budget [data-choice="1"]');
    assert.deepEqual((await row()).slice(-1), ["850"]);
    await loc("#image").selectOption("four");
    await loc("#unit").selectOption("1");
    assert.match(await text("#denominator"), /742 labels/);
    assert.deepEqual(await row(), ["224", "398", "120", "742"]);
  } else {
    assert.match(await text("#decision"), /Class 19/);
    await loc("#scenario").selectOption("wrong");
    await loc("#where").selectOption("11");
    assert.match(await text("#decision"), /Class 19/);
    await loc("#scenario").selectOption("double");
    assert.match(await text("#decision"), /Wrong class 19/);
    assert(await loc("#sample").isDisabled());
    await loc("#scenario").selectOption("detect");
    await loc("#bank").selectOption("original");
    assert.match(await text("#decision"), /Healthy function/);
    await loc("#sample").fill("486");
    assert(await loc("#download").isDisabled());
    await loc("#sample").fill("485");
    assert.match(await text("#decision"), /Different function/);
  }
}

async function run() {
  const browser = await chromium.launch({
    executablePath: process.env.SV_CHROMIUM,
    headless: true,
  });
  try {
    const context = await browser.newContext({
      offline: !compareLive,
      acceptDownloads: true,
      deviceScaleFactor: 1,
      locale: "en-US",
    });
    const page = await context.newPage();
    page.setDefaultTimeout(8000);
    const errors = [],
      network = [];
    page.on("pageerror", (e) => errors.push(String(e)));
    page.on("request", (req) => {
      if (req.url().startsWith("http") && req.resourceType() !== "document")
        network.push(req.url());
    });
    for (const tab of visit === "all" ? tabs : [visit]) {
      const response = await page.goto(compareLive ? remote : pathToFileURL(file).href);
      if (compareLive) {
        assert(response.ok());
        assert.equal(sha(await response.body()), sha(readFileSync(file)), "deployed bytes differ");
      }
      await page.waitForSelector("#active:not([hidden])");
      await page.locator('[data-view="' + tab + '"]').click();
      await page.locator("#" + tab).waitFor({ state: "visible" });
      for (const width of [1440, 1041, 1024, 861, 768, 686, 390, 320]) {
        await page.setViewportSize({ width, height: width < 770 ? 860 : 920 });
        await assess(page, tab, width);
        if ([1440, 390, 320].includes(width))
          await picture(page, tab + width, width !== 320 && visit !== "all");
      }
      await page.locator("details:visible summary").first().click();
      await assess(page, tab, 320);
      await save(page, tab);
      await operate(page, tab);
      await assess(page, tab, 320);
    }
    assert.deepEqual(errors, []);
    assert.deepEqual(network, []);
    console.log(compareLive ? "live" : "offline", "checked", visit, sha(readFileSync(file)));
    await context.close();
  } finally {
    await browser.close();
  }
}
run().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
