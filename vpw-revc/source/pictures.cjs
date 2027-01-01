// node pictures.cjs [name ...]   Turns the built posters into PNGs, or only the ones named. Uses Chrome and playwright-core.
'use strict';
const path = require('node:path'), fs = require('node:fs'), { pathToFileURL } = require('node:url');
const { chromium } = require(process.env.PLAYWRIGHT_CORE || 'playwright-core');
(async () => {
  const browser = await chromium.launch({ channel: 'chrome', headless: true });
  for (const [poster, name, width, scale] of [['poster-wiring', 'wiring-picture', 2220, 1.5], ['poster-obd', 'obd-plug-picture', 1760, 1.25], ['poster-solder', 'transistor-soldering', 1680, 1.5], ['poster-compare', 'desk-and-car', 2220, 1.5], ['poster-meter', 'meter-check', 1800, 1.25]]) {
    const file = path.join(__dirname, poster + '.built.html'), only = process.argv.slice(2); if (only.length && !only.includes(name)) { fs.rmSync(file, { force: true }); continue; }
    const page = await browser.newPage({ viewport: { width, height: 1200 }, deviceScaleFactor: scale });
    await page.goto(pathToFileURL(file).href); await page.evaluate(() => document.fonts.ready); await page.waitForTimeout(300);
    await page.screenshot({ path: path.join(__dirname, '..', name + '.png'), fullPage: true }); fs.unlinkSync(file); console.log('saved', name + '.png');
  }
  await browser.close();
})();
