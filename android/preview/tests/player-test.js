const {chromium, devices} = require('playwright');
const assert = require('assert');
(async () => {
  const base = process.argv[2], out = process.argv[3];
  const browser = await chromium.launch();
  const dev = devices['Pixel 7 landscape'];
  const ctx = await browser.newContext({...dev, deviceScaleFactor: 1, userAgent: dev.userAgent + ' OrbitPlayAndroid/0.8.1'});
  const page = await ctx.newPage();
  const errors = []; page.on('pageerror', e => errors.push(e.message));
  await page.goto(base); await page.waitForTimeout(1200);          // stores the session token
  await page.goto(base.split('#')[0] + 'player.html?platform=android'); await page.waitForTimeout(1500);
  await page.screenshot({path: out + '-player.png'});
  await page.tap('#orbit'); await page.waitForTimeout(300);
  await page.screenshot({path: out + '-menu.png'});
  await page.tap('#picture'); await page.tap('#stats-button'); await page.tap('#resume'); await page.waitForTimeout(200);
  await page.screenshot({path: out + '-picture-stats.png'});
  await page.tap('#orbit'); await page.tap('#guide-button'); await page.waitForTimeout(300);
  await page.screenshot({path: out + '-guide.png'});
  await page.tap('#guide-close');
  await page.tap('#orbit'); await page.tap('#keyboard'); await page.waitForTimeout(300);
  await page.screenshot({path: out + '-text.png'});

  // Functional: a stub bridge records what reaches the app.
  const p2 = await ctx.newPage(); p2.on('pageerror', e => errors.push(e.message));
  await p2.addInitScript(() => { window.sent = []; window.commands = []; window.ev=[]; for (const t of ['pointerdown','pointermove','pointerup','pointercancel']) addEventListener(t, e=>window.ev.push(t+':'+e.pointerId+':'+(e.target.className||'').toString().slice(0,12)), true); window.OrbitAndroid = {
    controller: s => window.sent.push(JSON.parse(s)), command: c => window.commands.push(c), vibrate(){}, token: () => sessionStorage.getItem('orbit-play-session') || '' }; });
  await p2.bringToFront();   await p2.goto(base.split('#')[0] + 'player.html?platform=android'); await p2.waitForTimeout(1200);
  const cdp = await ctx.newCDPSession(p2);
  const box = async sel => p2.$eval(sel, el => { const r = el.getBoundingClientRect(); return {x: r.left + r.width/2, y: r.top + r.height/2, w: r.width, h: r.height}; });
  const last = () => p2.evaluate(() => { const s = window.sent[window.sent.length-1]; return s; });
  const touch = (type, points) => cdp.send('Input.dispatchTouchEvent', {type, touchPoints: points.map((p, i) => ({x: p.x, y: p.y, id: p.id ?? i}))});
  const dpad = await box('[data-part="dpad"] .dpad'), stick = await box('[data-part="left_stick"] .stick'), cross = await box('[data-button="cross"]');
  // Diagonal up-right on the d-pad with one thumb, the left stick fully right with another, cross with a third.
  await touch('touchStart', [{x: dpad.x + dpad.w*.42, y: dpad.y - dpad.h*.42, id: 1}]);
  await touch('touchStart', [{x: dpad.x + dpad.w*.42, y: dpad.y - dpad.h*.42, id: 1}, {x: stick.x, y: stick.y, id: 2}]);
  await touch('touchMove', [{x: dpad.x + dpad.w*.42, y: dpad.y - dpad.h*.42, id: 1}, {x: stick.x + stick.w, y: stick.y, id: 2}]);
  await touch('touchStart', [{x: dpad.x + dpad.w*.42, y: dpad.y - dpad.h*.42, id: 1}, {x: stick.x + stick.w, y: stick.y, id: 2}, {x: cross.x, y: cross.y, id: 3}]);
  await p2.waitForTimeout(100);
  let s = await last();
  assert.deepStrictEqual(s.buttons.sort(), ['cross', 'right', 'up']);
  assert.deepStrictEqual(s.left, [1, 0]);
  await p2.screenshot({path: out + '-pressed.png'});
  // Sliding the d-pad thumb down to the left lets up and right go.
  await touch('touchMove', [{x: dpad.x - dpad.w*.42, y: dpad.y + dpad.h*.42, id: 1}, {x: stick.x + stick.w, y: stick.y, id: 2}, {x: cross.x, y: cross.y, id: 3}]);
  await p2.waitForTimeout(100); s = await last();
  assert.deepStrictEqual(s.buttons.sort(), ['cross', 'down', 'left']);
  await touch('touchEnd', []); await p2.waitForTimeout(100); s = await last();
  assert.deepStrictEqual(s.buttons, []); assert.deepStrictEqual(s.left, [0, 0]);
  // A tap on the touchpad sends a finger and a click.
  const tp = await box('.touchpad');
  await touch('touchStart', [{x: tp.x, y: tp.y, id: 5}]); await p2.waitForTimeout(60);
  s = await last(); assert.strictEqual(s.touches.length, 1); assert.ok(Math.abs(s.touches[0].x - 960) < 30, JSON.stringify(s.touches));
  await touch('touchEnd', []); await p2.waitForTimeout(60);
  const clicked = await p2.evaluate(() => window.sent.some(s => s.buttons.includes('touchpad')));
  assert.ok(clicked, 'touchpad click');
  // R2 is analogue at full press.
  const r2 = await box('[data-button="r2"]');
  await touch('touchStart', [{x: r2.x, y: r2.y, id: 6}]); await p2.waitForTimeout(60); s = await last(); assert.strictEqual(s.r2, 1);
  await touch('touchEnd', []); await p2.waitForTimeout(60); s = await last(); assert.strictEqual(s.r2, 0);
  // An Xbox controller: the buttons hide and the whole screen is the touchpad.
  await p2.evaluate(() => OrbitPlayer.update({controller: {connected: true, kind: 'xbox', touchpad: false}}));
  assert.ok(await p2.$eval('#pad', el => el.classList.contains('away')));
  assert.ok(await p2.$eval('#screenpad', el => !el.hidden), 'screen is the touchpad');
  await p2.evaluate(() => { window.sent = []; });
  await touch('touchStart', [{x: 100, y: 300, id: 7}]); await p2.waitForTimeout(60);
  await touch('touchMove', [{x: 700, y: 300, id: 7}]); await p2.waitForTimeout(60);
  s = await last(); assert.strictEqual(s.touches.length, 1); assert.ok(s.touches[0].x > 1300, JSON.stringify(s.touches));
  assert.deepStrictEqual(s.buttons, [], 'a swipe presses nothing');
  await touch('touchEnd', []); await p2.waitForTimeout(60);
  await touch('touchStart', [{x: 450, y: 200, id: 8}]); await touch('touchEnd', []); await p2.waitForTimeout(60);
  assert.ok(await p2.evaluate(() => window.sent.some(s => s.buttons.includes('touchpad'))), 'a tap clicks');
  await p2.screenshot({path: out + '-xbox.png'});
  // A DualSense has its own touchpad: the screen is left alone.
  await p2.evaluate(() => OrbitPlayer.update({controller: {connected: true, kind: 'ps5', touchpad: true}}));
  assert.ok(await p2.$eval('#screenpad', el => el.hidden)); assert.ok(await p2.$eval('#pad', el => el.classList.contains('away')));
  await touch('touchStart', [{x: 450, y: 200, id: 9}]); await touch('touchEnd', []); await p2.waitForTimeout(60);
  assert.ok(await p2.$eval('#pad', el => el.classList.contains('away')), 'a touch does not bring the buttons back while a controller is on');
  // Unplugged: the buttons come back.
  await p2.evaluate(() => OrbitPlayer.update({controller: {connected: false}}));
  assert.ok(!(await p2.$eval('#pad', el => el.classList.contains('away'))));
  await p2.evaluate(() => OrbitPlayer.update({controller: {connected: true, kind: 'xbox', touchpad: false}}));
  await p2.tap('#orbit'); await p2.tap('#mic'); await p2.tap('#mini'); await p2.tap('#stop');
  assert.deepStrictEqual(await p2.evaluate(() => window.commands), ['mic', 'mini', 'stop']);
  assert.strictEqual(await p2.evaluate(() => OrbitPlayer.back()), true);
  // Edit layout from the player's own menu: drag the face buttons, Done hands the layout to the app.
  await p2.evaluate(() => { window.layouts = []; OrbitAndroid.layout = j => window.layouts.push(JSON.parse(j)); OrbitPlayer.update({controller: {connected: false}}); });
  await p2.evaluate(() => { if (!document.querySelector('#menu').hidden) OrbitPlayer.back(); });
  await p2.tap('#orbit'); await p2.tap('#edit-layout'); await p2.waitForTimeout(100);
  assert.strictEqual(await p2.evaluate(() => document.documentElement.dataset.mode), 'edit');
  const face = await box('[data-part="face"]');
  await touch('touchStart', [{x: face.x, y: face.y, id: 20}]);
  await touch('touchMove', [{x: face.x - 80, y: face.y - 30, id: 20}]);
  await touch('touchEnd', []);
  await p2.tap('#edit-done'); await p2.waitForTimeout(100);
  const saved = await p2.evaluate(() => window.layouts);
  assert.strictEqual(saved.length, 1); assert.ok(saved[0].face.x < .875, JSON.stringify(saved));
  assert.strictEqual(await p2.evaluate(() => document.documentElement.dataset.mode), 'play');
  // The PS5 asks for text and closes it itself.
  await p2.evaluate(() => { window.texts = []; OrbitAndroid.text = (v, d) => window.texts.push([v, d]); OrbitPlayer.askText(null, 'Astro'); });
  assert.ok(await p2.$eval('#text', el => !el.hidden)); assert.strictEqual(await p2.$eval('#text-input', el => el.value), 'Astro');
  await p2.evaluate(() => OrbitPlayer.closeText());
  assert.ok(await p2.$eval('#text', el => el.hidden));
  console.log('player tests passed; errors:', JSON.stringify(errors));
  await browser.close();
})().catch(e => { console.error('FAILED', e.stack); process.exit(1); });
