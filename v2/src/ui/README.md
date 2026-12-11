# v2/src/ui: the app shell (P2.2) and the Now tab (P2.3)

Mobile-first shell for the v2 solar system simulator, a spacecraft tracker built on
orbital mechanics. Plain ES modules, no framework, no build step. Contract:
`docs/v2-port-plan.md` §5; layout: `docs/ux-plan.md` §3.1, §3.4, §3.8.

| File | Does |
|---|---|
| `../../index.html` | All shell markup (HUD, viewer + canvas, FAB, sheet with tab panels, tab bar), meta/OG tags |
| `style.css` | Dark theme on CSS custom properties. Phone portrait is the base; landscape phone (side drawer) and desktop ≥ 900 px (rail + docked 360 px sheet) override it. `#app[data-viewer/-sheet/-tab]` drive the layout |
| `layout.js` | `layout()` → `'phone' \| 'landscape' \| 'desktop'` (media queries mirror style.css) |
| `router.js` | URL ↔ state: `date`, `flight`, `body`, `tab`, `viewer`. pushState for tab/flight/body/viewer, replaceState for date (≤ 1/s while playing). popstate restores navigation, never the date. A `date=` at boot pauses (v1 rule). Also `parseDate`/`formatDate` |
| `hud.js` | Play/pause, date chip (opens the date form), speed chip (tap cycles `SPEEDS`), scope chip (placeholder) |
| `viewer.js` | full / mini (30 dvh) / closed + reopen FAB; canvas device-pixel sizing; `onResize(fn)` for the renderer. Mini shows as full outside portrait phones |
| `sheet.js` | Snap points peek/half/full; handle tap cycles, arrows/Home/End/Escape, pointer drag with flick |
| `tabs.js` | ARIA tabs (arrow keys), opens the sheet from peek, `setBadge(tab, n)` |
| `now.js` | Date chip + form (native date + exact YYYY-MM-DD), presets, active list with phase chips, entry cards, selection strip, landscape peek pill |

`main.js` mounts all of these; the render view goes at `// P2.4: render view mounts here`.
`window.__v2 = {state, index}` is a read-only hook for `tools/check_v2_ui.py`.

## Status (2026-12-11)

Done:
- P2.2 layout, sheet, tabs, HUD, viewer states, router/Back, desktop dock, landscape drawer.
- P2.3 Now tab: date entry, presets, active list (index only, no path files), count badge, entry cards.
- `tools/check_v2_ui.py`: 105/105 checks at 375×667, 412×915, 1440×900, 844×390 landscape and a plain `/v2/` boot.

Not done / gaps:
- **Agency** is not in the index (`build_v2_data.py` would need to add it from `data/catalog/missions.json`). Rows show `agency` / `agencies` when present, else only "launched YYYY".
- **Phase chips are coarse**: the index has no per-flyby dates. Planet/small-body destinations use `endpoints.arrival` (cruise → X / in orbit at X / at X). Fixed-endpoint paths use the label, primaries and `HELIO_CROSSINGS` ("tour: Jupiter → Neptune", "interstellar space"). P3 chapters, or a `derived.phases` list in the index, would make these exact.
- Speed chip has no long-press slider and no reverse; the scope chip is inert.
- Missions / Bodies / Learn / More are stubs.
- No coach-mark tour (§3.8) and no "entry cards seen" memory; the cards always show on Now.
- Landscape drawer closes only by tapping the open tab or Escape (no swipe).
- Boot JS is mostly `engine/` (≈ 86 KB gz of the ≈ 106 KB gz JS+CSS; the shell itself is ≈ 19 KB gz with the HTML). That's over the 100 KB boot JS+CSS budget; see P2.5.
