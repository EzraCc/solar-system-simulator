// F20: the "What is this?" card and the Help menu.
//
// A first visit reads that text on the opening screen (index.html), so the
// card opens only from Help: "Start exploring", Escape or a tap anywhere
// outside it dismisses it (that tap still reaches what it hit). The Help
// menu (More → Help, Display menu → Help) repeats the intro and explains
// the controls (gestures, camera buttons, keys) and the map key, with the
// Tips switch and links to Sources and About.
export function mountHelp({ hints, closeOthers } = {}) {
  const intro = document.getElementById('intro');
  const card = document.getElementById('intro-card');
  const go = document.getElementById('intro-go');
  const help = document.getElementById('help');
  let returnTo = null;

  function showIntro() {
    openHelp(false);
    intro.hidden = false;
    returnTo = document.activeElement;
    go.focus({ preventScroll: true });
  }
  function closeIntro() {
    if (intro.hidden) return;
    intro.hidden = true;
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
  document.getElementById('help-intro').addEventListener('click', () => { openHelp(false); showIntro(); });
  for (const id of ['more-help', 'dm-help']) document.getElementById(id).addEventListener('click', () => openHelp(true));
  if (hints) hints.bindToggle(document.getElementById('help-tips'));

  return { showIntro, closeIntro, open: () => openHelp(true), close: () => openHelp(false) };
}
