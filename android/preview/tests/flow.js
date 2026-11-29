const {chromium, devices} = require('playwright');
const assert = require('assert');
(async () => {
  const out = process.argv[2], base = 'http://127.0.0.1:8765/app/index.html?platform=android';
  const browser = await chromium.launch();
  const ctx = await browser.newContext({...devices['Pixel 7'], deviceScaleFactor: 2});
  const page = await ctx.newPage(); const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  await page.goto(base); await page.waitForTimeout(1500);
  await page.screenshot({path: out + '01-menu.png'});
  await page.tap('#play'); await page.waitForTimeout(500);               // not paired: opens Console setup
  assert.strictEqual(await page.evaluate(() => document.body.dataset.screen), 'console');
  await page.screenshot({path: out + '02-find.png'});
  await page.fill('#host', '192.168.0.42'); await page.tap('#find'); await page.waitForTimeout(1500);
  await page.screenshot({path: out + '03-trust.png'});
  await page.fill('#code', '123456'); await page.tap('#trust'); await page.waitForTimeout(1400);
  await page.tap('#primary'); await page.waitForTimeout(600);
  await page.screenshot({path: out + '04-pairing.png'});
  await page.waitForTimeout(2200);
  assert.ok((await page.textContent('#card-title')).length > 0);
  await page.evaluate(() => { const s=document.querySelector('#console-options'); s.open=false; });
  await page.screenshot({path: out + '05-ready.png'});
  // Start in a game, through the app's own list.
  await page.tap('#game-button'); await page.waitForTimeout(200);
  await page.tap('#game-option-1'); await page.waitForTimeout(400);
  await page.tap('#away summary'); await page.waitForTimeout(200);
  await page.screenshot({path: out + '06-ready-away.png', fullPage: true});
  await page.tap('#home'); await page.waitForTimeout(400);
  await page.screenshot({path: out + '07-menu-ready.png'});
  // Settings screens.
  await page.tap('#settings'); await page.waitForTimeout(400);
  await page.screenshot({path: out + '08-playback.png'});
  await page.evaluate(() => window.orbitBack());
  assert.ok(!(await page.evaluate(() => document.querySelector('dialog[open]'))), 'back closes the dialog');
  await page.tap('#controls'); await page.waitForTimeout(700);
  await page.screenshot({path: out + '09-controls.png'});
  await page.evaluate(() => document.querySelector('#controls-dialog').scrollTo(0, 1250)); await page.waitForTimeout(300);
  await page.screenshot({path: out + '10-controls-pad.png'});
  // Save the touch settings and read them back.
  await page.tap('#touch-opacity-up'); await page.tap('label:has(input[value="large"])');
  await page.tap('#save-controls'); await page.waitForTimeout(400);
  const saved = await page.evaluate(async () => (await (await fetch('api/state')).json()).settings);
  assert.strictEqual(saved.touch_opacity, 80); assert.strictEqual(saved.touch_size, 'large');
  await page.evaluate(() => window.orbitBack());
  await page.tap('#app-settings'); await page.waitForTimeout(300);
  await page.screenshot({path: out + '11-settings.png'});
  await page.evaluate(() => window.orbitBack());
  // Play.
  await page.tap('#play'); await page.waitForTimeout(3200);
  assert.match(await page.textContent('#play'), /Parar/);
  await page.screenshot({path: out + '12-playing-menu.png'});
  console.log('flow passed; errors:', JSON.stringify(errors));
  await browser.close();
})().catch(e => { console.error('FAILED', e.message); process.exit(1); });
