# Source conflicts: how they're settled, and the register

Written 2026-12-02 after a run of disagreements between sources (JPL
Horizons, NSSDCA, Siddiqi's *Beyond Earth*, agency pages, Wikipedia). Every
number in the app needs a source (`docs/CREDITS.md`, each flight's
`dataSources` and `statusNote`); this says what to do when sources
disagree, or when the best source is silent.

## How good is each source?

- **JPL Horizons / SPICE** (trajectories, positions, encounter times): JPL
  navigation teams' orbit determination from tracking, or the mission's
  predicted trajectory for the future. Definitive for where a craft was
  (`docs/outer-missions-plan.md` §4). Limits: no coverage for most Soviet
  and early craft; a few reconstructions are flagged in their own headers
  as unreliable (Pioneer 6 1996-1999, which disagrees with JPL's own
  orbital elements by 0.9 AU); predictions change until flown.
- **The operating agency's own records** (NASA/JPL, ESA, JAXA, ISRO, CNSA,
  Roscosmos/IKI/Lavochkin): primary for mission events, but press releases
  round numbers and sometimes disagree with the agency's other pages.
- **NSSDCA Master Catalog** (NASA's archive): official launch data, COSPAR
  IDs, orbit figures. Many Soviet records have dropped out of the live
  catalog (Venera 9-16, Vega, Giotto...); some text has copy errors.
- **A. A. Siddiqi, *Beyond Earth* (NASA SP-2018-4041)**: NASA History
  Office's chronicle of every deep-space mission to 2016, drawing on
  agency and Soviet sources. The best single reference for the early and
  Soviet missions, and usually right, but it's a compilation with
  occasional typos (see the register: 3 found so far, and 1 date still open), and it has no
  orbit figures for some missions. Its 2002 predecessor, *Deep Space
  Chronicle* (NASA Monograph No. 24), is superseded where they differ.
- **Peer-reviewed papers and specialist books** (e.g. Ulivi & Harland,
  *Robotic Exploration of the Solar System*): good for detail; cite the
  page.
- **Published orbital elements** (Bill Gray's collection of JPL elements,
  projectpluto.com): from JPL, converted and transcribed; check them
  against an independent position before relying on them (the Mariner
  sets put each craft at its planet on its flyby date).
- **Wikipedia and news**: for finding things only. Follow the citation to
  its source and cite that. Uncited figures in infoboxes are not evidence.

## How to settle a disagreement

1. **Trace each figure to its origin.** A figure is only as good as where
   it came from. Wikipedia citing NSSDCA is NSSDCA, not a second source.
2. **Prefer measured over planned, and contemporary records over later
   retellings.** Horizons' as-flown trajectory beats a pre-launch press
   kit; a mission report beats a later summary.
3. **Check physics and internal consistency.** A figure that can't be true
   is a misprint, whatever the source: a perihelion beyond Venus's orbit
   for a craft that just flew past Venus (Venera 11), an "aphelion"
   smaller than the perihelion (Pioneer 8), a date that contradicts the
   same book's data table, a flyby time that contradicts the citation it
   came from (Europa Clipper on Wikipedia). Test the alternatives against
   the physics (an orbit fit, a Horizons position) when that's possible.
4. **Count independent sources.** Two independent sources agreeing beat
   one, even a usually better one (Helios 1's launch: NSSDCA and everyone
   else against Siddiqi).
5. **A later edition supersedes an earlier one by the same author,** unless
   the later one introduces a figure every other source contradicts.
6. **If it's still unresolved,** use the best-supported value, show the
   others in the flight's `statusNote` with their sources, mark derived or
   uncertain values as such (`lastContactApprox`, `estimate` legs drawn
   dashed), and log it below as **open** with what would settle it.
7. **If the best source is silent,** take the next source down this list
   and say so. If no source has the figure, leave it out (or calculate it
   from cited inputs, labelled as calculated, with the method): never fill
   a gap with a guess presented as data.
8. **Record every decision** in the register below: what disagreed, the
   values and sources, the decision and why, and the date.
9. **Errors in Wikipedia** go in `docs/wikipedia-errors.md` with a message
   to the editor or the talk page; the project doesn't edit Wikipedia
   directly.

## Register

| Item | Values and sources | Decision | Status |
|---|---|---|---|
| Helios 1 launch date | Siddiqi: 10 Nov 1974 (entry and data table); NSSDCA and all others: 10 Dec 1974 | 10 Dec 1974: Siddiqi typo (rule 4) | settled |
| Pioneer 8 solar orbit | Siddiqi: "1.0080 x 0.9892 AU"; NSSDCA: 0.99 x 1.09 AU | NSSDCA: Siddiqi's pair is impossible as printed (rule 3) | settled |
| Venera 11 bus orbit | Siddiqi: "1.715 x 1.116 AU" | 0.715 x 1.116 AU: a perihelion beyond Venus is impossible after a Venus flyby; the flyby fit lands on 0.718 (rule 3) | settled |
| Venera 16 orbit insertion | PDS/NSSDCA text: 1983-10-11 (with a copy error); Siddiqi: 1983-10-14 06:22 UT | not decided; needs a primary source (Lavochkin, IKI) | open |
| Pioneer 6, 1996-1999 position | Horizons -6 reconstruction vs JPL orbital elements (Matousek): 0.9 AU apart; Horizons' header says use cautiously; the elements meet the 1960s path within 0.03 AU | JPL elements (rules 3, 4) | settled |
| Luna 11 launch date | NSSDCA, Siddiqi 2018: 24 Aug 1966; Wikipedia list (citing Siddiqi 2002): 21 Aug | 24 Aug; whether the 2002 edition said 21 Aug is unchecked (PDF not retrievable) | settled (note open) |
| ISEE-3 COSPAR ID | NSSDCA, Siddiqi: 1978-079A; Wikipedia list: 1976-003A (Helios B's) | 1978-079A: Wikipedia copy error | settled; Wikipedia note drafted |
| Europa Clipper Earth flyby time | Horizons (2026-12-01): 20:15 TDB, 3,228 km; Wikipedia: 4:15 PM EST (21:15 UTC), citing a source that says 20:15 UTC | Horizons; Wikipedia conversion error | settled; as-flown value due after 2026-12-03 |
| Venera 14 flyby distance | Siddiqi: 36,000 km; Wikipedia infobox: 26,050 km, uncited | 36,000 km | settled; Wikipedia note drafted |
| Venera 13/14 bus orbits | Wikipedia infobox, uncited: 0.70/0.71 x 0.99 AU, matching the pre-flyby cruise orbit; Siddiqi: none; NSSDCA records gone from the live catalog | not used: the tracks stay at Venus (rule 7) | open: archived NSSDCA trajectory pages, Ulivi & Harland p. 289, IKI/Lavochkin |
| Nozomi lunar swing-bys | JAXA: 1998-08-24, 1998-12-08; NASA and Wikipedia: 1998-09-24, 1998-12-18 | JAXA (the operator) | settled, both shown in the note |
| Nozomi contact loss (2002) | NASA fact sheet: lost 15 May, beacon found ~2 months later; other reports: telemetry lost 21 April (flare) | 15 May to ~15 July 2002 as the silence, labelled approximate | open on the exact dates |
| Venera 13 bus, last data | Venera 13 bus: Siddiqi "at least 25 Apr 1983" vs Ulivi & Harland "12 Apr 1983" | 25 Apr 1983, approximate (latest cited) | settled |
| Team Miles outcome | NSSDCA: failure; Wikipedia Moon list: success | listed, not mapped (nothing to draw) | open |
| Sakigake Earth swing-bys | Siddiqi: 8 Jan 1992 (88,790 km), then distant passes in "June 1993 and July 1994" (no days given) | Siddiqi; mid-month days assumed and labelled in the note | settled (days approximate) |
| Mariner 4 solar orbit | Wikipedia variants: 1.110 x 1.570 AU and 1.107 x 1.561 AU | JPL elements (Wilson) used instead | settled |
