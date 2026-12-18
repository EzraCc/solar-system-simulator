// Share this view (user, 2026-12-17): the address bar follows only the
// choices made in the panes (router.js), so the exact view (selection,
// date to the minute, camera) goes out through a permalink instead. On a
// touch device the system share sheet; elsewhere, or if sharing is
// unavailable, the link is copied and the button says so for 2 s.
const BUTTONS = ['dm-share', 'more-share'];

export function mountShare(makeLink) {
  const live = document.getElementById('share-live');
  const flash = (btn, text) => {
    const label = btn.querySelector('.share-label');
    const was = label.dataset.text || (label.dataset.text = label.textContent);
    label.textContent = text;
    if (live) live.textContent = text;
    clearTimeout(btn._shareTimer);
    btn._shareTimer = setTimeout(() => { label.textContent = was; if (live) live.textContent = ''; }, 2000);
  };
  async function share(btn) {
    const url = makeLink();
    if (navigator.share && matchMedia('(pointer: coarse)').matches) {
      try { await navigator.share({ title: document.title, url }); return; } catch (e) { if (e && e.name === 'AbortError') return; }
    }
    try { await navigator.clipboard.writeText(url); flash(btn, 'Link copied'); }
    catch { window.prompt('Copy this link to the view:', url); }
  }
  for (const id of BUTTONS) {
    const btn = document.getElementById(id);
    if (btn) btn.addEventListener('click', () => share(btn));
  }
}
