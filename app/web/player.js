// The Android player's layer. The app decodes the PS5's video under this transparent page and
// gives it a bridge, window.OrbitAndroid:
//   controller(json)  the on-screen controller's state, sent on every change (and the screen's
//                     touches when it stands in for the touchpad of a controller without one)
//   command(name)     mic, sound, picture, stats, keyboard, mini, fullscreen, stop
//   text(value, done) what was typed for the PS5; vibrate(ms); layout(json) from Edit layout
//   token()           the interface's session token, for the page's own API calls
// and calls back window.OrbitPlayer.update({...}), .askText(label, text) and .back().
// update({controller: {connected, kind, touchpad}}) tells it about a physical controller: kind is
// 'ps5', 'ps4', 'xbox', 'switch' or 'other'; touchpad says whether it has one of its own.
// Without a bridge the page is a preview: a stand-in picture, and the menu answers by itself.
'use strict';
const $ = id => document.getElementById(id);
const bridge = window.OrbitAndroid || null;
let options = {};
try { options = JSON.parse(decodeURIComponent(location.hash.slice(1)) || '{}'); } catch (error) {}
// Edit layout: opened from Controls (mode=edit), or from the player's own menu during a stream.
const FROM_CONTROLS = options.mode === 'edit';
let EDIT = FROM_CONTROLS;
const DEMO = !bridge && !FROM_CONTROLS;
document.documentElement.dataset.mode = EDIT ? 'edit' : 'play';
document.documentElement.dataset.demo = String(DEMO);

let catalogue = {};
function t(text, values) {
  const phrase = catalogue[text] || text;
  return values ? phrase.replace(/\{(\w+)\}/g, (match, name) => name in values ? String(values[name]) : match) : phrase;
}
function translatePage() {
  for (const el of document.querySelectorAll('[data-i18n]')) {
    const phrase = catalogue[el.innerHTML.replace(/\s+/g, ' ').trim()];
    if (phrase) el.innerHTML = phrase;
  }
  for (const name of ['aria-label', 'title'])
    for (const el of document.querySelectorAll('[' + name + ']')) {
      const phrase = catalogue[el.getAttribute(name)];
      if (phrase) el.setAttribute(name, phrase);
    }
}
const token = (bridge && bridge.token && bridge.token()) || (() => { try { return sessionStorage.getItem('orbit-play-session') || ''; } catch (error) { return ''; } })();
async function api(path) {
  const response = await fetch('api/' + path, {headers: {Authorization: 'Bearer ' + token}});
  if (!response.ok) throw new Error('api');
  return response.json();
}

// ---- The controller's parts, where they sit as they come (centre, as a fraction of the screen).
const DEFAULT_LAYOUT = {
  l2: {x: .075, y: .1}, l1: {x: .2, y: .1}, r1: {x: .8, y: .1}, r2: {x: .925, y: .1},
  create: {x: .33, y: .1}, options: {x: .67, y: .1}, touchpad: {x: .5, y: .25},
  dpad: {x: .125, y: .52}, face: {x: .875, y: .52},
  left_stick: {x: .3, y: .78}, right_stick: {x: .7, y: .78},
  l3: {x: .415, y: .9}, ps: {x: .5, y: .9}, r3: {x: .585, y: .9},
  // The Orbit button (the menu) is not part of the pad: it stays when the pad is hidden.
  orbit: {x: .5, y: .07},
};
const SIZES = {small: .82, medium: 1, large: 1.18};
const arrow = turn => `<svg viewBox="0 0 8 8" aria-hidden="true"><path d="M4 1 7 6H1z" fill="currentColor" transform="rotate(${turn} 4 4)"/></svg>`;
const GLYPHS = {
  triangle: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4 21 19H3z"/></svg>',
  circle: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="7.5"/></svg>',
  cross: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 5 19 19M19 5 5 19"/></svg>',
  square: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 5h14v14H5z"/></svg>',
};
const PART_HTML = {
  l2: '<div class="key trigger" data-button="l2">L2<span class="fill"></span></div>',
  r2: '<div class="key trigger" data-button="r2">R2<span class="fill"></span></div>',
  l1: '<div class="key shoulder" data-button="l1">L1</div>', r1: '<div class="key shoulder" data-button="r1">R1</div>',
  create: '<div class="key small" data-button="create" aria-label="Create"><svg class="icon" viewBox="0 0 12 12" aria-hidden="true"><path d="M3 2v8M6 2v8M9 2v8"/></svg></div>',
  options: '<div class="key small" data-button="options" aria-label="Options"><svg class="icon" viewBox="0 0 12 12" aria-hidden="true"><path d="M2 3h8M2 6h8M2 9h8"/></svg></div>',
  touchpad: '<div class="touchpad" data-button="touchpad"><span data-i18n>Swipe here for the touchpad</span></div>',
  dpad: '<div class="dpad">' + ['up', 'right', 'down', 'left'].map((name, i) =>
    `<div class="key at-${name}" data-button="${name}">${arrow(i * 90)}</div>`).join('') + '</div>',
  face: '<div class="face">' + [['north', 'triangle'], ['east', 'circle'], ['south', 'cross'], ['west', 'square']].map(([at, name]) =>
    `<div class="key at-${at}" data-button="${name}" aria-label="${name}">${GLYPHS[name]}</div>`).join('') + '</div>',
  left_stick: '<div class="stick" data-stick="left"><div class="knob">L</div></div>',
  right_stick: '<div class="stick" data-stick="right"><div class="knob">R</div></div>',
  l3: '<div class="key round" data-button="l3">L3</div>', r3: '<div class="key round" data-button="r3">R3</div>',
  ps: '<div class="key ps" data-button="ps" aria-label="PS button"><img src="brand/orbit-mark.png" alt=""></div>',
};

let settings = {touch: true, touch_size: 'medium', touch_opacity: 50, touch_vibrate: true, touch_layout: {}, picture: 'fit', sound: true};
let layout = {};
const parts = {};
function place(name) {
  const at = {...DEFAULT_LAYOUT[name], scale: 1, ...(layout[name] || {})};
  const el = parts[name];
  if (name === 'orbit') {
    // Fixed to the screen, over the same area as the pad.
    const r = $('pad').getBoundingClientRect(), w = r.width || innerWidth, h = r.height || innerHeight;
    el.style.left = (r.left + at.x * w) + 'px'; el.style.top = (r.top + at.y * h) + 'px'; el.style.setProperty('--s', at.scale);
    return;
  }
  el.style.left = (at.x * 100) + '%'; el.style.top = (at.y * 100) + '%'; el.style.setProperty('--s', at.scale);
}
function build() {
  const pad = $('pad'); pad.textContent = '';
  parts.orbit = $('orbit'); parts.orbit.dataset.part = 'orbit'; place('orbit');
  for (const name of Object.keys(DEFAULT_LAYOUT)) {
    if (name === 'orbit') continue;
    const el = document.createElement('div');
    el.className = 'part'; el.dataset.part = name; el.innerHTML = PART_HTML[name];
    parts[name] = el; pad.append(el); place(name);
  }
}
function applySettings() {
  const root = document.documentElement.style;
  root.setProperty('--pad-alpha', String((settings.touch_opacity || 70) / 100));
  root.setProperty('--pad-scale', String(SIZES[settings.touch_size] || 1));
  document.documentElement.dataset.picture = settings.picture || 'fit';
  layout = JSON.parse(JSON.stringify(settings.touch_layout || {}));
  for (const name in parts) place(name);
}

// ---- Playing: each finger belongs to the part it touched first, as a thumb on a real controller.
const output = {buttons: new Set(), left: [0, 0], right: [0, 0], l2: 0, r2: 0, touches: []};
const fingers = new Map();
let sendQueued = false, touchId = 0;
function send() {
  if (sendQueued) return;
  sendQueued = true;
  requestAnimationFrame(() => {
    sendQueued = false;
    const state = {buttons: [...output.buttons], left: output.left, right: output.right, l2: output.l2, r2: output.r2, touches: output.touches};
    if (bridge && bridge.controller) bridge.controller(JSON.stringify(state));
  });
}
function vibrate() {
  if (settings.touch_vibrate === false) return;
  if (bridge && bridge.vibrate) bridge.vibrate(12); else if (navigator.vibrate) navigator.vibrate(12);
}
function centreOf(el) { const r = el.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2, r.width / 2]; }
function buttonsAt(part, x, y) {
  const name = part.dataset.part;
  if (name === 'dpad') {
    // Diagonals press two directions, as on a real d-pad.
    const [cx, cy, half] = centreOf(part.firstElementChild);
    const dx = (x - cx) / half, dy = (y - cy) / half, found = [];
    if (Math.hypot(dx, dy) < .18) return found;
    if (dy < -.38) found.push('up'); if (dy > .38) found.push('down');
    if (dx < -.38) found.push('left'); if (dx > .38) found.push('right');
    return found;
  }
  if (name === 'face') {
    let best = null, distance = Infinity;
    for (const key of part.querySelectorAll('[data-button]')) {
      const [kx, ky] = centreOf(key), d = Math.hypot(x - kx, y - ky);
      if (d < distance) { best = key.dataset.button; distance = d; }
    }
    return best ? [best] : [];
  }
  const key = part.querySelector('[data-button]');
  return key && key.dataset.button !== 'touchpad' ? [key.dataset.button] : [];
}
function setHeld(finger, next) {
  const before = finger.buttons || [];
  finger.buttons = next;
  for (const name of before) if (!next.includes(name)) release(name);
  for (const name of next) if (!before.includes(name)) press(name);
}
function holders(name) { let count = 0; for (const f of fingers.values()) if ((f.buttons || []).includes(name)) count++; return count; }
function press(name) {
  if (!output.buttons.has(name)) vibrate();
  output.buttons.add(name);
  if (name === 'l2' || name === 'r2') output[name] = 1;
  mark(name, true);
}
function release(name) {
  // Another finger may still hold the same button.
  if (holders(name)) return;
  output.buttons.delete(name);
  if (name === 'l2' || name === 'r2') output[name] = 0;
  mark(name, false);
}
function mark(name, down) {
  for (const el of document.querySelectorAll(`[data-button="${name}"]`)) el.classList.toggle('held', down);
}
function moveStick(finger, x, y) {
  const [cx, cy, half] = centreOf(finger.stickEl);
  let dx = (x - cx) / half, dy = (y - cy) / half;
  const length = Math.hypot(dx, dy);
  if (length > 1) { dx /= length; dy /= length; }
  output[finger.stick] = [Math.round(dx * 1000) / 1000, Math.round(dy * 1000) / 1000];
  // The knob is 13 of the stick's 31 units: it travels 9 units, 69% of its own width, each way.
  finger.stickEl.querySelector('.knob').style.translate = `${dx * 69}% ${dy * 69}%`;
}
function touchAt(finger, x, y) {
  const r = finger.padEl.getBoundingClientRect();
  const tx = Math.max(0, Math.min(1, (x - r.left) / r.width)), ty = Math.max(0, Math.min(1, (y - r.top) / r.height));
  // The PS5's touchpad is 1920 by 942.
  const point = {id: finger.touch, x: Math.round(tx * 1919), y: Math.round(ty * 941)};
  output.touches = output.touches.filter(p => p.id !== finger.touch).concat(point);
  finger.dot.style.left = (tx * 100) + '%'; finger.dot.style.top = (ty * 100) + '%';
  if (Math.hypot(x - finger.startX, y - finger.startY) > 12) finger.moved = true;
}
function down(event) {
  if (EDIT) return editDown(event);
  const screen = event.target.closest && event.target.closest('#screenpad');
  const part = screen || (event.target.closest && event.target.closest('.part'));
  if (!part) return;
  event.preventDefault();
  part.setPointerCapture(event.pointerId);
  const finger = {part, buttons: []};
  fingers.set(event.pointerId, finger);
  const stick = part.querySelector('[data-stick]');
  const touchpad = screen || part.querySelector('.touchpad');
  if (stick) {
    finger.stick = stick.dataset.stick; finger.stickEl = stick; stick.classList.add('held');
    moveStick(finger, event.clientX, event.clientY);
  } else if (touchpad) {
    finger.padEl = touchpad; finger.touch = (touchId = (touchId + 1) % 128); finger.startX = event.clientX; finger.startY = event.clientY; finger.started = Date.now();
    finger.dot = document.createElement('span'); finger.dot.className = 'finger'; touchpad.append(finger.dot); touchpad.classList.add('held');
    touchAt(finger, event.clientX, event.clientY);
  } else setHeld(finger, buttonsAt(part, event.clientX, event.clientY));
  send();
}
function move(event) {
  if (EDIT) return editMove(event);
  const finger = fingers.get(event.pointerId);
  if (!finger) return;
  if (finger.stick) moveStick(finger, event.clientX, event.clientY);
  else if (finger.padEl) touchAt(finger, event.clientX, event.clientY);
  else if (['dpad', 'face'].includes(finger.part.dataset.part)) setHeld(finger, buttonsAt(finger.part, event.clientX, event.clientY));
  send();
}
function up(event) {
  if (EDIT) return editUp(event);
  const finger = fingers.get(event.pointerId);
  if (!finger) return;
  fingers.delete(event.pointerId);
  if (finger.stick) {
    output[finger.stick] = [0, 0]; finger.stickEl.classList.remove('held');
    finger.stickEl.querySelector('.knob').style.translate = '';
  } else if (finger.padEl) {
    output.touches = output.touches.filter(p => p.id !== finger.touch);
    finger.dot.remove();
    if (![...fingers.values()].some(f => f.padEl)) finger.padEl.classList.remove('held');
    // A short tap without a slide is also the touchpad's click.
    if (!finger.moved && Date.now() - finger.started < 220) {
      press('touchpad'); send();
      setTimeout(() => { release('touchpad'); send(); }, 90);
    }
  } else setHeld(finger, []);
  send();
}
const pad = $('pad');
pad.addEventListener('pointerdown', down);
pad.addEventListener('pointermove', move);
pad.addEventListener('pointerup', up);
pad.addEventListener('pointercancel', up);
// In Edit layout the Orbit button moves and resizes like the pad's parts.
for (const [type, fn] of [['pointerdown', editDown], ['pointermove', editMove], ['pointerup', editUp], ['pointercancel', editUp]])
  $('orbit').addEventListener(type, event => { if (EDIT) fn(event); });
$('orbit').addEventListener('wheel', event => {
  if (!EDIT) return;
  event.preventDefault();
  const at = layout.orbit = {...DEFAULT_LAYOUT.orbit, scale: 1, ...(layout.orbit || {})};
  at.scale = Math.round(Math.max(.5, Math.min(2, at.scale * (event.deltaY < 0 ? 1.06 : 1 / 1.06))) * 1e4) / 1e4;
  place('orbit');
}, {passive: false});
addEventListener('resize', () => parts.orbit && place('orbit'));
const screenpad = $('screenpad');
for (const [name, handler] of [['pointerdown', down], ['pointermove', move], ['pointerup', up], ['pointercancel', up]]) screenpad.addEventListener(name, handler);
document.addEventListener('contextmenu', event => event.preventDefault());
// Leaving the app or the page lets every input go, as the desktop player does.
function releaseAll() {
  for (const [id, finger] of fingers) up({pointerId: id, clientX: 0, clientY: 0, target: finger.part});
}
document.addEventListener('visibilitychange', () => { if (document.hidden) releaseAll(); });

// A connected controller hides the on-screen one. A controller without a touchpad gets the whole
// screen as its touchpad; with none connected, touching the screen brings the buttons back.
let controllerConnected = false, controllerTouchpad = false, padHidden = false;
function syncScreenpad() {
  const on = !EDIT && controllerConnected && !controllerTouchpad && padHidden && settings.touch_screen_pad !== false;
  if (!on && !screenpad.hidden) releaseAll();
  screenpad.hidden = !on;
  return on;
}
function showPad() { pad.classList.remove('away'); padHidden = false; syncScreenpad(); syncMenu(); }
function hidePad() { releaseAll(); pad.classList.add('away'); padHidden = true; syncScreenpad(); syncMenu(); }
document.addEventListener('pointerdown', event => {
  if (!EDIT && padHidden && !controllerConnected && settings.touch !== false && !event.target.closest('.menu,.orbit,.guide,.text-entry')) showPad();
}, true);

// ---- The Orbit menu: the desktop's player bar.
const PICTURES = ['fit', 'fill', 'stretch'];
const PICTURE_NAMES = {fit: 'Fit', fill: 'Fill', stretch: 'Stretch'};
const view = {mic: false, sound: true, stats: false, user: '', fullscreen: true};
function syncMenu() {
  $('mic').textContent = view.mic ? t('Mic on') : t('Mic off'); $('mic').classList.toggle('on', view.mic);
  $('sound').textContent = view.sound ? t('Sound on') : t('Sound off'); $('sound').classList.toggle('on', view.sound);
  $('picture').textContent = t('Picture') + ': ' + t(PICTURE_NAMES[settings.picture || 'fit']);
  $('stats-button').classList.toggle('on', view.stats);
  $('fullscreen').classList.toggle('on', view.fullscreen);
  $('touch-toggle').textContent = padHidden ? t('Show controls') : t('Hide controls');
  $('menu-user').textContent = view.user;
  // In the app the stats are a small native label: nothing is drawn over the video from here.
  $('stats').hidden = !view.stats || !!bridge;
}
let noticeTimer = null;
function notice(text) {
  $('notice').textContent = text; $('notice').hidden = false;
  clearTimeout(noticeTimer); noticeTimer = setTimeout(() => { $('notice').hidden = true; }, 1600);
}
function openMenu(open) {
  if (open) releaseAll();
  $('menu').hidden = !open; $('orbit').setAttribute('aria-expanded', String(open));
  if (open) syncMenu();
}
$('orbit').addEventListener('click', () => { if (!EDIT) openMenu($('menu').hidden); });
$('resume').addEventListener('click', () => openMenu(false));
function command(name) {
  if (name === 'picture') {
    settings.picture = PICTURES[(PICTURES.indexOf(settings.picture || 'fit') + 1) % PICTURES.length];
    document.documentElement.dataset.picture = settings.picture;
    notice(t('PICTURE: {name}', {name: t(PICTURE_NAMES[settings.picture]).toUpperCase()}));
  } else if (name === 'touch') { padHidden ? showPad() : hidePad(); openMenu(false); }
  else if (name === 'guide') { openMenu(false); openGuide(); }
  else if (name === 'keyboard') { openMenu(false); askText(t('TYPE ON THE PS5'), ''); }
  else if (name === 'edit_layout') { openMenu(false); startEdit(); }
  else if (DEMO) {
    if (name === 'mic' || name === 'sound' || name === 'stats' || name === 'fullscreen') view[name] = !view[name];
    if (name === 'mini') notice(t('MINI PLAYER'));
    if (name === 'stop') notice(t('Stream ended. Ready when you are.'));
  }
  if (name === 'stats' && !DEMO) view.stats = !view.stats;
  if (bridge && bridge.command && !['touch', 'guide', 'keyboard', 'edit_layout'].includes(name)) bridge.command(name);
  // A preview tells the page around it, which stands in for the app.
  if (DEMO && window.top !== window) window.top.postMessage({type: 'orbit-preview-command', command: name}, '*');
  syncMenu();
}
for (const button of document.querySelectorAll('[data-command]')) button.addEventListener('click', () => command(button.dataset.command));

// ---- The controls guide, as the desktop's F1 guide, for the screen and for a controller.
function openGuide() {
  const groups = [[t('MOVE & LOOK'), [['▲ ▶ ▼ ◀', t('D-pad / menus')], ['L', t('Left stick')], ['R', t('Right stick / look')],
    ['✕', t('Cross / confirm')], ['○', t('Circle / back')], ['□  △', t('Square / Triangle')], ['L1 / R1', 'L1 / R1']]],
  [t('MORE ACTIONS'), [['L2 / R2', 'L2 / R2'], ['L3 / R3', 'L3 / R3'], ['Options / Create', t('Options / Create')], ['PS', t('PS button')],
    [t('Touchpad'), t('Touchpad click')], [t('Menu'), t('Microphone on/off')], [t('Menu'), t('PS5 sound on/off')],
    [t('Menu'), t('Picture fit')], [t('Menu'), t('Mini player')], [t('Menu'), t('Stream stats')]]]];
  const box = $('guide-groups'); box.textContent = '';
  for (const [title, rows] of groups) {
    const column = document.createElement('div');
    const heading = document.createElement('h2'); heading.textContent = title; column.append(heading);
    for (const [control, action] of rows) {
      const row = document.createElement('div'); row.className = 'guide-row';
      const what = document.createElement('span'); what.textContent = action;
      const which = document.createElement('b'); which.textContent = control;
      row.append(what, which); column.append(row);
    }
    box.append(column);
  }
  releaseAll(); $('guide').hidden = false;
}
$('guide-close').addEventListener('click', () => { $('guide').hidden = true; });

// ---- Typing on the PS5: Android's keyboard, as the desktop player's text box.
function askText(label, text) {
  releaseAll();
  $('text-label').textContent = label || t('TYPE ON THE PS5');
  $('text-input').value = text || ''; $('text').hidden = false;
  // Focused at once, inside the tap, so Android opens its keyboard.
  $('text-input').focus();
}
$('text').addEventListener('submit', event => {
  event.preventDefault();
  if (bridge && bridge.text) bridge.text($('text-input').value, true);
  $('text').hidden = true; $('text-input').blur();
});
$('text-input').addEventListener('input', () => { if (bridge && bridge.text) bridge.text($('text-input').value, false); });
$('text-ps5').addEventListener('click', () => { if (bridge && bridge.command) bridge.command('ps5_keyboard'); $('text').hidden = true; $('text-input').blur(); });

// ---- Edit layout: drag a part, pinch it (or turn the mouse wheel over it) to resize it.
const editing = new Map();
let editStart = null;
function editDown(event) {
  const part = event.target.closest && event.target.closest('.part, #orbit');
  if (!part) return;
  event.preventDefault(); part.setPointerCapture(event.pointerId);
  const name = part.dataset.part;
  const at = {...DEFAULT_LAYOUT[name], scale: 1, ...(layout[name] || {})};
  editing.set(event.pointerId, {name, x: event.clientX, y: event.clientY});
  const same = [...editing.values()].filter(e => e.name === name);
  editStart = {name, at: {...at}, distance: same.length === 2 ? Math.hypot(same[0].x - same[1].x, same[0].y - same[1].y) : 0,
    x: event.clientX, y: event.clientY};
  part.classList.add('moving');
}
function editMove(event) {
  const finger = editing.get(event.pointerId);
  if (!finger || !editStart) return;
  finger.x = event.clientX; finger.y = event.clientY;
  const name = finger.name, same = [...editing.values()].filter(e => e.name === name);
  const at = layout[name] = {...editStart.at};
  if (same.length === 2 && editStart.distance) {
    at.scale = Math.max(.5, Math.min(2, editStart.at.scale * Math.hypot(same[0].x - same[1].x, same[0].y - same[1].y) / editStart.distance));
  } else {
    const r = pad.getBoundingClientRect();
    at.x = Math.max(0, Math.min(1, editStart.at.x + (event.clientX - editStart.x) / r.width));
    at.y = Math.max(0, Math.min(1, editStart.at.y + (event.clientY - editStart.y) / r.height));
  }
  at.x = Math.round(at.x * 1e4) / 1e4; at.y = Math.round(at.y * 1e4) / 1e4; at.scale = Math.round(at.scale * 1e4) / 1e4;
  place(name);
}
function editUp(event) {
  const finger = editing.get(event.pointerId);
  if (!finger) return;
  editing.delete(event.pointerId);
  const rest = [...editing.entries()].find(([, e]) => e.name === finger.name);
  if (rest) {
    // One finger stays: it carries on moving the part from here.
    editStart = {name: finger.name, at: {...DEFAULT_LAYOUT[finger.name], scale: 1, ...(layout[finger.name] || {})}, distance: 0, x: rest[1].x, y: rest[1].y};
  } else { parts[finger.name].classList.remove('moving'); editStart = null; }
}
pad.addEventListener('wheel', event => {
  if (!EDIT) return;
  const part = event.target.closest('.part');
  if (!part) return;
  event.preventDefault();
  const name = part.dataset.part, at = layout[name] = {...DEFAULT_LAYOUT[name], scale: 1, ...(layout[name] || {})};
  at.scale = Math.round(Math.max(.5, Math.min(2, at.scale * (event.deltaY < 0 ? 1.06 : 1 / 1.06))) * 1e4) / 1e4;
  place(name);
}, {passive: false});
function finishEdit(result) {
  if (!FROM_CONTROLS) {
    // In the player: keep it for this stream, and the app saves it for the next ones.
    if (result) { settings.touch_layout = result; if (bridge && bridge.layout) bridge.layout(JSON.stringify(result)); notice(t('Layout saved for your next stream.')); }
    EDIT = false; document.documentElement.dataset.mode = 'play'; $('editbar').hidden = true;
    applySettings(); return;
  }
  if (bridge && bridge.layout) bridge.layout(result ? JSON.stringify(result) : '');
  else if (parent !== window) parent.postMessage({type: 'layout', layout: result}, '*');
}
function startEdit() {
  releaseAll(); showPad(); EDIT = true;
  document.documentElement.dataset.mode = 'edit'; $('editbar').hidden = false;
}
// Answered on release: right after a drag the browser may hold back the click.
const onRelease = (id, fn) => $(id).addEventListener('pointerup', event => { event.preventDefault(); fn(); });
onRelease('edit-done', () => finishEdit(layout));
onRelease('edit-reset', () => { layout = {}; for (const name in parts) place(name); });
onRelease('edit-cancel', () => finishEdit(null));
window.addEventListener('message', event => { if (event.data && event.data.type === 'back' && EDIT) finishEdit(null); });

// ---- What the app tells the page.
window.OrbitPlayer = {
  update(next) {
    if ('settings' in next) { settings = {...settings, ...next.settings}; applySettings(); if (settings.touch === false) hidePad(); }
    for (const name of ['mic', 'sound', 'user', 'fullscreen']) if (name in next) view[name] = next[name];
    if ('picture' in next) { settings.picture = next.picture; document.documentElement.dataset.picture = next.picture; }
    if ('stats' in next) $('stats').textContent = next.stats;
    if ('controller' in next) {
      const c = next.controller, connected = c === true || !!(c && c.connected), touchpad = !!(c && c.touchpad === true);
      if (connected !== controllerConnected || touchpad !== controllerTouchpad) {
        controllerConnected = connected; controllerTouchpad = touchpad;
        if (connected) { hidePad(); if (!screenpad.hidden) notice(t('The screen is now the touchpad')); }
        else if (settings.touch !== false) showPad(); else syncScreenpad();
      }
    }
    if ('notice' in next) notice(next.notice);
    syncMenu();
  },
  askText,
  closeText() { $('text').hidden = true; $('text-input').blur(); },
  command,
  // Android's back button: close what is open, else open the menu; the stream never ends by it.
  back() {
    if (EDIT) { finishEdit(null); return true; }
    if (!$('text').hidden) { $('text').hidden = true; if (bridge && bridge.command) bridge.command('ps5_keyboard'); return true; }
    if (!$('guide').hidden) { $('guide').hidden = true; return true; }
    openMenu($('menu').hidden); return true;
  },
};

async function start() {
  build();
  if (FROM_CONTROLS) {
    settings = {...settings, touch_size: options.size || 'medium', touch_opacity: options.opacity || 50, touch_layout: options.layout || {}};
    $('editbar').hidden = false;
  }
  try {
    const info = await api('i18n');
    catalogue = info.catalogue || {};
    document.documentElement.lang = info.language;
  } catch (error) {}
  if (!FROM_CONTROLS) try {
    const state = await api('state');
    settings = {...settings, ...(state.settings || {})};
    view.user = state.user || ''; view.sound = settings.sound !== false; view.fullscreen = settings.fullscreen !== false;
  } catch (error) {}
  translatePage(); applySettings();
  if (!FROM_CONTROLS && settings.touch === false) hidePad();
  if (DEMO) {
    view.user = view.user || 'Player 1';
    $('stats').textContent = '60 fps · ' + t('Frame time') + ' 4.2 ms\n' + t('Packet loss') + ' 0.0 %\nH.264 · 720p · 10 Mbps\n' + t('Decoder') + ' MediaCodec';
  }
  syncMenu();
}
start();
