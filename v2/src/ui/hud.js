// HUD (P2.2): play/pause, date chip (opens the date entry), speed chip
// (tap cycles; long-press slider is a later step), scope chip (placeholder
// until system views arrive in P3).
import { get, set, subscribe } from '../state.js';
import { formatDate } from './router.js';

// Days per real second, slowest first. 365.25/60 (1 yr/min) is v1's default.
export const SPEEDS = [
  [1 / 86400, 'real time'],
  [1 / 24, '1 h/s'],
  [1, '1 d/s'],
  [365.25 / 60, '1 yr/min'],
  [30.4375, '1 mo/s'],
  [365.25, '1 yr/s'],
];

export function speedLabel(v) {
  const hit = SPEEDS.find(([d]) => Math.abs(d - v) / d < 1e-6);
  return hit ? hit[1] : `${+v.toPrecision(3)} d/s`;
}

export function mountHud({ onDateChip } = {}) {
  const play = document.getElementById('hud-play');
  const date = document.getElementById('hud-date');
  const speed = document.getElementById('hud-speed');
  const scope = document.getElementById('hud-scope');

  play.addEventListener('click', () => set({ playing: !get().playing }));
  date.addEventListener('click', () => onDateChip && onDateChip());
  speed.addEventListener('click', () => {
    const v = get().speed;
    const i = SPEEDS.findIndex(([d]) => d > v * (1 + 1e-6));
    set({ speed: SPEEDS[i < 0 ? 0 : i][0] });
  });
  scope.addEventListener('click', (e) => e.preventDefault());

  let lastDate = '';
  function render(s, ch) {
    if (!ch || ch.has('playing')) {
      play.setAttribute('aria-pressed', s.playing);
      play.setAttribute('aria-label', s.playing ? 'Pause' : 'Play');
    }
    if (!ch || ch.has('days')) {
      const t = formatDate(s.days);
      if (t !== lastDate) { lastDate = t; date.textContent = t; date.setAttribute('aria-label', `Date ${t}, change`); }
    }
    if (!ch || ch.has('speed')) {
      const l = speedLabel(s.speed);
      speed.textContent = l;
      speed.setAttribute('aria-label', `Speed ${l}, tap to change`);
    }
    if (!ch || ch.has('scope')) {
      const name = s.scope === 'solar' ? 'Solar System' : s.scope.replace(/^system:/, '') + ' system';
      scope.textContent = name;
      scope.setAttribute('aria-label', `View scope: ${name}`);
    }
  }
  render(get());
  subscribe(render);
}
