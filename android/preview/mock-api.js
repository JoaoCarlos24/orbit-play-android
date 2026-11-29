// A stand-in for Orbit Play's local service (app/orbit_play/service.py), for the clickable preview
// only: it answers the same /api/ calls with the same shapes, walking through Find → Trust → Pair →
// Ready → Playing without a PS5. The catalogues (catalogues.js) are the real ones, Android layer
// included. Nothing here ships in the app.
(function () {
  'use strict';
  const store = {
    get(key) { try { return JSON.parse(sessionStorage.getItem('orbit-preview-' + key)); } catch (error) { return null; } },
    set(key, value) { try { sessionStorage.setItem('orbit-preview-' + key, JSON.stringify(value)); } catch (error) {} },
  };
  const CATALOGUES = window.ORBIT_PREVIEW_CATALOGUES || {};
  const LANGUAGES = window.ORBIT_PREVIEW_LANGUAGES || [['en', 'English'], ['pt-BR', 'Português (Brasil)']];
  const language = () => store.get('language') || 'pt-BR';
  const tr = (text, values) => {
    const phrase = (CATALOGUES[language()] || {})[text] || text;
    return values ? phrase.replace(/\{(\w+)\}/g, (m, n) => n in values ? values[n] : m) : phrase;
  };
  const DEFAULT_SETTINGS = {resolution: 720, fps: 60, bitrate: 10000, reconnect: true, codec: 'h264', hardware_decoding: true,
    rumble: 'normal', triggers: true, haptics: true, sound: true, picture: 'fit', keyboard: true, remote_control: false,
    power_off: false, fullscreen: true, mouse_aim: false, mouse_sensitivity: 5, keys: null, pad: null,
    touch: true, touch_size: 'medium', touch_opacity: 70, touch_vibrate: true, touch_screen_pad: true, touch_layout: {}, motion_aim: false, motion_sensitivity: 5};
  const GAMES = [{id: 'PPSA01234', name: 'Astro Rally', platform: 'ps5'}, {id: 'PPSA05678', name: 'Pixel Knights', platform: 'ps5'},
    {id: 'CUSA00001', name: 'Retro Racer', platform: 'ps4'}];
  let s = store.get('state') || {
    stage: 'find', host: '', user: '', message: '', error: '', busy: false, game: '',
    consoles: [{host: '192.168.0.20', name: 'Sala', console_name: 'PS5', paired: true, away: false, selected: true}],
    settings: DEFAULT_SETTINGS, link: {available: true, configured: false, route: 'home'}, autostart: '', update_check: true,
  };
  s.settings = {...DEFAULT_SETTINGS, ...s.settings};
  s.busy = false;
  const save = () => store.set('state', s);
  function snapshot() {
    const cancellable = s.busy && ['pairing', 'connecting', 'playing', 'reconnecting'].includes(s.stage) || s.stage === 'playing';
    return {...s, cancellable, version: '0.8.1', helper_version: s.user ? '0.8.1' : null, firmware: s.user ? '13.60' : null,
      firmware_tested: true, can_prepare: !!s.user, can_restore: !!s.user, loader: {manager_port: 8084, loader_port: 9021},
      update: {version: '0.8.2', url: '#'}, self_update: true, games: s.user ? GAMES : [], language: language(), platform: 'android'};
  }
  function later(ms, step) { setTimeout(() => { step(); save(); }, ms); }
  function busy(stage, message, ms, then) { s.busy = true; s.stage = stage || s.stage; s.message = message; s.error = ''; later(ms, () => { s.busy = false; then(); }); }
  function fail(message, code) { const e = new Error(message); e.status = 409; e.code = code; throw e; }
  function player(on) { try { (window.top !== window ? window.top : window).postMessage({type: 'orbit-preview-stream', on}, '*'); } catch (error) {} }
  const actions = {
    find(v) {
      const host = String(v.host || '').trim();
      if (!/^(\d{1,3}\.){3}\d{1,3}$/.test(host)) fail(tr('Enter the console address shown on your PS5.'));
      s.host = host;
      const saved = s.consoles.find(c => c.host === host);
      busy('find', tr('Finding…'), 900, () => {
        s.consoles.forEach(c => { c.selected = c.host === host; });
        if (saved && saved.paired) { s.stage = 'ready'; s.user = 'Jogador'; s.message = tr('Paired locally. Your PS5 is ready.'); }
        else { s.stage = 'trust'; s.message = ''; }
      });
    },
    launch(v) { s.host = v.host || s.host; busy(null, tr('Sending the Orbit Play helper to your PS5…'), 1400, () => { s.message = ''; actions.find({host: s.host}); }); },
    replace() { busy(null, tr('Stopping the helper on your PS5…'), 1200, () => { s.message = ''; }); },
    trust(v) {
      if (!/^\d{6}$/.test(v.code || '')) fail(tr('Enter the six-digit trust code shown on your PS5.'));
      busy('trust', tr('Adding this computer…'), 900, () => {
        s.user = 'Jogador'; s.stage = 'pair'; s.message = '';
        if (!s.consoles.some(c => c.host === s.host)) s.consoles.push({host: s.host, name: '', console_name: 'PS5', paired: false, away: false, selected: true});
      });
    },
    pair() { busy('pairing', '', 1800, () => { s.stage = 'ready'; s.message = tr('Paired locally. Your PS5 is ready.'); const c = s.consoles.find(c => c.host === s.host); if (c) c.paired = true; }); },
    play() { busy('connecting', '', 1300, () => { s.stage = 'playing'; s.busy = true; s.message = ''; player(true); }); },
    stop() { if (s.stage === 'playing' || s.busy) { s.busy = false; s.stage = s.user ? 'ready' : 'find'; s.message = tr('Stream ended. Ready when you are.'); player(false); } },
    change() { s.stage = 'find'; s.user = ''; s.message = ''; },
    settings(v) {
      if ('bitrate' in v && !(v.bitrate >= 1000 && v.bitrate <= 50000)) fail(tr('Choose 360–1080p, 30 or 60 fps, and 1–50 Mbps.'));
      if ('touch_opacity' in v && !(v.touch_opacity >= 20 && v.touch_opacity <= 100)) fail(tr('Choose an opacity from 20 to 100%.'));
      s.settings = {...s.settings, ...v}; s.message = tr('Saved for your next stream.');
    },
    game(v) { s.game = v.id || ''; },
    rename(v) { const c = s.consoles.find(c => c.host === v.host); if (c) c.name = v.name; s.message = v.name ? tr('Name saved.') : tr('Name removed.'); },
    remove(v) { s.consoles = s.consoles.filter(c => c.host !== v.host); s.message = tr('That PS5 was removed from this computer.'); },
    forget() { s.consoles = []; s.stage = 'find'; s.user = ''; s.message = tr('Saved connections removed from this computer.'); },
    autostart(v) { busy(null, tr('Asking Payload Manager on your PS5…'), 900, () => { s.autostart = v.enabled ? 'on' : ''; s.message = v.enabled ? tr('Auto-start is on. Payload Manager starts the Orbit Play helper each time the jailbreak loads it.') : tr('Auto-start is off. After a PS5 restart, choose Start helper on PS5.'); }); },
    link_setup() { busy(null, tr('Setting up play away from home on your PS5…'), 1500, () => { s.link = {available: true, configured: true, route: 'home', online: true, path: 'direct', rtt_ms: 18}; s.message = ''; }); },
    link_off() { s.link = {available: true, configured: false, route: 'home'}; s.message = tr('Play away from home is off.'); },
    link_join() { busy(null, tr('Joining your PS5’s Orbit Link network…'), 1600, () => { s.host = '192.168.0.20'; s.user = 'Jogador'; s.stage = 'ready'; s.link = {available: true, configured: true, route: 'away', online: true, path: 'direct', rtt_ms: 42}; s.message = tr('Paired through Orbit Link. Your PS5 is ready.'); }); },
    review(v) { s.preparation = {kind: v.kind === 'restore' ? 'restore' : 'prepare', new_identity: false}; },
    restore() { s.preparation = null; s.message = tr('Backup restored. Restart your PS5 and run the helper again. Any assigned account ID was retained to protect newer saves.'); },
    prepare() { s.preparation = null; s.message = tr('Local setup saved. Choose Pair locally.'); },
    passcode() {},
    update_check(v) { s.update_check = !!v.enabled; },
    update_app() { busy(null, tr('Updating…'), 2200, () => { s.message = tr('No newer version is available.'); }); },
    open_update() {},
    language(v) { store.set('language', v.code || 'pt-BR'); },
    controller_open() {}, controller_close() {}, controller_rumble() {},
  };
  function controller() {
    const time = Date.now() / 1000;
    return {connected: true, streaming: s.stage === 'playing', name: 'DualSense', kind: 'ps5', connection: 'wireless', battery: 80, rumble: true,
      sticks: [[Math.sin(time) * .6, Math.cos(time) * .6], [Math.cos(time * 1.3) * .4, Math.sin(time * .7) * .5]],
      triggers: [(Math.sin(time * 2) + 1) / 2, 0], buttons: Math.floor(time) % 3 === 0 ? ['south'] : [], labels: {south: '✕', east: '○', west: '□', north: '△'}};
  }
  async function controls() {
    const names = window.ORBIT_PREVIEW_CONTROLS;
    return {...names, actions: names.actions.map(([a, n]) => [a, tr(n)]), labels: Object.fromEntries(Object.entries(names.labels).map(([k, v]) => [k, tr(v)])),
      pad_buttons: names.pad_buttons.map(([b, n, u]) => [b, tr(n), u]), pad_actions: names.pad_actions.map(([a, n]) => [a, tr(n)])};
  }
  const reply = (status, body, type = 'application/json') => new Response(type === 'application/json' ? JSON.stringify(body) : body, {status, headers: {'Content-Type': type}});
  const realFetch = window.fetch.bind(window);
  window.fetch = async function (input, init = {}) {
    const url = typeof input === 'string' ? input : input.url;
    const match = /(?:^|\/)api\/([a-z0-9_]+)$/.exec(url.split('?')[0]);
    if (!match) return realFetch(input, init);
    const name = match[1];
    await new Promise(r => setTimeout(r, 60));
    if (!init.method || init.method === 'GET') {
      if (name === 'state') return reply(200, snapshot());
      if (name === 'i18n') return reply(200, {language: language(), choice: store.get('language') || '', right_to_left: language() === 'ar',
        languages: LANGUAGES, catalogue: CATALOGUES[language()] || {}, platform: 'android'});
      if (name === 'controls') return reply(200, await controls());
      if (name === 'controller') return reply(200, controller());
      if (name === 'diagnostics') return reply(200, {app: '0.8.1', platform: 'android', events: ['find ok', 'trust ok', 'pair ok']});
      if (name === 'helper') return reply(200, new Blob(['orbit-play.elf (preview)']), 'application/octet-stream');
      return reply(404, {message: 'Not found.'});
    }
    const values = init.body ? JSON.parse(init.body) : {};
    if (!actions[name]) return reply(400, {message: 'Invalid request.'});
    try { actions[name](values); save(); return reply(202, snapshot()); }
    catch (error) { return reply(error.status || 400, {message: error.message, error: error.code}); }
  };
  // The preview page's Stop in the player ends the stream here too.
  window.addEventListener('message', event => {
    if (event.data && event.data.type === 'orbit-preview-command' && event.data.command === 'stop') { actions.stop(); save(); }
  });
  window.orbitPreviewStop = () => { actions.stop(); save(); };
})();
