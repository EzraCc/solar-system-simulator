// F20: the first-visit "What is this?" card and the Help menu.
//
// The card shows once (localStorage 'v2.intro'), only with Tips on (F18),
// and never blocks for long: "Start exploring", Escape or a tap anywhere
// outside it dismisses it (that tap still reaches what it hit). The Help
// menu (More → Help, Display menu → Help) repeats the intro and explains
// the controls (gestures, camera buttons, keys) and the map key, with the
// Tips switch and links to Sources and About.
const SEEN = 'v2.intro';

export function mountHelp({ hints, closeOthers } = {}) {
  const intro = document.getElementById('intro');
  const card = document.getElementById('intro-card');
  const go = document.getElementById('intro-go');
  const help = document.getElementById('help');
  let returnTo = null;

  const seen = () => { try { return localStorage.getItem(SEEN) === 'seen'; } catch (e) { return true; } };
  function showIntro(force) {
    if (!force && (seen() || (hints && !hints.enabled))) return;
    openHelp(false);
    intro.hidden = false;
    returnTo = document.activeElement;
    go.focus({ preventScroll: true });
  }
  function closeIntro() {
    if (intro.hidden) return;
    intro.hidden = true;
    try { localStorage.setItem(SEEN, 'seen'); } catch (e) { /* ignore */ }
    if (returnTo && returnTo.focus && document.contains(returnTo)) returnTo.focus({ preventScroll: true });
  }
  go.addEventListener('click', closeIntro);
  addEventListener('keydown', (e) => {
    if (e.key !== 'Escape') return;
    if (!intro.hidden) { e.preventDefault(); closeIntro(); }
    else if (!help.hidden) { e.preventDefault(); openHelp(false); }
  }, true);
  addEventListener('pointerdown', (e) => {
    if (!intro.hidden && !card.contains(e.target)) closeIntro();
    if (!help.hidden && !help.contains(e.target) && !e.target.closest('#more-help, #dm-help')) openHelp(false);
  }, true);

  function openHelp(on) {
    if (on === !help.hidden) return;
    if (on) {
      if (closeOthers) closeOthers('help');
      returnTo = document.activeElement;
      help.hidden = false;
      document.getElementById('help-close').focus({ preventScroll: true });
    } else {
      help.hidden = true;
      if (returnTo && returnTo.focus && document.contains(returnTo)) returnTo.focus({ preventScroll: true });
    }
  }
  document.getElementById('help-close').addEventListener('click', () => openHelp(false));
  document.getElementById('help-intro').addEventListener('click', () => { openHelp(false); showIntro(true); });
  for (const id of ['more-help', 'dm-help']) document.getElementById(id).addEventListener('click', () => openHelp(true));
  if (hints) hints.bindToggle(document.getElementById('help-tips'));

  // First visit: after the first frame, so the map is there behind it.
  requestAnimationFrame(() => setTimeout(() => showIntro(false), 300));
  return { showIntro, closeIntro, open: () => openHelp(true), close: () => openHelp(false) };
}
