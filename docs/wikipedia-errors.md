# Wikipedia errors found

Errors in Wikipedia found while building the simulator, with the evidence,
the edit that introduced each one, and a message ready to send. The
maintainer prefers to ask the editor (or the article's talk page) to fix
them rather than editing directly, to avoid edit wars. None has been sent
yet.

Found 2026-12-02. Edit histories were searched with the MediaWiki API
(first revision containing the text, checked against the revision just
before it); editor activity is as of that date. How conflicts are settled
in this project: `docs/source-conflicts.md`.

| # | Article | Error | Correct | Introduced | Contact |
|---|---|---|---|---|---|
| 1 | Europa Clipper | Earth flyby "4:15 PM EST" | 3:15 PM EST (20:15 UTC) | SpaceNerd13, 2024-12-21 | User talk (active) |
| 2 | List of Solar System probes | ISEE-3 COSPAR 1976-003A | 1978-079A | Seddon, 2008-07-01 | User talk (active) |
| 3 | List of missions to the Moon | Luna 11 launch 21 August 1966 | 24 August 1966 | WDGraham, 2013-01-21 (page creation) | Article talk page (editor inactive) |
| 4 | Venera 14 | flyby distance 26,050 km | 36,000 km | IP 187.126.200.39, 2017-07-29 | Article talk page |

## 1. Europa Clipper: Earth flyby time

- **Article:** https://en.wikipedia.org/wiki/Europa_Clipper (infobox,
  Earth gravity assist): `arrival_date = December 3, 2026 4:15 PM EST`.
- **Its own citation** is a NASA *Eyes on the Solar System* link whose URL
  carries the time `2026-12-03T20:15:44.392+00:00`. 20:15 UTC is 3:15 PM
  EST (UTC-5), so the edit converted the cited time wrongly by an hour.
- **Independent check:** JPL Horizons (spacecraft -159, trajectory revised
  2026-12-01): closest approach 2026-12-03 20:15 TDB (20:14 UTC), 9,607 km
  from Earth's centre, 3,228 km altitude.
- **Introduced:** revision 1264348100, 2024-12-21 17:34 UTC, by
  **SpaceNerd13**, summary "added times of flyby using eyes of the solar
  system" (the previous revision had the date only).
  Diff: https://en.wikipedia.org/w/index.php?diff=1264348100
- **Editor:** registered 2024-11-06, 115 edits, last edit 2026-11-20:
  active. Message on their talk page: https://en.wikipedia.org/wiki/User_talk:SpaceNerd13
- **Note:** after the flyby (2026-12-03) the as-flown time from NASA may
  replace both.

> **Europa Clipper Earth flyby time**
> Hi! In Europa Clipper's infobox the Earth flyby reads "December 3, 2026 4:15 PM EST". The cited Eyes on the Solar System link is timestamped 2026-12-03T20:15:44Z, which is 3:15 PM EST (UTC−5), so I think the conversion slipped by an hour. JPL Horizons (trajectory revised 2026-12-01) also gives closest approach at 20:15 TDB, about 3,228 km altitude. Could you take a look? Thanks!

## 2. List of Solar System probes: ISEE-3's COSPAR ID

- **Article:** https://en.wikipedia.org/wiki/List_of_Solar_System_probes
  (Solar probes table): the ISEE-3 row shows `{{COSPAR|1976-003A}}`, the
  same ID as the Helios B row directly above it.
- **Correct:** ISEE-3 is 1978-079A (NSSDCA,
  https://nssdc.gsfc.nasa.gov/nmc/spacecraft/display.action?id=1978-079A;
  Siddiqi, *Beyond Earth*, p. 169). 1976-003A is Helios B.
- **Introduced:** revision 222907938, 2008-07-01 18:14 UTC, by **Seddon**,
  summary "/* Solar probes */ references". Before it, the row linked
  NSSDCA's 1978-079A record; the edit turned the links into citations and
  pasted Helios B's ID into ISEE-3's row.
  Diff: https://en.wikipedia.org/w/index.php?diff=222907938
- **Editor:** registered 2006-07-11, 11,548 edits, last edit 2026-09-19:
  active. https://en.wikipedia.org/wiki/User_talk:Seddon
- **In this project:** the mission list logs it
  (`data/catalog/missions.json` discrepancies) and re-homes the row by
  hand (`tools/build_mission_list.py`).

> **ISEE-3 COSPAR ID in List of Solar System probes**
> Hi! In List of Solar System probes, the ISEE-3 row shows {{COSPAR|1976-003A}}, which is Helios B's ID (the row above). It looks like it changed in your 2008-07-01 edit adding references (diff 222907938); before that, the row linked NSSDCA 1978-079A, ISEE-3's correct ID (https://nssdc.gsfc.nasa.gov/nmc/spacecraft/display.action?id=1978-079A). Would you mind fixing it? Thanks!

## 3. List of missions to the Moon: Luna 11's launch date

- **Article:** https://en.wikipedia.org/wiki/List_of_missions_to_the_Moon:
  the Luna 11 row gives `{{dts|21 August 1966}}`.
- **Correct:** 24 August 1966, 08:03:21 UT (Siddiqi, *Beyond Earth*, NASA
  SP-2018-4041, p. 81:
  https://www.nasa.gov/sites/default/files/atoms/files/beyond-earth-tagged.pdf#page=81;
  NSSDCA 1966-078A:
  https://nssdc.gsfc.nasa.gov/nmc/spacecraft/display.action?id=1966-078A).
- **Citation in the row:** its note cites `DSC66`, Siddiqi's earlier
  *Deep Space Chronicle* (NASA Monographs in Aerospace History No. 24,
  2002), 1966 chapter. **Open question:** that edition's text couldn't be
  retrieved (history.nasa.gov/monograph24 is gone; the 2008 UNT web
  archive copy returned an empty file), so it isn't known whether the
  2002 book itself says 21 August (corrected in the 2018 edition) or the
  list mis-copied it. Check the 2002 PDF before sending, and word the note
  accordingly.
- **Introduced:** revision 534234790, 2013-01-21 22:46 UTC, by
  **WDGraham**, summary "experimenting": the page's first revision, so the
  date has been there since the list was created.
- **Editor:** 45,201 edits, last edit 2015-02-14: inactive. Use the
  article's talk page: https://en.wikipedia.org/wiki/Talk:List_of_missions_to_the_Moon

> **Luna 11 launch date**
> The Luna 11 row gives 21 August 1966. NSSDCA (1966-078A) and Siddiqi, *Beyond Earth* (NASA SP-2018-4041, p. 81: "24 August 1966 / 08:03:21 UT") both give 24 August 1966. The row cites Siddiqi's earlier *Deep Space Chronicle* (2002); if that edition says 21 August, the 2018 revision corrects it. The 21 August date has been there since the list was created in 2013. Could someone update it to 24 August?

## 4. Venera 14: flyby distance

- **Article:** https://en.wikipedia.org/wiki/Venera_14 (infobox, flyby
  probe): `distance = {{convert|26,050|km|mi|abbr=on}}`, no citation.
- **Correct:** 36,000 km. Siddiqi, *Beyond Earth*, p. 176
  (https://www.nasa.gov/sites/default/files/atoms/files/beyond-earth-tagged.pdf#page=176),
  already cited elsewhere in the article: "The flyby probe meanwhile passed
  Venus at a range of 36,000 kilometers—much closer than originally
  planned". (Venera 13's article gives ~36,000 km for its twin.)
- **Introduced:** revision 792832453, 2017-07-29 00:18 UTC, by an
  unregistered editor (IP 187.126.200.39), no summary; the field was empty
  before. Diff: https://en.wikipedia.org/w/index.php?diff=792832453
- **Contact:** an IP can't be reached reliably. Use the article's talk
  page: https://en.wikipedia.org/wiki/Talk:Venera_14

> **Venera 14 flyby distance**
> The infobox gives the flyby probe's distance as 26,050 km, uncited (added by an IP editor in 2017). Siddiqi, *Beyond Earth* (p. 176), already cited in the article, says the flyby probe "passed Venus at a range of 36,000 kilometers". Could someone update it, or add a source if 26,050 km comes from somewhere else?

## Disagreements that are not Wikipedia errors

Recorded here so they aren't raised by mistake; see `docs/source-conflicts.md`.

- **Nozomi's lunar swing-by dates:** Wikipedia and NASA give 1998-09-24
  and 1998-12-18; JAXA gives 1998-08-24 and 1998-12-08. A disagreement
  between agencies; the app uses JAXA.
- **Venera 13 bus, last data:** the article gives "at least 25 April 1983"
  (Siddiqi) and "12 April 1983" (Ulivi & Harland); each is cited.
- **Venera 13/14 bus orbits:** uncited infobox figures (0.70/0.71 x 0.99
  AU) that match the Earth-to-Venus cruise orbit, not the post-flyby one.
  Possibly copied from an old NSSDCA page; can't be called wrong without
  that page. Unconfirmed.
- **Team Miles:** NSSDCA lists a failure, Wikipedia's Moon list a success.
  A judgement about a cubesat that was never heard from; not a clear error.
