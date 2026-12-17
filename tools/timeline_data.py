#!/usr/bin/env python3
"""Writes each flight's `timeline` block: the mission phases its legs can't
express (orbit end dates, landings, surface operations, losses, impacts).
The app merges these with what the legs already give (launch, gravity
assists, fitted orbits, planet tours) to draw a body's mission timeline.

Entry: {"body": <leg-style key: planet, SMALL_BODIES key, or moon name>,
        "kind": orbit | ground | landing | flyby | impact | lost | entry,
        "start": date, "end": date (bars only), "ongoing": true (bar still
        running), "label": short text}
An explicit orbit for a body replaces the derived one (fitted orbit / tour
span) for that body; an explicit flyby on a gravity-assist date replaces
the derived flyby.

    python3 tools/timeline_data.py    # rewrite every listed flight
"""
import json, os, re, sys

def bar(body, kind, start, end=None, label="", ongoing=False):
    e = {"body": body, "kind": kind, "start": start}
    if end: e["end"] = end
    if ongoing: e["ongoing"] = True
    if label: e["label"] = label
    return e

def ev(body, kind, date, label=""):
    e = {"body": body, "kind": kind, "start": date}
    if label: e["label"] = label
    return e

T = {
  # ---- Mars ----
  "phobos_1": [ev("Mars", "lost", "1988-09-02", "Contact lost in cruise (bad uploaded command)")],
  "phobos_2": [bar("Mars", "orbit", "1989-01-29", "1989-03-27", "Mars orbit; approach to Phobos"),
               ev("Mars", "lost", "1989-03-27", "Contact lost before the Phobos landers were released")],
  "mars_observer": [ev("Mars", "lost", "1993-08-21", "Contact lost three days before orbit insertion")],
  "mars_global_surveyor": [bar("Mars", "orbit", "1997-09-12", "2006-11-02", "Mapping orbit"),
                           ev("Mars", "lost", "2006-11-02", "Contact lost")],
  "mars_pathfinder": [ev("Mars", "landing", "1997-07-04", "Landed in Ares Vallis (airbags)"),
                      bar("Mars", "ground", "1997-07-04", "1997-09-27", "Lander and Sojourner rover")],
  "mars_climate_orbiter": [ev("Mars", "lost", "1999-09-23", "Destroyed at orbit insertion (unit mix-up)")],
  "mars_polar_lander": [ev("Mars", "lost", "1999-12-03", "Lost during landing")],
  "mars_odyssey": [bar("Mars", "orbit", "2001-10-24", label="Orbit", ongoing=True)],
  "mars_express": [bar("Mars", "orbit", "2003-12-25", label="Orbit", ongoing=True),
                   ev("Mars", "landing", "2003-12-25", "Beagle 2 landed but never made contact (found in 2015)")],
  "spirit_mer_a": [ev("Mars", "landing", "2004-01-04", "Landed in Gusev crater"),
                   bar("Mars", "ground", "2004-01-04", "2010-03-22", "Spirit rover (last contact)")],
  "opportunity_mer_b": [ev("Mars", "landing", "2004-01-25", "Landed in Meridiani Planum"),
                        bar("Mars", "ground", "2004-01-25", "2018-06-10", "Opportunity rover (last contact)")],
  "mro": [bar("Mars", "orbit", "2006-03-10", label="Orbit", ongoing=True)],
  "phoenix": [ev("Mars", "landing", "2008-05-25", "Landed near the north pole"),
              bar("Mars", "ground", "2008-05-25", "2008-11-02", "Phoenix lander (last contact)")],
  "curiosity": [ev("Mars", "landing", "2012-08-06", "Landed in Gale crater (sky crane)"),
                bar("Mars", "ground", "2012-08-06", label="Curiosity rover", ongoing=True)],
  "maven": [bar("Mars", "orbit", "2014-09-22", "2025-12-06", "Orbit (contact lost)"),
            ev("Mars", "lost", "2025-12-06", "Contact lost")],
  "mom_mangalyaan": [bar("Mars", "orbit", "2014-09-24", "2022-04-23", "Orbit"),
                     ev("Mars", "lost", "2022-04-23", "Contact lost (announced October 2022)")],
  "exomars_tgo": [bar("Mars", "orbit", "2016-10-19", label="Orbit", ongoing=True),
                  ev("Mars", "impact", "2016-10-19", "Schiaparelli lander crashed")],
  "insight": [ev("Mars", "landing", "2018-11-26", "Landed in Elysium Planitia"),
              bar("Mars", "ground", "2018-11-26", "2022-12-15", "InSight lander (last contact)")],
  "hope_mars": [bar("Mars", "orbit", "2021-02-09", label="Orbit", ongoing=True)],
  "tianwen1": [bar("Mars", "orbit", "2021-02-10", label="Orbiter", ongoing=True),
               ev("Mars", "landing", "2021-05-14", "Zhurong landed in Utopia Planitia"),
               bar("Mars", "ground", "2021-05-14", "2022-05-20", "Zhurong rover (hibernated, never woke)")],
  "perseverance": [ev("Mars", "landing", "2021-02-18", "Landed in Jezero crater"),
                   bar("Mars", "ground", "2021-02-18", label="Perseverance rover (and Ingenuity)", ongoing=True)],
  "nozomi": [ev("Mars", "flyby", "2003-12-14", "Orbit insertion abandoned; flew past Mars")],
  # ---- Venus ----
  # Venera landers: surface times from NSSDCA (127 and 60 min); landing clock
  # times from secondary sources. The buses flew past during the landing.
  "venera_13": [ev("Venus", "landing", "1982-03-01T03:57:21Z", "Lander touched down east of Phoebe Regio"),
                bar("Venus", "ground", "1982-03-01T03:57:21Z", "1982-03-01T06:04:21Z", "Lander worked 127 minutes; first colour surface images"),
                ev("Venus", "flyby", "1982-03-01T03:57:21Z", "Bus flew past, relaying the lander's data")],
  "venera_14": [ev("Venus", "landing", "1982-03-05T07:00:10Z", "Lander touched down on a basalt plain"),
                bar("Venus", "ground", "1982-03-05T07:00:10Z", "1982-03-05T08:00:10Z", "Lander worked about 60 minutes"),
                ev("Venus", "flyby", "1982-03-05T07:00:10Z", "Bus flew past, relaying the lander's data")],
  # Venera 15/16: "operated for approximately one year" (PDS/NSSDCA); the end
  # dates are approximate.
  "venera_15": [bar("Venus", "orbit", "1983-10-10", "1984-10-10", "Radar-mapping orbit (about a year; end approximate)")],
  "venera_16": [bar("Venus", "orbit", "1983-10-11", "1984-10-11", "Radar-mapping orbit (about a year; end approximate)")],
  "pioneer_venus_1": [bar("Venus", "orbit", "1978-12-04", "1992-10-08", "Orbit (radar mapping, upper atmosphere)"),
                      ev("Venus", "entry", "1992-10-08", "Fuel exhausted; burned up in the atmosphere")],
  "pioneer_venus_2": [ev("Venus", "entry", "1978-12-09T18:45:32Z", "Large probe and three small probes entered"),
                      ev("Venus", "landing", "1978-12-09T19:47:59Z", "Day probe reached the surface"),
                      bar("Venus", "ground", "1978-12-09T19:47:59Z", "1978-12-09T20:55:36Z", "Day probe: 67 min of signal from the surface"),
                      ev("Venus", "entry", "1978-12-09T20:21:52Z", "Bus burned up in the upper atmosphere")],
  "venera_11": [ev("Venus", "landing", "1978-12-25T03:24:00Z", "Lander touched down"),
                bar("Venus", "ground", "1978-12-25T03:24:00Z", "1978-12-25T04:59:00Z", "Lander: 95 min relayed via the bus"),
                ev("Venus", "flyby", "1978-12-25T05:00:00Z", "Bus flew past (~35,000 km), into solar orbit")],
  "venera_12": [ev("Venus", "landing", "1978-12-21T03:30:00Z", "Lander touched down"),
                bar("Venus", "ground", "1978-12-21T03:30:00Z", "1978-12-21T05:20:00Z", "Lander: ~110 min relayed via the bus"),
                ev("Venus", "flyby", "1978-12-21T05:30:00Z", "Bus flew past, into solar orbit")],
  "magellan": [bar("Venus", "orbit", "1990-08-10", "1994-10-12", "Radar mapping orbit"),
               ev("Venus", "entry", "1994-10-13", "Deliberately entered the atmosphere")],
  "venus_express": [bar("Venus", "orbit", "2006-04-11", "2014-11-28", "Orbit (contact lost)"),
                    ev("Venus", "lost", "2014-11-28", "Contact lost after its fuel ran out")],
  "akatsuki": [ev("Venus", "flyby", "2010-12-07", "Orbit insertion failed; flew past Venus"),
               bar("Venus", "orbit", "2015-12-07", "2024-04-25", "Orbit (second attempt succeeded)"),
               ev("Venus", "lost", "2024-04-25", "Contact lost")],
  # ---- Mercury ----
  "messenger": [bar("Mercury", "orbit", "2011-03-18", "2015-04-30", "Orbit"),
                ev("Mercury", "impact", "2015-04-30", "Impacted Mercury at end of mission")],
  "bepicolombo": [bar("Mercury", "orbit", "2026-11-21", label="Orbit (MPO and Mio)", ongoing=True)],
  # ---- Jupiter ----
  "galileo": [ev("Jupiter", "entry", "1995-12-07", "Atmospheric probe entered Jupiter"),
              bar("Jupiter", "orbit", "1995-12-08", "2003-09-21", "Orbit tour"),
              ev("Jupiter", "impact", "2003-09-21", "Deliberately entered Jupiter")],
  "juno": [bar("Jupiter", "orbit", "2016-07-05", label="Polar orbit", ongoing=True)],
  # ---- Saturn ----
  # Flybys: closest approach from Horizons -82 (pull_horizons.py, 2-minute
  # samples), altitudes above the mean radius from the same pull; the cruise
  # legs are fixes now, not gravity_assist legs, so the flybys are listed
  # here. Huygens: NASA Science Cassini-Huygens page (entry 09:05:56 UT,
  # touchdown 11:38:11 UT, spacecraft event time) and NASA's Jan 2005
  # significant-events page (1 h 12 min 09 s of surface data via Cassini).
  # Saturn entry: Horizons -82 header schedule (10:31 UTC at Saturn).
  "cassini": [ev("Venus", "flyby", "1998-04-26T13:44:41Z", "Gravity assist · 284 km up"),
              ev("Venus", "flyby", "1999-06-24T20:29:55Z", "Gravity assist · 603 km up"),
              ev("Earth", "flyby", "1999-08-18T03:28:25Z", "Gravity assist · 1,179 km up"),
              ev("Jupiter", "flyby", "2000-12-30T10:04:22Z", "Gravity assist · 9.7 million km"),
              bar("Saturn", "orbit", "2004-07-01", "2017-09-15T10:31:00Z", "Orbit tour"),
              ev("Saturn", "entry", "2017-09-15T10:31:00Z", "Grand Finale: entered Saturn"),
              ev("Titan", "entry", "2005-01-14T09:05:56Z", "Huygens entered Titan's atmosphere"),
              ev("Titan", "landing", "2005-01-14T11:38:11Z", "Huygens probe landed (72 minutes of surface data)"),
              bar("Titan", "ground", "2005-01-14T11:38:11Z", "2005-01-14T12:50:20Z", "Huygens on the surface (1 h 12 min of data via Cassini)")],
  # ---- Small bodies ----
  "near_shoemaker": [bar("eros", "orbit", "2000-02-14", "2001-02-12", "Orbit"),
                     ev("eros", "landing", "2001-02-12", "Touched down: first landing on an asteroid"),
                     bar("eros", "ground", "2001-02-12", "2001-02-28", "Surface operations")],
  "hayabusa": [bar("itokawa", "orbit", "2005-09-12", "2005-12-08", "Station-keeping near Itokawa"),
               ev("itokawa", "landing", "2005-11-19", "First touchdown"),
               ev("itokawa", "landing", "2005-11-25", "Second touchdown (sample)")],
  "hayabusa2": [bar("ryugu", "orbit", "2018-06-27", "2019-11-13", "Station-keeping near Ryugu"),
                ev("ryugu", "landing", "2018-09-21", "MINERVA-II1 rovers landed"),
                ev("ryugu", "landing", "2018-10-03", "MASCOT lander (~17 hours)"),
                bar("ryugu", "ground", "2018-10-03", "2018-10-04", "MASCOT on the surface"),
                ev("ryugu", "landing", "2019-02-21", "First touchdown (sample)"),
                ev("ryugu", "impact", "2019-04-05", "Small Carry-on Impactor made a crater"),
                ev("ryugu", "landing", "2019-07-11", "Second touchdown (subsurface sample)")],
  "osiris_rex": [bar("bennu", "orbit", "2018-12-03", "2021-05-10", "Proximity operations"),
                 ev("bennu", "landing", "2020-10-20", "Touch-and-go sample collection")],
  "dawn": [bar("vesta", "orbit", "2011-07-16", "2012-09-05", "Orbit"),
           bar("ceres", "orbit", "2015-03-06", "2018-10-31", "Orbit (mission ended, out of fuel)")],
  "rosetta": [bar("67P", "orbit", "2014-08-06", "2016-09-30", "Escort orbit"),
              ev("67P", "landing", "2014-11-12", "Philae landed (bounced twice)"),
              bar("67P", "ground", "2014-11-12", "2014-11-15", "Philae surface operations"),
              ev("67P", "impact", "2016-09-30", "Rosetta set down on the comet at end of mission")],
  "deep_impact": [ev("tempel1", "impact", "2005-07-04", "Impactor struck Tempel 1; flyby spacecraft watched")],
  "dart": [ev("didymos", "impact", "2022-09-26", "Struck Dimorphos, changing its orbit")],
  "chunge2_toutatis": [ev("toutatis", "flyby", "2012-12-13", "Flyby at ~3 km")],
  "stardust": [ev("annefrank", "flyby", "2002-11-02", "Flyby"),
               ev("wild2", "flyby", "2004-01-02", "Flyby; collected coma dust")],
  "deep_space_1": [ev("braille", "flyby", "1999-07-29", "Flyby"),
                   ev("borrelly", "flyby", "2001-09-22", "Flyby")],
  "lucy": [ev("patroclus", "flyby", "2033-03-03", "Flyby of the Patroclus–Menoetius binary (planned)")],
  # ---- 1972-1973 (chunk J). Times: Siddiqi, Beyond Earth (NASA SP-2018-4041);
  # Mars 6 times are signal-reception times. Mars 5 orbit date: Wikipedia/NSSDCA.
  "venera_8": [ev("Venus", "entry", "1972-07-22T08:37:00Z", "Lander entered the atmosphere at 11.6 km/s"),
               ev("Venus", "landing", "1972-07-22T09:29:00Z", "First landing on Venus's day side"),
               bar("Venus", "ground", "1972-07-22T09:29:00Z", "1972-07-22T10:19:00Z", "Lander on the surface (50 min)")],
  "mars_4": [ev("Mars", "flyby", "1974-02-10T15:34:00Z", "Flew past at 1,844 km (orbit insertion failed); 12 images")],
  "mars_5": [bar("Mars", "orbit", "1974-02-12T15:44:00Z", "1974-02-28", "In Mars orbit until it lost pressure; 43 usable images")],
  "mars_6": [ev("Mars", "entry", "1974-03-12T09:05:53Z", "Lander entered the atmosphere; first direct atmosphere data"),
             ev("Mars", "landing", "1974-03-12T09:11:05Z", "Contact lost seconds before touchdown"),
             ev("Mars", "flyby", "1974-03-12", "Bus flew past (~1,600 km)")],
  "mars_7": [ev("Mars", "flyby", "1974-03-09", "Lander missed Mars by ~1,300 km; bus flew past")],
  "mariner_10": [ev("Venus", "flyby", "1974-02-05T17:01:00Z", "Flyby at 5,768 km: first gravity assist"),
                 ev("Mercury", "flyby", "1974-03-29T20:47:00Z", "Mercury I at 703 km: first close look at Mercury"),
                 ev("Mercury", "flyby", "1974-09-21T20:59:00Z", "Mercury II at 48,069 km: southern polar region"),
                 ev("Mercury", "flyby", "1975-03-16T22:39:00Z", "Mercury III at 327 km: the closest pass")],
  # ---- MarCO-A/B (2018): closest approaches computed from JPL Horizons -65/-66
  # (MarCO-B's is from its planning prediction; Wikipedia's ~3,500 km is a
  # 2015 pre-launch figure); last contacts from NASA Science's MarCO page ----
  "marco_a": [ev("Mars", "flyby", "2018-11-26T19:43:51Z", "With MarCO-B, the first CubeSats past another planet: 5,024 km from Mars' centre (~1,630 km up, JPL Horizons); relayed InSight's landing")],
  "marco_b": [ev("Mars", "flyby", "2018-11-26T19:46:51Z", "Flyby at 5,145 km from Mars' centre (~1,760 km up, JPL Horizons prediction); relayed InSight's landing, imaged Mars")],
  # ---- Pioneer 10 and 11: planet closest approaches from Siddiqi, Beyond Earth
  # (UT, distance above the cloud tops); moon passes computed from JPL Horizons
  # (-23/-24 relative to each moon, tools/moon_passes.py), except moons the
  # planet tours already supply ----
  "pioneer_10": [ev("Jupiter", "flyby", "1973-12-04T02:26:00Z", "First Jupiter flyby: 130,354 km above the cloud tops; first close-up images, intense radiation belts"),
                 ev("Io", "flyby", "1973-12-03T23:06:00Z", "Passed at ~354,000 km (closest approach, JPL Horizons)"),
                 ev("Europa", "flyby", "1973-12-03T19:47:00Z", "Passed at ~321,000 km (closest approach, JPL Horizons)"),
                 ev("Ganymede", "flyby", "1973-12-03T14:08:00Z", "Passed at ~447,000 km (closest approach, JPL Horizons)"),
                 ev("Callisto", "flyby", "1973-12-03T10:03:00Z", "Passed at ~1,410,000 km (closest approach, JPL Horizons)")],
  "pioneer_11": [ev("Jupiter", "flyby", "1974-12-03T05:22:00Z", "Flyby 42,500 km above the cloud tops; first images of Jupiter's poles"),
                 ev("Saturn", "flyby", "1979-09-01T16:31:00Z", "First Saturn flyby: 20,900 km above the cloud tops; F ring and a small new moon found"),
                 ev("Io", "flyby", "1974-12-03T03:08:00Z", "Passed at ~313,000 km (closest approach, JPL Horizons)"),
                 ev("Europa", "flyby", "1974-12-03T04:19:00Z", "Passed at ~587,000 km (closest approach, JPL Horizons)"),
                 ev("Ganymede", "flyby", "1974-12-02T22:11:00Z", "Passed at ~690,000 km (closest approach, JPL Horizons)"),
                 ev("Callisto", "flyby", "1974-12-02T08:18:00Z", "Passed at ~780,000 km (closest approach, JPL Horizons)"),
                 ev("Tethys", "flyby", "1979-09-01T18:26:00Z", "Passed at ~329,000 km (closest approach, JPL Horizons)"),
                 ev("Dione", "flyby", "1979-09-01T15:59:00Z", "Passed at ~292,000 km (closest approach, JPL Horizons)"),
                 ev("Rhea", "flyby", "1979-09-01T22:15:00Z", "Passed at ~345,000 km (closest approach, JPL Horizons)"),
                 ev("Titan", "flyby", "1979-09-02T18:01:00Z", "Passed at ~363,000 km (closest approach, JPL Horizons)"),
                 ev("Iapetus", "flyby", "1979-08-29T06:06:00Z", "Passed at ~1,030,000 km (closest approach, JPL Horizons)")],
  # ---- Voyagers: planet closest approaches from NASA NSSDC's Voyager table
  # (planetary radii x NSSDC's radius, UTC at the spacecraft); moon flybys at
  # Jupiter and Saturn come from the planet tours; Uranus, Miranda, Neptune
  # and Triton are listed explicitly (Siddiqi; Horizons). Every other modelled
  # moon of each planet passed is listed with its closest approach, computed
  # from JPL Horizons (-31/-32 relative to each moon, 1-minute steps), so
  # each moon's mission list includes the Voyager that flew by it ----
  "voyager_2": [ev("Jupiter", "flyby", "1979-07-09T22:29:51Z", "Closest approach at 10.11 RJ (~722,000 km from the centre)"),
                ev("Saturn", "flyby", "1981-08-26T03:24:57Z", "Closest approach at 2.67 RS (~161,000 km); through the ring plane"),
                ev("Uranus", "flyby", "1986-01-24T17:59:47Z", "First visit: 4.19 RU (~107,000 km); 10 new moons, tilted magnetic field"),
                ev("Miranda", "flyby", "1986-01-24T17:03:00Z", "Flyby at 28,260 km: a jumbled patchwork of terrains"),
                ev("Neptune", "flyby", "1989-08-25T03:56:36Z", "First visit: 1.18 RN (~29,200 km), 4,800 km over the cloud tops"),
                ev("Triton", "flyby", "1989-08-25T09:10:00Z", "Flyby at ~39,700 km: coldest surface measured, nitrogen plumes"),
                ev("Io", "flyby", "1979-07-09T23:18:00Z", "Passed at ~1,130,000 km (closest approach, JPL Horizons)"),
                ev("Dione", "flyby", "1981-08-26T01:05:00Z", "Passed at ~502,000 km (closest approach, JPL Horizons)"),
                ev("Rhea", "flyby", "1981-08-26T06:29:00Z", "Passed at ~645,000 km (closest approach, JPL Horizons)"),
                ev("Titan", "flyby", "1981-08-25T09:38:00Z", "Passed at ~666,000 km (closest approach, JPL Horizons)"),
                ev("Iapetus", "flyby", "1981-08-23T01:28:00Z", "Passed at ~908,000 km (closest approach, JPL Horizons)"),
                ev("Ariel", "flyby", "1986-01-24T16:20:00Z", "Passed at ~127,000 km (closest approach, JPL Horizons)"),
                ev("Umbriel", "flyby", "1986-01-24T20:53:00Z", "Passed at ~324,000 km (closest approach, JPL Horizons)"),
                ev("Titania", "flyby", "1986-01-24T15:09:00Z", "Passed at ~364,000 km (closest approach, JPL Horizons)"),
                ev("Oberon", "flyby", "1986-01-24T16:12:00Z", "Passed at ~469,000 km (closest approach, JPL Horizons)"),
                ev("Nereid", "flyby", "1989-08-25T00:07:00Z", "Passed at ~4,650,000 km (closest approach, JPL Horizons)")],
  "voyager_1": [ev("Jupiter", "flyby", "1979-03-05T12:05:26Z", "Closest approach at 4.89 RJ (~349,000 km); Io's volcanoes, a faint ring"),
                ev("Saturn", "flyby", "1980-11-12T23:46:30Z", "Closest approach at 3.09 RS (~186,000 km); spokes, shepherd moons"),
                ev("Europa", "flyby", "1979-03-05T17:19:00Z", "Passed at ~733,000 km (closest approach, JPL Horizons)"),
                ev("Tethys", "flyby", "1980-11-12T22:16:00Z", "Passed at ~415,000 km (closest approach, JPL Horizons)"),
                ev("Iapetus", "flyby", "1980-11-14T19:13:00Z", "Passed at ~2,480,000 km (closest approach, JPL Horizons)")],
  # ---- Halley Armada (1984-86) ----
  "vega_1": [ev("Venus", "entry", "1985-06-11", "Descent module entered; balloon floated in the clouds ~46 h"),
             ev("Venus", "landing", "1985-06-11", "Lander touched down north of Aphrodite Terra"),
             bar("Venus", "ground", "1985-06-11", "1985-06-11", "Lander on the surface (~56 min)"),
             ev("halley", "flyby", "1986-03-06", "Flyby at 8,889 km: first close images of a comet nucleus")],
  "vega_2": [ev("Venus", "entry", "1985-06-15", "Descent module entered; balloon floated in the clouds ~46 h"),
             ev("Venus", "landing", "1985-06-15", "Lander touched down in Rusalka Planitia"),
             bar("Venus", "ground", "1985-06-15", "1985-06-15", "Lander on the surface (~57 min)"),
             ev("halley", "flyby", "1986-03-09", "Flyby at 8,030 km")],
  "sakigake": [ev("halley", "flyby", "1986-03-11", "Distant flyby (7 million km), monitoring the solar wind")],
  "suisei": [ev("halley", "flyby", "1986-03-08", "Flyby at 151,000 km; ultraviolet images of the hydrogen cloud")],
  "giotto": [ev("halley", "flyby", "1986-03-14", "Flyby at 596 km: the closest look at Halley's nucleus"),
             ev("grigg_skjellerup", "flyby", "1992-07-10", "Flyby at ~200 km: first spacecraft to visit two comets")],
  # ISEE-3 / ICE: lunar flyby distances from 12-minute NASA SPDF SSCWeb
  # positions (approximate), except the last (119.4 km, JPL Horizons -111
  # record). 2014: ISEE-3 Reboot Project, Horizons solution s45.
  "isee3": [bar("Earth", "orbit", "1978-11-20", "1982-06-10", "Halo orbit about Sun–Earth L1 (first libration-point orbit)"),
            ev("Moon", "flyby", "1983-03-30", "Lunar flyby 1 (~19,500 km altitude)"),
            ev("Moon", "flyby", "1983-04-23", "Lunar flyby 2 (~21,100 km)"),
            ev("Moon", "flyby", "1983-09-27", "Lunar flyby 3 (~22,400 km)"),
            ev("Moon", "flyby", "1983-10-21", "Lunar flyby 4 (~17,500 km)"),
            ev("Moon", "flyby", "1983-12-22", "Lunar flyby 5 at 119.4 km: escape from the Earth–Moon system"),
            ev("giacobini_zinner", "flyby", "1985-09-11", "Through the tail, 7,862 km from the nucleus: first comet flyby"),
            ev("Moon", "flyby", "2014-08-10", "ISEE-3 Reboot Project: flyby at 16,663 km (couldn't fire its engines)")],
  # ---- 1975 (chunk E): NSSDCA records 1975-075A/C, 1975-083A/C; Venera from
  # NSSDCA's Venus chronology + Wikipedia (NSSDCA catalog records unreachable) ----
  # ---- 1968-1971 (chunk I) ----
  "venera_5": [ev("Venus", "entry", "1969-05-16T06:02:00Z", "Probe entered the night-side atmosphere"),
               ev("Venus", "lost", "1969-05-16", "Data stopped after 52.5 min, about 18 km up (crushed at ~27 atm)")],
  "venera_6": [ev("Venus", "entry", "1969-05-17T06:05:00Z", "Probe entered the atmosphere"),
               ev("Venus", "lost", "1969-05-17", "Data stopped after 51 min, at ~27 atm")],
  "mariner_6": [ev("Mars", "flyby", "1969-07-31T05:19:07Z", "Flyby at 3,429 km; 24 close-up images")],
  "mariner_7": [ev("Mars", "flyby", "1969-08-05T05:00:49Z", "Flyby at 3,430 km; 33 close-up images")],
  "venera_7": [ev("Venus", "entry", "1970-12-15T04:58:38Z", "Capsule entered the atmosphere"),
               ev("Venus", "landing", "1970-12-15T05:34:10Z", "First landing on another planet"),
               bar("Venus", "ground", "1970-12-15T05:34:10Z", "1970-12-15T05:57:08Z", "23 min of faint signal from the surface")],
  "mars_2": [ev("Mars", "impact", "1971-11-27", "Lander crashed: first human-made object on Mars"),
             bar("Mars", "orbit", "1971-11-27T20:19:00Z", "1972-08-23", "Orbiter (contact lost about July 1972; end announced 1972-08-23)")],
  "mars_3": [ev("Mars", "landing", "1971-12-02T13:47:00Z", "First soft landing on Mars"),
             bar("Mars", "ground", "1971-12-02T13:50:35Z", "1971-12-02T13:50:50Z", "Signal for 14.5 s, then silence"),
             bar("Mars", "orbit", "1971-12-02", "1972-08-23", "Orbiter (contact lost about July 1972; end announced 1972-08-23)")],
  "mariner_9": [bar("Mars", "orbit", "1971-11-14T00:18:00Z", "1972-10-27T22:32:00Z", "First spacecraft to orbit another planet"),
                ev("Mars", "lost", "1972-10-27T22:32:00Z", "Last contact (attitude-control gas exhausted)")],
  "venera_9": [bar("Venus", "orbit", "1975-10-22", "1976-03-22", "Orbit (first spacecraft to orbit Venus)"),
               ev("Venus", "landing", "1975-10-22T05:13:00Z", "Lander touched down near Beta Regio"),
               bar("Venus", "ground", "1975-10-22T05:13:00Z", "1975-10-22T06:06:00Z", "53 min on the surface; first images from another planet's surface")],
  "venera_10": [bar("Venus", "orbit", "1975-10-25", "1976-03-17", "Orbit (end date approximate)"),
                ev("Venus", "landing", "1975-10-25", "Lander touched down near Beta Regio"),
                bar("Venus", "ground", "1975-10-25", "1975-10-25", "65 min on the surface")],
  "viking_1": [bar("Mars", "orbit", "1976-06-19", "1980-08-17", "Orbiter (1,485 orbits)"),
               ev("Mars", "landing", "1976-07-20T11:53:06Z", "Lander touched down in Chryse Planitia"),
               bar("Mars", "ground", "1976-07-20T11:53:06Z", "1982-11-13", "Lander (Thomas Mutch Memorial Station)"),
               ev("Mars", "lost", "1982-11-13", "Lander contact lost")],
  "viking_2": [bar("Mars", "orbit", "1976-08-07", "1978-07-25", "Orbiter (706 orbits)"),
               ev("Mars", "landing", "1976-09-03T22:58:20Z", "Lander touched down in Utopia Planitia"),
               bar("Mars", "ground", "1976-09-03T22:58:20Z", "1980-04-11", "Lander (1,281 sols)")],
  # ---- 1960-1964 (Siddiqi, Beyond Earth; NASA NSSDCA for the Mariners) ----
  "venera_1": [ev("Venus", "lost", "1961-02-22", "Contact lost in cruise (last session 1961-02-17)"),
               ev("Venus", "flyby", "1961-05-19", "Silent flyby at about 100,000 km (19-20 May)")],
  "mariner_2": [ev("Venus", "flyby", "1962-12-14T19:59:28Z", "Flyby at about 34,800 km: first successful planetary flyby")],
  "mars_1": [ev("Mars", "lost", "1963-03-21", "Contact lost 106 million km from Earth"),
             ev("Mars", "flyby", "1963-06-19", "Silent flyby at about 197,000 km")],
  "zond_1": [ev("Venus", "lost", "1964-05-25", "Last contact"),
             ev("Venus", "flyby", "1964-07-19", "Silent flyby at about 110,000 km")],
  "mariner_4": [ev("Mars", "flyby", "1965-07-15T01:00:57Z", "Flyby at 9,846 km: first close-up images of another planet")],
  "zond_2": [ev("Mars", "lost", "1964-12-14", "Last reported activity (plasma-thruster test); contact lost soon after"),
             ev("Mars", "flyby", "1965-08-06", "Silent flyby at about 650,000 km")],
  # ---- 1965-1967 (Siddiqi, Beyond Earth; NSSDCA for Mariner 5) ----
  "zond_3": [ev("Moon", "flyby", "1965-07-20", "Flyby at 9,220 km: 25 photos and 3 UV images of the unseen far side")],
  "venera_2": [ev("Venus", "flyby", "1966-02-27T02:52:00Z", "Flyby at ~24,000 km; contact never regained, no data returned")],
  "venera_3": [ev("Venus", "lost", "1966-02-16", "Contact lost two weeks before arrival"),
               ev("Venus", "impact", "1966-03-01T06:56:26Z", "Capsule struck Venus: first human-made object to reach another planet")],
  "venera_4": [ev("Venus", "entry", "1967-10-18T04:34:00Z", "Capsule entered the atmosphere; 93 min of data during the descent")],
  "mariner_5": [ev("Venus", "flyby", "1967-10-19T17:34:56Z", "Flyby at 4,094 km; radio occultation measured the atmosphere")],
}

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
for key, entries in T.items():
    p = os.path.join(ROOT, "data", "flights", key + ".json")
    src = open(p).read(); d = json.loads(src)
    # Appended (or replaced) as text, so the rest of the hand-formatted file
    # is left byte-for-byte alone.
    block = json.dumps(entries, indent=2).replace("\n", "\n  ")
    if "timeline" in d:
        # Replace just the existing array: keys after it (e.g. dataSources
        # appended by check_siddiqi.py --cite) are kept.
        m = re.search(r'"timeline"\s*:\s*', src)
        _, end = json.JSONDecoder().raw_decode(src, m.end())
        out = src[:m.end()] + block + src[end:]
    else:
        body = src.rstrip()
        assert body.endswith("}")
        body = body[:-1].rstrip()
        tail = "\n}" + ("\n" if src.endswith("\n") else "")
        out = body + ',\n  "timeline": ' + block + tail
    d["timeline"] = entries
    assert json.loads(out) == d, key
    open(p, "w").write(out)
print(f"wrote timeline for {len(T)} flights")
