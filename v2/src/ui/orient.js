// Orientation buttons: turn the view to top, front, side, or bottom, as in CAD
// programs, or back to the tilted one. The button that opens them is a small
// picture of how the view is turned now: the plane as an ellipse, north as a
// pin (filled when it points at you, hollow when it points away).
//
// The plane is the ecliptic in the Solar System and heliosphere views, and the
// planet's own equator in a planet's view: its moons and rings mostly lie in
// it, so "top" shows their orbits round and "front" edge-on.
import { BODY_ROTATION, iauBodyAxes } from '../../../engine/index.js';
import { get } from '../state.js';
import { onFrame, requestRedraw } from '../clock.js';
import { DEFAULT_PITCH } from '../render/camera.js';

const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const mix = (a, p, b, q) => [0, 1, 2].map((k) => a[k] * p + b[k] * q);
const unit = (a) => mix(a, 1 / Math.hypot(...a), a, 0);
const MOVE = 350; // ms a turn takes

// North of the plane the view is measured from, in the ecliptic frame.
export function planeNorth(scope) {
  const rot = scope.startsWith('system:') && BODY_ROTATION[scope.slice(7)];
  return rot ? iauBodyAxes({ ...rot }, 0)[2] : [0, 0, 1]; // a copy: it remembers the last angle it drew
}

// Where the viewer stands for each button: a direction from the center.
export function viewDirections(n) {
  const up = mix([0, 0, 1], 1, n, -n[2]); // the part of ecliptic north that lies in the plane
  let front = Math.hypot(...up) < 1e-6 ? [0, -1, 0] : unit(up);
  if (front[1] > 0) front = mix(front, -1, front, 0);
  return {
    top: n, front, side: cross(n, front), bottom: mix(n, -1, n, 0),
    tilted: mix(n, Math.cos(DEFAULT_PITCH), front, -Math.sin(DEFAULT_PITCH)),
  };
}

// The camera angles that look from direction v, north up (camera.js rotateWorld).
export function anglesFrom(v) {
  const level = Math.hypot(v[0], v[1]);
  return { yaw: level < 1e-6 ? 0 : Math.atan2(-v[0], -v[1]), pitch: -Math.atan2(level, v[2]) };
}

export function mountOrient(view, { onTurned }) {
  const cam = view.camera.state;
  const toggle = document.getElementById('cam-orient');
  const row = document.getElementById('cam-views');
  const buttons = [...row.querySelectorAll('[data-view]')];
  const plane = toggle.querySelector('ellipse'), pin = toggle.querySelector('path'), tip = toggle.querySelector('circle');
  const small = matchMedia('(orientation: portrait) and (max-width: 599px)'); // the open row covers the middle of the view
  const still = matchMedia('(prefers-reduced-motion: reduce)');
  let turn = null, drawn = '', scope = '', north, dirs;

  function setOpen(on) {
    row.hidden = !on;
    toggle.setAttribute('aria-expanded', on);
  }
  toggle.addEventListener('click', () => setOpen(row.hidden));

  function name() {
    const body = scope.startsWith('system:') ? scope.slice(7) : '';
    const of = body ? `${body}\u2019s equator` : 'the planets\u2019 plane';
    const say = { top: `Top: from above ${of}, north side`, front: `Front: level with ${of}`, side: `Side: level with ${of}, a quarter turn from the front`,
      bottom: `Bottom: from below ${of}, south side`, tilted: `Tilted: from a little above ${of}` };
    for (const b of buttons) { b.title = say[b.dataset.view]; b.setAttribute('aria-label', say[b.dataset.view]); }
  }

  row.addEventListener('click', (e) => {
    const b = e.target.closest('[data-view]');
    if (!b) return;
    const to = anglesFrom(dirs[b.dataset.view]);
    const d = Math.atan2(Math.sin(to.yaw - cam.yaw), Math.cos(to.yaw - cam.yaw)); // the short way around
    turn = { yaw: cam.yaw, pitch: cam.pitch, dYaw: d, dPitch: to.pitch - cam.pitch, t0: performance.now(), at: null, ms: still.matches ? 0 : MOVE };
    requestRedraw();
    onTurned();
    if (small.matches) { setOpen(false); toggle.focus({ preventScroll: true }); }
  });

  function stepTurn() {
    // A drag or another button during the turn wins.
    if (turn.at && (turn.at[0] !== cam.yaw || turn.at[1] !== cam.pitch)) { turn = null; return; }
    const k = turn.ms ? Math.min(1, (performance.now() - turn.t0) / turn.ms) : 1;
    const f = k * k * (3 - 2 * k);
    view.camera.step({ yaw: turn.yaw + turn.dYaw * f - cam.yaw, pitch: turn.pitch + turn.dPitch * f - cam.pitch });
    turn.at = [cam.yaw, cam.pitch];
    if (k === 1) turn = null;
  }

  onFrame(() => {
    if (turn) stepTurn();
    const s = get().scope, key = `${s} ${cam.yaw} ${cam.pitch}`;
    if (key === drawn) return;
    drawn = key;
    if (s !== scope) { scope = s; north = planeNorth(s); dirs = viewDirections(north); name(); }
    const [x, y, away] = cam.rotateWorld(...north);
    const R = 9, px = 12 + x * R, py = 12 - y * R;
    plane.setAttribute('ry', Math.max(0.01, R * Math.abs(away)).toFixed(2));
    plane.setAttribute('transform', `rotate(${(Math.atan2(x, y) * 180 / Math.PI).toFixed(1)} 12 12)`);
    pin.setAttribute('d', `M12 12L${px.toFixed(2)} ${py.toFixed(2)}`);
    tip.setAttribute('cx', px.toFixed(2)); tip.setAttribute('cy', py.toFixed(2));
    toggle.dataset.north = away > 0.02 ? 'away' : 'near';
    const from = cam.viewBasisRows()[2];
    for (const b of buttons) b.setAttribute('aria-pressed', dot(from, dirs[b.dataset.view]) > 0.99996); // within half a degree
  });
}
