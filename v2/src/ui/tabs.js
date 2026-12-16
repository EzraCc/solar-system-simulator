// Tab bar / rail (P2.2): Now, Missions, Bodies, Learn, More. ARIA tabs
// pattern: arrow keys move between tabs, Home/End jump. A tab tap on a
// phone also opens the sheet from peek; tapping the open tab closes the
// panel (F15) and tapping it again reopens it.
import { get, set, subscribe } from '../state.js';
import { layout, onLayoutChange } from './layout.js';
import { panelOpen, openPanel, closePanel } from './panel.js';

export function mountTabs(root = document.getElementById('tabs')) {
  const tabs = [...root.querySelectorAll('[role="tab"]')];
  const app = document.getElementById('app');

  // F15: a tap on the open tab closes the panel; again reopens it. Another
  // tab opens the panel on it. Arrow keys only move between tabs.
  function choose(tab, viaKey) {
    const s = get();
    if (!viaKey && tab === s.tab) {
      if (panelOpen(s)) closePanel(); else openPanel();
      return;
    }
    if (tab !== s.tab) set({ tab });
    if (!viaKey || layout() !== 'desktop') openPanel();
    if (viaKey) root.querySelector(`[data-tab="${tab}"]`).focus();
  }

  root.addEventListener('click', (e) => {
    const b = e.target.closest('[role="tab"]');
    if (b) choose(b.dataset.tab);
  });
  root.addEventListener('keydown', (e) => {
    const i = tabs.indexOf(document.activeElement);
    if (i < 0) return;
    const horiz = layout() === 'phone';
    const next = { [horiz ? 'ArrowRight' : 'ArrowDown']: 1, [horiz ? 'ArrowLeft' : 'ArrowUp']: -1 }[e.key];
    let j = null;
    if (next) j = (i + next + tabs.length) % tabs.length;
    else if (e.key === 'Home') j = 0;
    else if (e.key === 'End') j = tabs.length - 1;
    if (j === null) return;
    e.preventDefault();
    choose(tabs[j].dataset.tab, true);
  });

  function render(s) {
    app.dataset.tab = s.tab;
    for (const b of tabs) {
      const on = b.dataset.tab === s.tab;
      b.setAttribute('aria-selected', on);
      b.tabIndex = on ? 0 : -1;
      document.getElementById(b.getAttribute('aria-controls')).hidden = !on;
    }
  }
  render(get());
  subscribe((s, ch) => { if (ch.has('tab')) render(s); });
  const orient = () => root.querySelector('[role="tablist"]').setAttribute('aria-orientation', layout() === 'phone' ? 'horizontal' : 'vertical');
  orient();
  onLayoutChange(orient);
}

// Count badge on a tab (null hides it).
export function setBadge(tab, n, label) {
  const b = document.getElementById(`badge-${tab}`);
  if (!b) return;
  b.hidden = n === null || n === undefined;
  b.textContent = n ?? '';
  const t = document.getElementById(`tab-${tab}`);
  if (t) t.setAttribute('aria-label', b.hidden ? t.textContent.trim() : `${tab[0].toUpperCase()}${tab.slice(1)}, ${label || n}`);
}
