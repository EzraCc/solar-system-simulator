// On-screen camera controls (F17): for anyone without multi-finger gestures
// (desktop emulators, limited mobility, switch and keyboard users, screen
// readers). One "camera" button opens a 3x3 pad: zoom +/−, arrows that
// rotate (or slide the view: the mode button shows the active one large, the other small), center and reset.
// Every button's name is also its mouse-over text. The 3D view
// itself takes keys when focused: arrows rotate, Shift+arrows pan, + / −
// zoom, 0 resets. After a control is used, a polite live region says what is
// in view (scope, width across, what is followed).
//
// Camera moves go through the view's camera API (render/solar.js:
// step({zoom, yaw, pitch, panX, panY}), recentre(), reset()); in mission
// mode the view keeps following the craft, so zoom and rotate act around it.
import { get, subscribe } from '../state.js';
import { mountOrient } from './orient.js';

const OPEN_KEY = 'v2.camPad';
const ZOOM = 1.4, TURN = Math.PI / 18, PAN = 60; // 10° per press, 60 px per pan

function fmt(n) {
  if (n >= 100) return Math.round(n).toLocaleString('en-US');
  return n >= 10 ? n.toFixed(0) : n >= 1 ? n.toFixed(1) : n.toPrecision(2);
}

export function mountCamera(view, index) {
  const viewer = document.getElementById('viewer');
  const toggle = document.getElementById('cam-toggle');
  const pad = document.getElementById('cam-pad');
  const live = document.getElementById('cam-live');
  const mode = pad.querySelector('[data-cam="mode"]');
  let panMode = false;

  // The name screen readers get is the text the mouse gets on hover.
  function name(b, label, tip = label) { b.setAttribute('aria-label', label); b.title = tip; }
  for (const b of pad.querySelectorAll('[data-cam]')) name(b, b.getAttribute('aria-label'));

  function setOpen(on) {
    pad.hidden = !on;
    toggle.setAttribute('aria-expanded', on);
    name(toggle, on ? 'Hide camera controls' : 'Camera controls');
    try { localStorage.setItem(OPEN_KEY, on ? '1' : '0'); } catch (e) { /* ignore */ }
  }
  setPanMode(false);
  toggle.addEventListener('click', () => setOpen(pad.hidden));
  setOpen((() => { try { return localStorage.getItem(OPEN_KEY) === '1'; } catch (e) { return false; } })());

  function setPanMode(on) {
    panMode = on;
    mode.setAttribute('aria-pressed', on);
    mode.title = on ? 'Switch the arrows back to rotating the view' : 'Switch the arrows to sliding the view';
    for (const [k, r, p] of [['left', 'Rotate left', 'Slide left'], ['right', 'Rotate right', 'Slide right'], ['up', 'Rotate up', 'Slide up'], ['down', 'Rotate down', 'Slide down']]) {
      name(pad.querySelector(`[data-cam="${k}"]`), on ? p : r);
    }
  }

  // Center on the Sun, or on the planet of a planet's view.
  const home = document.getElementById('cam-home');
  const homeName = () => { const s = get().scope; return s.startsWith('system:') ? s.slice(7) : 'the Sun'; };
  let named = '';
  function nameHome() {
    const n = homeName();
    if (n === named) return;
    named = n;
    home.dataset.home = n === 'the Sun' ? 'sun' : 'planet';
    name(home, `Center on ${n}`);
  }
  nameHome();
  subscribe(nameHome);
  home.addEventListener('click', () => {
    view.camera.home();
    clearTimeout(sayT);
    sayT = setTimeout(() => { live.textContent = `Centered on ${homeName()}. ${describe()}`; }, 350);
  });

  // What's in view, in words.
  function describe() {
    const s = get();
    const c = view.camera.state;
    const parts = [];
    let across;
    if (s.scope === 'heliosphere') { // F21
      parts.push('Heliosphere');
      across = 'out to about 200 AU, square-root scale';
    } else if (s.scope.startsWith('system:')) {
      const km = c.visibleW() * c.sys.kmPerPx;
      parts.push(`${s.scope.slice(7)} system`);
      across = km >= 1e6 ? `${fmt(km / 1e6)} million km` : `${fmt(km)} km`;
    } else {
      parts.push('Solar System');
      across = `${fmt(c.visibleW() / c.pxPerAU)} AU`;
    }
    parts.push(`about ${across} across`);
    const rec = s.selectedFlight && index.flights[s.selectedFlight];
    if (rec && !c.hold) parts.push(`following ${rec.name}`);
    else if (s.lockedBody && !c.hold) parts.push(`centred on ${s.lockedBody}`);
    else if (c.hold) parts.push('camera held');
    const tilt = Math.round(-c.pitch * 180 / Math.PI);
    parts.push(`tilted ${tilt}°${tilt > 90 ? ', seen from below' : ''}`);
    return parts.join(', ') + '.';
  }
  let sayT = 0;
  function announce() {
    clearTimeout(sayT);
    sayT = setTimeout(() => { live.textContent = describe(); }, 350);
  }

  mountOrient(view, { onTurned: () => { clearTimeout(sayT); sayT = setTimeout(() => { live.textContent = describe(); }, 700); } });

  const ACT = {
    'zoom-in': () => view.camera.step({ zoom: ZOOM }),
    'zoom-out': () => view.camera.step({ zoom: 1 / ZOOM }),
    left: () => view.camera.step(panMode ? { panX: PAN } : { yaw: -TURN }),
    right: () => view.camera.step(panMode ? { panX: -PAN } : { yaw: TURN }),
    up: () => view.camera.step(panMode ? { panY: PAN } : { pitch: TURN }),
    down: () => view.camera.step(panMode ? { panY: -PAN } : { pitch: -TURN }),
    recentre: () => view.camera.recentre(),
    reset: () => view.camera.reset(),
  };
  function run(k) {
    if (k === 'mode') { setPanMode(!panMode); return; }
    if (!ACT[k]) return;
    ACT[k]();
    announce();
  }
  pad.addEventListener('click', (e) => {
    const b = e.target.closest('[data-cam]');
    if (b) run(b.dataset.cam);
  });

  // Keys on the focused 3D view (or its camera buttons).
  viewer.addEventListener('keydown', (e) => {
    if (e.target !== viewer && !pad.contains(e.target)) return;
    if (e.altKey || e.ctrlKey || e.metaKey) return;
    const arrows = { ArrowLeft: 'left', ArrowRight: 'right', ArrowUp: 'up', ArrowDown: 'down' };
    let k = null;
    if (arrows[e.key]) {
      if (pad.contains(e.target)) return; // arrows on a button: leave them alone
      const was = panMode; panMode = e.shiftKey;
      ACT[arrows[e.key]]();
      panMode = was;
      announce();
      e.preventDefault();
      return;
    }
    if (e.key === '+' || e.key === '=') k = 'zoom-in';
    else if (e.key === '-' || e.key === '_') k = 'zoom-out';
    else if (e.key === '0') k = 'reset';
    if (!k) return;
    e.preventDefault();
    run(k);
  });

  return { describe, open: setOpen };
}
