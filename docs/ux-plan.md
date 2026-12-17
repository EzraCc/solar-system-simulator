# Solar Simulator v2: mobile-first rebuild + user-journey mapping

_Plan agreed with the maintainer 2026-12-10. Status: phase 0 (this doc). Living document: update it as phases ship._

## Context
v1 grew desktop-first. It has floating panels that become full-screen takeovers or drawers on phones. Following Voyager 1 at 20 AU means pinch, pan and tap among dense dots, and one stray tap on a planet drops the flight and hides its path. There's no flyby narrative, and the first screen gives no clue what to do. v1 also downloads everything up front: **all 114 flight files (7 MB raw) at startup**, of which 3.2 MB is `planetOrbit` fits used only in a planet's system view and most of 2 MB `legs` is planetocentric detail.

**Decision (2026-12-10):** build **v2 as a separate app** in `v2/`. v1 stays untouched and live, with no backward compatibility constraints. v2 is optimized for mobile: small boot payload, data split into tiers loaded on demand, images and textures lazy and size-appropriate.

Earlier decisions still apply:
- The mapping doc goes in `docs/ux-plan.md`.
- Work stays **local only** until you've tried it on a phone.
- ES modules, no JS build step.
- Desktop gets the same layout, adapted.

---

## Stage 1: Personas, goals, needs (written before reading the repo)

| # | Persona | Arrives because… | Session | Device | Patience |
|---|---------|------------------|---------|--------|----------|
| P1 | **Curious visitor** | link in a post ("see where Voyager is now") | 1–3 min | phone, one hand | very low: needs a payoff in 10 s |
| P2 | **Date explorer** | anniversary, "what was flying in 1977?" | 3–10 min | both | low–medium |
| P3 | **Mission follower** | fan of one craft (Voyager, Juno, Cassini) | 5–20 min | both | medium: wants the story |
| P4 | **Body enthusiast** | "everything that went to Saturn, what each found" | 5–20 min | both | medium |
| P5 | **Learner / teacher** | how travel works (transfers, assists, L-points, hodographs) | 15–45 min, returns | desktop/tablet | high if guided, zero for a control wall |
| P6 | **Hardware / history buff** | rockets, agencies | 5–20 min | both | medium: likes lists, filters |
| P7 | **Returning user / sharer** | a specific view to link or screenshot | 1–5 min | desktop | hates friction |
| P8 | **Short-form viewer** | saw one of our shorts/reels (an "on this day" clip, a flyby, a discovery) and tapped the link | 30 s–5 min | phone, in an in-app browser (Instagram/TikTok/YouTube) | near zero: the page must show the clip's moment at once |

**Jobs → what they need to see**
- **a. Active on date X (P1, P2):** a date control with presets, and an active-missions *list* with a phase chip per row ("cruise → Jupiter"). Tapping a row opens the mission. No orbit or moon clutter.
- **b. Follow one craft (P3):** only its path. Events timeline + playhead. A **narrative** per chapter; a flyby is the climax, zoomed into the planet's system with its moons. A **lock** so taps and gestures can't drop the context. One-thumb scrub and prev/next chapter. Auto-framing per chapter.
- **c. Missions to body Y (P4):** a body card listing missions grouped by flyby/orbiter/lander, each with findings and images, plus "watch this flyby" (into b).
- **d. Learn (P5):** ordered small lessons: Kepler → Hohmann/windows → Lambert → gravity assists → hodographs → Lagrange points → parking/ion → Grand Tour case study. Each has one idea, one manipulable visual, a takeaway, then "see it in a real mission". Progress is remembered.
- **e. Rockets (P6, new):** rocket families/variants, what each launched, era, country. Linked from missions.
- **f. Agencies (P6):** missions by target and era, rockets used, and a filter for the map.
- **g. Share (P7):** deep links to date, mission, chapter, lesson, tab.
- **h. "I saw the short, show me more" (P8):** land on exactly the moment the clip showed (same craft, chapter, date, camera framing) with a one-line card: "You saw: Voyager 1 at Jupiter, 1979. Keep watching ▶ / What it found / Explore the mission". No onboarding wall; the coach marks wait. Then the obvious next step: the next chapter, the same date's other missions, or more clips from the same series. It must work in in-app browsers (no install prompts, no popups, sound off by default).

**Principles:**
1. Payoff in 10 s: something alive, plus 3 entry cards (*What's flying now*, *Follow a spacecraft*, *Learn how it works*).
2. Progressive disclosure: summary, then expand, then deep.
3. One mode at a time: Explore / Mission / Body / Lesson.
4. The thumb is the cursor: bottom sheet + tab bar, ≥44 px targets, no hover-only info, and a picker instead of guessing between nearby 3D dots.
5. The 3D viewer is a panel: full, mini or closed. Lists work alone.
6. Game-like affordances, sparingly: icon buttons that open panels, HUD readouts, chapters as levels, lesson progress, a 3-step coach-mark tour.
7. Never lose place: accidental taps don't change context, Back steps out one level, and state lives in the URL.
8. **(v2) Don't download what the user hasn't asked for.** Data cost follows intent.
9. **The short is the front door (maintainer, 2026-12-10).** Social clips made from our own simulator and data link back here. A cold visitor from a clip is a primary user, so the deep-link landing and boot budget are judged on that path first.

---

## Stage 2: v1 features mapped to needs

| Need | v1 today | Fit | Gaps (become v2 requirements) |
|---|---|---|---|
| 10-s payoff | Live scene. Mobile: legend drawer, gear, time bar | ✗ | No entry points or onboarding. The 7 MB boot delays first paint on mobile |
| a. Active on date | Date field. Flights legend `.in-transit` rows (`updateFlightsLegendActiveState` app.js:5440). System view "in orbit now" | ◐ | The active list is a side effect of a collapsed legend group in a drawer. No phase chip. Date jump is Edit → type → Go |
| b. Follow a craft | `selectFlight` (5790), scrubber markers, Flight profile prose (speed in/out), "View X tour", Focused view, Hold camera | ◐ | Tapping any body, orbit line or legend row drops the flight (5594, 5610, 5069). The system-view exit loses the flight (9262). "View tour" reaches only the first primary (Voyager 1 never gets to Saturn). Findings (`timeline[].label`) are hover-only. No narrative or per-chapter camera. Hodograph is desktop-only. The info panel is a full-screen modal on mobile |
| c. Missions to body | Body panel "Missions here" + "See timeline" Gantt (7036). System view "Jump to event" | ◐ | No findings. Timeline has no pinch-zoom and only hover tooltips. No compare |
| d. Learn | Glossary (5 topics), "Watch it happen" demos (`startManeuverDemo` 4913), hodograph help text | ◐ | No path or progress. Missing Kepler, Hohmann, Lagrange, hodograph lesson, Grand Tour |
| e. Rockets | `rocket` string on all 113 flights + rocket image | ◐/✗ | Inconsistent spellings ("Titan IIIE-Centaur" / "Titan IIIE / Centaur"). No entity or UI |
| f. Agencies | `agency` in `data/catalog/missions.json` (330 entries, `flights` link) | ◐/✗ | Not loaded by the app. No flight field, filter or card |
| Find | only `sources.html` search | ✗ | No in-app search or filters (TODO §5) |
| Share | URL params (5643/5657). `shareableURL` behind the backtick key | ◐ | No share button. No tab/chapter/lesson params |
| Story | TODO §6 "Story view (plan only)" | ✗ | v2 chapters are its first piece |

**Carry into v2 (ported, not rewritten):** Kepler/Lambert/leg-solving physics, planet/moon ephemerides, system-view and heliosphere rendering logic, demo engine, hodograph math (`getHodographFrameOptions`), Flight-profile text generation, timeline Gantt, gallery + credits, per-flight colour palette (fixed 24-colour palette, reused after a flight ends; never by mission type).

**Drop in v2:** Focused view (implied by Mission mode), Manual info panel (replaced by the sheet's peek), Hold camera (becomes the lock's "free look"), draggable floating panels, and the manual `?v=` cache-busting.

---

## Stage 3: v2 product design

### 3.1 Shell (phone first, same IA on desktop)
```
PHONE                                 DESKTOP
┌──────────────────────────┐          ┌──────┬──────────────┬──────────────┐
│HUD ▶ 1979-03-05 1d/s 🔒  │          │ Tabs │ Sheet docked │ HUD          │
├──────────────────────────┤          │ rail │ 360 px       │ Viewer       │
│ VIEWER full/mini/closed  │          │      │              │              │
├──────────────────────────┤          │      │              │ Chapter bar  │
│ Chapter bar (mission)    │          └──────┴──────────────┴──────────────┘
├──────────────────────────┤
│ Sheet: peek / half / full│
├──────────────────────────┤
│ Now │Missions│Bodies│Learn│More │
└──────────────────────────┘
```
- **Tabs:**
  - **Now:** date + presets, active list.
  - **Missions:** search + filter chips (agency, target, decade, status, rocket).
  - **Bodies:** planets → moons → small bodies.
  - **Learn**.
  - **More:** Rockets, Agencies, Settings, Sources.
- **Sheet:** three snap points. Content uses accordions: summary first. It hosts every card. No floating panels.
- **Viewer:** full / mini (~30 vh) / closed, with a 🪐 FAB to reopen. Landscape: viewer full, sheet as a side drawer. **When closed the viewer stops rendering and loads nothing** (bandwidth + battery).
- **HUD (revised 2026-12-11: a Display menu, not accordions).** The always-on bar is play/pause, the date chip (opens the date sheet), the speed chip (tap cycles; long-press opens the slider), the scope chip (Solar System / Jupiter system / Heliosphere), 🔒 in Mission mode, and a **⚙ Display** button. Everything else is a readout or layer the user switches on in the Display menu, the usual pattern in data-heavy apps:
  - **Readouts** (small cards on the viewer):
    - date/time (UTC);
    - speed (relative to the Sun, or to the primary in a system view);
    - distance from the Sun / Earth / target;
    - one-way light time to Earth;
    - distance travelled;
    - mission elapsed time;
    - gravity-well gauge (in a flyby);
    - hodograph card.
    - Tapping a readout card expands it (the hodograph opens full-size on mobile).
  - **Layers:** planet orbits, labels, moons, small bodies, Lagrange points, other flights (all / active / selected only), current-orbit-only, true sizes.
  - **Bodies shown** (maintainer, 2026-12-16): per kind (planets, dwarf planets, moons, asteroids, comets, ...) a toggle plus a minimum-diameter slider with a number field. The defaults and the slider's range adapt to the view: the Sol view hides small moons that would sit on their planet, a planet view shows its moons down to a smaller size. Plus one toggle, short label **"Mission bodies only"**: show only the bodies the selected mission(s) interacted with (flew by, orbited, landed on, hit, used for an assist or observed as a target; inclusion rule in docs/satellite-addition-spec.md §0), with a one-line explanation under it. Visibility is display only: the physics uses every body whether it is shown or not. On phones that may cost too much, so test it (TODO §5a); a simplified model for hidden bodies is the fallback.
  - **Data** (for power users; hidden in Simple): waypoints (Horizons-fitted points, labelled by reason: flyby / burn / drift), legs coloured by data quality (measured error, §7 of the port plan), solid vs dashed sources, the implied speed change at each waypoint.
  - **Presets:**
    - **Simple** (the default: date, speed, the distance readout in Mission mode, planet orbits, labels);
    - **Explorer** (+ light time, distance travelled, moons, small bodies, Lagrange);
    - **Power** (everything, including Data).
    - Changing any toggle makes the preset read "Custom".
  - **Where choices live:** on the device (localStorage), and in share links only when they differ from the preset (`hud=` for a compact set of toggles).
  - The menu is one sheet with grouped toggles: no nesting, 44 px rows, and an "i" next to each item with a one-line explanation (a glossary link where one exists).
  - **Context still matters:** the gravity-well gauge appears on its own during a flyby chapter if it's on in Display (on in Simple), and a readout that doesn't apply in the current scope is greyed out, not hidden.
  - Accordions stay only for content (mission, body and lesson cards), where "summary first" helps.
- Back stack via `history`. The URL holds tab, mission, chapter, lesson, date and scope.

### 3.2 Modes and Mission lock
- **Mission mode:**
  - **Camera:** follows the craft and auto-frames each chapter. Pinch zooms around the craft. One-finger drag rotates. Two-finger pan is a free look that snaps back after 3 s (or stays, with the free-look toggle).
  - **Taps:** canvas taps **never change the selection**. A tap near a body on the route opens "Jupiter flyby: go to chapter / open card". Any other tap shows a subtle "🔒 locked" hint.
  - **Display:** other flights dimmed, small-body clutter off.
  - **Exit:** the 🔒✕, Back, or "Exit mission".
- **Explore mode:** when more than one candidate falls within the hit radius, show a disambiguation picker. Orbit-line taps highlight only.
- **System view is a scope of the current mode, not a new selection:** entering and leaving keeps the mission, date and chapter. Every primary on the route is reachable.

### 3.3 Mission narrative: chapters + gravity wells
- **Chapter bar:** track, playhead, chapter chips (Launch · Cruise · Jupiter · Saturn · Interstellar), ◀ ▶, play-chapter.
- **Chapter** = `{start, end, title, caption, findings[], camera {scope, zoom, follow}, moons[]}`.
  - **Generated** at data-build time for every flight from legs, timeline and milestones. Captions use the Flight-profile style ("gained X km/s"); findings come from `timeline[].label`.
  - **Hand-authored** stories override them. Voyager 1 first. Jupiter: approach → Io's volcanoes → closest approach 4.89 RJ → slingshot. Saturn: the Titan pass bends the path 35° out of the planets' plane → interstellar.
- **Flyby chapters switch the viewer to the planet's system view** with the craft followed and its moon passes labelled.
- **Gravity-well HUD:** speed relative to the Sun vs. the planet across the pass. In the planet frame, speed in equals speed out; in the Sun frame it rises, and the difference is the assist. Tap to expand into the two hodograph cards.

### 3.4 Now · 3.5 Missions & Bodies · 3.6 Learn · 3.7 Rockets & Agencies
- **Now:**
  - Big date chip, presets (Today, ±1 yr, decade chips, notable dates), and an exact-entry field (YYYY-MM-DD, per the v1 rule).
  - Active list: colour dot, name, phase chip, agency. Tap → Mission. The tab shows a count badge.
- **Missions:**
  - Search (name, aka, target, rocket, agency) + filters. Alphabetical by default; sort by launch or target.
  - Mission card accordions: Overview · Why it matters · Chapters · Findings · Images · Sources.
- **Bodies:**
  - Body card accordions: Overview · Why it matters · Missions here (grouped by flyby/orbiter/lander, expandable to that mission's findings *at this body*, plus "Watch this flyby") · Timeline (pinch-zoom, tap labels) · Open system view · Images.
- **Learn:** the 8 lessons above, built on the ported demo engine. Progress in localStorage.
- **Rockets & Agencies:**
  - Normalized catalogs. Rocket card: missions launched, era, country, image. Agency card: missions by target and decade, rockets, and "filter the map".
  - Every source cited in `docs/CREDITS.md`.

### 3.9 Missions have craft: primary + sub-craft (maintainer, 2026-12-10)
- **Hierarchy like Planets › Moons.** A mission's **primary** is the craft
  launched from Earth. Craft it released are listed under it: Rosetta ›
  Philae, Cassini › Huygens, Viking 1 › lander, Mars 3 › lander, Vega 1 ›
  lander + balloon, BepiColombo › MPO + Mio. Lists and cards show the
  primary, with sub-craft one level down (an expandable row). The same goes
  for the Missions tab, a Body card's "Missions here" and the viewer.
- **Each craft has its own** name, operator, separation date, end
  (`lastContact` / landing / impact), kind (orbiter, lander, probe, rover,
  impactor) and track. It inherits the primary's track until separation,
  then gets a drawn track only where real data exists (Horizons, or a fit
  from it). Otherwise it is shown only as events (landing site, entry).
  First case: Mio, which has no Horizons trajectory yet.
- **Agencies per craft, with roles.** A mission lists every agency, and
  each craft names its operator. BepiColombo: ESA (MPO, the launch on
  Ariane 5), JAXA (Mio), so JAXA is co-listed on the mission even though
  the launch was ESA's. The agency normalization (§3.7) keeps a list, not
  `missions.json`'s single "ESA/ JAXA" string.
- **Data:** sub-craft are canonical mission facts, so they go in
  `data/flights/*.json` as an additive `craft[]` field that v1 ignores.
  Seed it from the existing `timeline[]` `landing`/`entry`/`ground`
  entries. `build_v2_data.py` puts each sub-craft's track in the same tier
  as its primary's (tier 2 for planetocentric tracks).

### 3.10 Social channel: shorts and reels from our data (maintainer, 2026-12-10)
**Goal:** a social channel (YouTube Shorts, Instagram Reels, TikTok) built from the simulator itself: craft images, where they went, what they found, and "On this day" feeds. Each clip is a vertical short with text overlays that links back to the matching v2 view.

- **Content sources (no new research per clip).** The material comes from data we already keep:
  - **On this day:** launches, flybys, landings, arrivals, milestones and findings that fall on today's calendar date, from flight legs, `timeline[]` and `milestones`.
  - **Mission stories:** the chapters (§3.3), one clip per flyby or chapter.
  - **"What they found":** findings (§3.5) plus gallery images with their credits.
  - **Explainers:** one Learn lesson (§3.6), cut down to a single idea.
  - **News pegs:** data-pull events such as BepiColombo's separation or Roman's first images.
- **Tool: `tools/on_this_day.py`.** It lists candidate events for a date or a range. For each event it gives the hook line, its facts and the source, its images with licence and credit, and the v2 deep link. Planning a month of posts means reading its output, not searching.
- **Studio mode in v2 (`?studio=1`).** Renders a clip from the app itself:
  - 1080×1920 (9:16), no HUD or controls.
  - A scripted camera and clock taken from the chapter.
  - Deterministic playback at a fixed frame rate.
  - A safe area that keeps overlays clear of the platform UI (roughly the top 15% and bottom 20%, plus a right-edge strip).
  - Output through `canvas.captureStream()` + `MediaRecorder`, then `tools/make_short.py` (ffmpeg) for the H.264 MP4 with burned-in overlays and captions. The studio code is lazy-loaded and never part of the boot payload.
- **Overlay and editing rules (good practice for the platforms):**
  - A hook in the first 1–2 s, with the payoff shown, not promised.
  - One idea per clip, 15–45 s, ending so it loops cleanly.
  - Large, high-contrast text, a few words per card, and every line readable with the sound off: burned-in captions, since most viewers watch muted.
  - No clickbait that the facts don't back. Every number comes from our data, and the source goes in the description.
  - A consistent series look (title card, colours, the per-flight palette), and an end card / CTA with the site link: "Explore it yourself: <link>".
  - Accessibility: captions on the platform as well as burned in, alt text and descriptions for posts.
  - Platform specs and limits are checked when the pipeline is built, since they change.
- **Rights and credit (non-negotiable).** Images and maps are used only under their licence, using `data/images/credits.json` and `docs/CREDITS.md`:
  - NASA media follows NASA's media usage guidelines: credit it, and never imply endorsement or use agency logos.
  - ESA (often CC BY-SA 3.0 IGO) and JAXA images each have their own terms.
  - The credit is burned into the frame while the image shows and repeated in the description.
  - An image whose licence doesn't allow this isn't used.
- **Link-back.** Each clip has a short deep link (`?clip=<id>`). It maps to mission, chapter, date and camera, so the landing (job h) reproduces the clip's final frame and shows the "keep watching" card. No tracking beyond the clip ID in the URL.
- **Cadence.** The daily "on this day" feed comes from the generator. Story and explainer series come from chapters and lessons. News clips follow data pulls.

### 3.11 Findability: SEO and AI-search optimization (maintainer, 2026-12-11)
**Goal:** people, and AI assistants answering questions, find us when they search the way we searched for engines: orbital mechanics, astrodynamics, celestial mechanics, a spaceflight physics engine, an interplanetary trajectory simulator, gravity assist, Lambert solver, a mission timeline, "what spacecraft are at Jupiter", and so on.

- **Write with synonym clusters, naturally.** Use the different words people search with, in titles, descriptions and the first lines of READMEs and pages, with no keyword stuffing (search engines penalise it, and it reads badly). Clusters:
  - orbital mechanics · astrodynamics · celestial mechanics · spaceflight dynamics · flight dynamics · space trajectory design · astrophysics (loosely);
  - physics engine · simulator · library · toolkit;
  - gravity assist · slingshot · swing-by · flyby;
  - Lambert's problem · Lambert solver · two-point boundary value problem · transfer orbit · Hohmann transfer;
  - patched conics · sphere of influence;
  - ephemeris · JPL Horizons · state vectors;
  - interplanetary · deep space · beyond Earth orbit;
  - Lagrange point · L1/L2 · halo orbit;
  - spacecraft · probe · orbiter · lander · rover;
  - mission names with their aliases (from `missions.json` `aka`: "Mariner 10", "Venera 9 / Венера-9", "Hayabusa2 / はやぶさ2"), rocket families, agency names and abbreviations (ESA / European Space Agency).
- **Generated static pages (the biggest win for v2).**
  - A single-page app is weakly indexed, and social link previews need per-URL tags. So `tools/build_v2_data.py` also writes light static HTML pages: one per mission, body, rocket, agency and lesson, plus "on this day" pages.
  - Each page has real text (v1's text, facts, dates, sources), `<title>`, a meta description, canonical URL, OpenGraph/Twitter cards with an image, and JSON-LD.
  - Each page also boots the app at that state.
  - The same pages are the `?clip=` landings for social (§3.10).
- **Structured data (JSON-LD):**
  - `WebApplication` for the site;
  - `SoftwareSourceCode` for `engine/`;
  - `Dataset` for `data/`, which makes it eligible for Google Dataset Search;
  - `Event` or `Thing` items for missions and flybys;
  - `ImageObject` with credit and licence for gallery images.
- **AI-search optimization:**
  - an `llms.txt` at the site root (what the site is, the key pages, how to cite it);
  - clear one-paragraph summaries at the top of pages and READMEs;
  - stable URLs;
  - `CITATION.cff` in the repo, engine and data;
  - plain facts with dates and sources, which assistants can quote accurately.
- **Basics:** `sitemap.xml` (generated), `robots.txt`, fast pages (they double as the mobile performance budget), `alt` text on images, and `lang` attributes.
- **Repo metadata:** GitHub topics (orbital-mechanics, astrodynamics, celestial-mechanics, spaceflight, space-mission, solar-system, gravity-assist, lambert-solver, ephemeris, jpl-horizons, javascript, physics-engine, simulation, education), a homepage link to the Pages site, and a social preview image. Changing these is outward-facing, so it needs the maintainer's approval first.
- **v1 text stays as-is** for now. SEO work adds metadata, summaries and generated pages around it, and the story-mode rewrites later get the synonym guidance too.

### 3.8 Reduce overwhelm
- First screen: HUD + viewer at today + Now at peek: "N spacecraft active today" and 3 entry cards.
- A 3-step coach-mark tour on first run, skippable.
- Display options live in the ⚙ Display menu (§3.1 HUD, presets Simple / Explorer / Power). More keeps only app settings (units, language, reduced motion, data saver).
- A tap equivalent for everything hover-only.

---

## Stage 4: v2 architecture, mobile data budget

### 4.1 Layout in the repo
```
v2/
  index.html              tiny shell, inline critical CSS
  sw.js                   service worker (cache shell + index, data stale-while-revalidate)
  (../engine/)            ported physics (kepler, lambert, ephemeris, legs, moons) - pure, no DOM; a top-level folder since 2026-12-11
  src/render/             canvas renderer: solar, system (lazy), helio (lazy), spheres (lazy)
  src/ui/                 shell, sheet, tabs, hud, router, mode, now, missions, bodies, ...
  src/data/               loader.js: tiered fetch + cache + in-flight dedupe
  content/                v2-authored source: stories/<key>.json, findings, lessons/, rockets.json, agencies.json
  data/                   GENERATED by tools/build_v2_data.py, never hand-edited; committed
  dev/                    parity.html (physics dump), budget check
```
- **v1 untouched.** `data/flights/*.json` stays the canonical trajectory source. The existing tools (Horizons checks, refresh_check, split_leg_horizons) keep working on it.
- v2 reads only its own generated `v2/data/`, so a v1 data fix reaches v2 by re-running the build.
- New authored material (stories, findings, rockets, agencies, lessons) lives in `v2/content/`, so v1's schema never changes.

### 4.2 Data tiers (load follows intent)

| Tier | When | Contents | Budget (gzip) |
|---|---|---|---|
| **0 Boot** | first paint | Shell HTML/CSS, core + solar renderer + shell modules, `index.<hash>.json`: per flight key/name/colour slot/agency/rocketId/dates/active span/targets/status/category + **heliocentric legs only** (Lambert endpoints + dates, GA nodes, fixedPos waypoints; no planetocentric legs, no planetOrbit) | **≤ 150 KB total** |
| **1 Mission** | open a mission/card | `flights/<key>.<hash>.json`: significance, statusNote, chapters (generated + authored), findings, assets list, sources, timeline | ~5–15 KB each |
| **2 System** | enter a planet's system view | `systems/<planet>/<key>.<hash>.json`: planetocentric legs + `planetOrbit` fits, **chunked by year** so only the window around the current date loads (Mars orbiters' 3 MB never load in the solar view) | ≤ 60 KB per view entry |
| **3 Helio** | heliosphere scope | `helio.<hash>.json` (4 paths + boundaries) | ~20 KB |
| **Catalogs** | open that tab | `bodies`, `rockets`, `agencies`, `credits`, `lessons/<id>` | small each |
| **Images** | in view | Generated thumbnails (~320 px WebP, `loading=lazy`, `srcset`). Full size on tap. Galleries link out to HQ sources (store light previews, link to full quality) | thumbs ≤ 25 KB |
| **Textures** | sphere renderer, system view | 512 px default; 2k only when the viewer is full **and** not `saveData` / slow `effectiveType` | 512 px ≈ 30–60 KB |

- **Content-hashed filenames** written into the index replace manual `?v=` bumps. The service worker caches the shell + index for offline revisits. The loader dedupes in-flight requests and caches in memory.
- **Lazy code:** `import()` for the system view, heliosphere, sphere renderer, hodograph, timeline Gantt, Learn demos, rockets/agencies UI. Use `<link rel=modulepreload>` only for boot modules.
- **Lazy compute:** Lambert legs are solved only for flights visible/active in the current date window (index first, solve on demand, memoized). Paths are cached per flight.
- **Budget check:** `v2/dev/budget` (a Python script `tools/check_v2_budget.py`) fails if tier 0 exceeds 150 KB gz or any tier-2 file exceeds its cap.

### 4.3 Build tool
`tools/build_v2_data.py` (uses tools/.venv, no new deps):
1. Reads `data/flights/*`, `data/bodies/info.json`, `data/catalog/missions.json`, `data/images/credits.json`, `v2/content/*`.
2. Splits each flight into tiers 0–3. Leg classification: heliocentric vs planetocentric by primary.
3. Generates chapters from legs/timeline/milestones and merges authored stories.
4. Normalizes rockets (alias table in `v2/content/rockets.json`) and links agencies via `missions.json.flights`. Reports unmatched entries.
5. Builds image thumbnails + 512 px textures (Pillow, already used by `build_textures.py`).
6. Writes hashed files + `index.json`, then removes stale hashes.

### 4.3a Language choice (decided 2026-12-10)
Python for the build tool, JavaScript in the browser. No Rust and no WASM:
- The build is an offline job over about 7 MB that takes seconds, and the existing tools (hapsira, the Horizons checks, the venv) are all Python.
- In the browser, the Kepler and Lambert math is cheap. Mobile cost comes from downloads and rendering, which v2's data tiers address.
- WASM would add download size, a build step and per-frame call overhead.
- Revisit only if v2 adds real-time N-body integration in the browser.

Optional: a GitHub Actions workflow that runs `build_v2_data.py` plus the budget and parity checks on each PR.

### 4.4 Hosting
v2 is served at `/v2/` from the same repo/site, beside v1. Switching the root to v2 is a later, separate decision.

---

## Build phases (local branches; no push until you've tried it on a phone)

Push policy: see CLAUDE.md (LOCAL ONLY for `v2/*` until the maintainer has tried v2 on a phone).

| # | Branch | Scope |
|---|---|---|
| 0 | `v2/plan` | `docs/ux-plan.md` (Stages 1–4). Link from TODO §5/§6 |
| 1 | `v2/core-data` | Port physics into `v2/src/core` (pure functions copied from app.js: Kepler, Lambert, leg solver, ephemerides, moons). `build_v2_data.py` tiers 0–3 + hashing. `src/data/loader.js`. `dev/parity.html` + `tools/check_v2_parity.py` |
| 2 | `v2/shell` | index.html, sheet/tabs/HUD/router/viewer states, solar renderer (canvas 2D) with lazy solve, Now tab, service worker, budget check |
| 3 | `v2/mission-mode` | Mode machine, Mission lock, disambiguation picker, chapter bar (generated chapters), system view as a lazy scope keeping the mission, tier-2 loading |
| 4 | `v2/story` | Authored Voyager 1 story, flyby auto-scope, gravity-well HUD, mobile hodograph card |
| 5 | `v2/browse` | Missions search/filters, Bodies cards with findings, timeline Gantt (touch), images/thumbs |
| 6 | `v2/learn` | Lessons on the ported demo engine (new: Kepler, Hohmann, hodograph, Lagrange, Grand Tour) |
| 7 | `v2/rockets-agencies` | Catalog normalization, cards, filters, CREDITS |
| 8 | `v2/onboarding` | Entry cards, coach marks, share button + deep links, heliosphere scope, a11y pass |
| 9 | `v2/social` | `?clip=` landing card (job h), studio mode (9:16, scripted camera, safe areas, MediaRecorder), `tools/on_this_day.py`, `tools/make_short.py` (ffmpeg overlays and captions), overlay templates, credit burn-in from `credits.json` |
| 10 | `v2/seo` | Static pages per mission/body/rocket/agency/lesson + on-this-day (from the build), JSON-LD, OpenGraph, sitemap, robots, llms.txt, CITATION.cff, synonym-rich READMEs and descriptions. Ships with or before the first social post |

The Voyager-on-mobile problem is fixed by the end of phase 4. The `?clip=` deep-link landing should exist by the first social post, even if studio mode comes later.

## Verification
- **Clip landing (P8):** open a `?clip=` link inside the Instagram and TikTok in-app browsers on a phone with Slow 4G. The clip's moment and the "keep watching" card show within 10 s, with no popups or install prompts. A clip rendered in studio mode matches the landing's final frame.
- **Physics parity:** `v2/dev/parity.html` dumps v2 positions for every flight at sampled dates. `tools/check_v2_parity.py` compares them with Horizons (reusing `check_horizons.py` caching) and with expected v1 values. Node isn't installed, so the dump runs in the browser and the check runs in Python. v1 is not modified.
- **Bandwidth:**
  - `tools/check_v2_budget.py` (tier caps).
  - DevTools Network with "Slow 4G" and cache disabled: the boot transfer is ≤ 150 KB gz, and the solar view never requests `systems/*`, `helio`, textures or full images.
  - Opening a mission fetches exactly one tier-1 file; entering the Jupiter view fetches only the Jupiter tier-2 chunks for the date window.
  - A revisit is served from the service worker.
- **UX scenarios** (in `debug/checklist.md`) on iPhone SE / Pixel 7 / iPad emulation + desktop 1440×900:
  1. Now → Voyager 1 → Mission mode at 20 AU. Taps near planets don't drop it.
  2. Jupiter chapter → system view with Voyager followed and Io labelled → next chapter → Saturn → back → the mission is intact.
  3. Viewer closed → Bodies → Saturn → Cassini findings → "Watch this flyby".
  4. Learn → Gravity assists → "See it in a real mission".
  5. Rockets → Titan IIIE → Voyager 1/2. Agencies → ESA filter.
  6. A deep link reproduces each of these. Android back steps out one level.
- Serve with `python3 -m http.server 8000` and open `/v2/`. v1 at `/` is spot-checked as unchanged.
- **A real-phone check by you before anything is pushed.**
