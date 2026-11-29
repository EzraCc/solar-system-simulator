#!/usr/bin/env python3
"""Writes each flight's end-of-operations fields (maintainer, 2026-11-28):
a mission is active as long as the craft keeps working, however long past
its plan; when it goes silent for good, "lastContact" ends it (as for any
loss of signal). Still-working craft get "operatingAsOf", the latest date a
source confirms it working, which keeps them active until a lastContact is
recorded.

  lastContact        ISO date (representative if the source gives a period)
  lastContactApprox  the source's own wording when it gives only a period
  lastContactSource  citation
  operatingAsOf      ISO date a source confirms the craft working
  operatingSource    citation

Re-run after editing the tables; fields are written at the top of each
flight file by text insertion (formatting kept). Recheck operatingAsOf at
each data pull.

    python3 tools/mission_status_data.py
"""
import json, os, re

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SID = "A. A. Siddiqi, Beyond Earth (NASA SP-2018-4041)"
SID_URL = "https://www.nasa.gov/sites/default/files/atoms/files/beyond-earth-tagged.pdf#page="

def sid(page, words):
    return f"{SID}, p. {page} ({SID_URL}{page}): {words}"

# key -> (lastContact, approx wording or None, source)
ENDED = {
  "mariner_2": ("1963-01-03T07:00Z", None, "NASA Science, Mariner 2 mission page (https://science.nasa.gov/mission/mariner-2): contact maintained until 07:00 UT on 3 January 1963"),
  "mariner_4": ("1967-12-31", None, sid(61, "reactivated in October 1967 for tests supporting Mariner V; contact maintained until 31 December 1967")),
  "mariner_5": ("1968-10-14", None, sid(90, "contact lost 4 December 1967, briefly regained 14 October 1968, no further telemetry; attempts stopped 5 November 1968")),
  "mariner_6": ("1971-07-01", "mid-1971", sid(106, "NASA continued to receive data from the vehicle until mid-1971")),
  "mariner_7": ("1971-07-01", "mid-1971", sid(107, "NASA continued to receive data from the vehicle until mid-1971")),
  "mariner_10": ("1975-03-24T12:21Z", None, sid(141, "last contact at 12:21 UT on 24 March 1975, attitude-control gas exhausted")),
  "zond_3": ("1966-03-01", "early March 1966", sid(68, "last contact sometime in early March 1966, 153.5 million km away")),
  "pioneer_6": ("2000-12-08", None, sid(73, "2-hour contact on 8 December 2000 for the 35th anniversary, the very last contact")),
  "pioneer_7": ("1995-03-31", None, sid(80, "2 hours of contact on 31 March 1995, the final contact")),
  "pioneer_8": ("1996-08-22", None, sid(95, "contact reacquired via the backup transmitter on 22 August 1996; no further contact planned")),
  "pioneer_9": ("1983-05-19", None, sid(100, "NASA maintained contact until 19 May 1983; a 1987 attempt failed")),
  "helios_1": ("1986-02-10", None, sid(144, "last telemetry 10 February 1986; the transmitter shut down for lack of power")),
  "venera_11": ("1980-02-01", None, sid(170, "bus: last contact 1 February 1980")),
  "venera_12": ("1980-04-18", None, sid(172, "bus: last session 18 April 1980, after its orientation system failed")),
  "venera_13": ("1983-04-25", "at least until 25 April 1983", sid(175, "bus continued to provide data until at least 25 April 1983")),
  "venera_14": ("1983-04-09", None, sid(176, "bus returned data until 9 April 1983")),
  "venera_15": ("1985-01-05", None, sid(179, "last contact 5 January 1985")),
  "venera_16": ("1985-06-13", None, sid(180, "a recovery command meant for Vega 1 on 13 June 1985 used up Venera 16's propellant; contact lost")),
  "vega_1": ("1987-01-30", None, sid(181, "continued to transmit from heliocentric orbit until last contact on 30 January 1987")),
  "vega_2": ("1987-03-24", None, sid(182, "continued investigations until last contact on 24 March 1987")),
  "sakigake": ("1999-01-07", None, sid(185, "telemetry lost 15 November 1995; a beacon signal was received until 7 January 1999")),
  "giotto": ("1992-07-23", None, sid(185, "put in hibernation on 23 July 1992 after the Grigg-Skjellerup encounter")),
  "suisei": ("1991-02-22", None, sid(186, "hydrazine depleted by 22 February 1991; the 1998 comet encounter was cancelled, ending the mission")),
  "ulysses": ("2009-06-30", None, sid(200, "operations continued at reduced capacity until loss of contact on 30 June 2009")),
  "isee3": ("2014-09-16", None, "Wikipedia, International Cometary Explorer (https://en.wikipedia.org/wiki/International_Cometary_Explorer): ISEE-3 Reboot Project's last contact 16 September 2014; its thrusters had failed in July 2014 (Siddiqi p. 169)"),
  "deep_space_1": ("2001-12-18", None, sid(227, "ion engine finally turned off on 18 December 2001 (mission retired)")),
  "stardust": ("2011-03-24", None, sid(230, "final engine burn on 24 March 2011 used the last propellant; last transmission the same day")),
  "genesis": ("2004-12-16", None, sid(235, "after the capsule's return the bus went back to L1 and into solar orbit; contact maintained until 16 December 2004")),
  "hayabusa": ("2010-06-13T13:51Z", None, sid(239, "released its capsule on 13 June 2010 and burned up entering the atmosphere at 13:51 UT")),
  "deep_impact": ("2013-08-11", "between 11 and 14 August 2013", sid(257, "communications lost sometime between 11 and 14 August 2013; NASA abandoned contact efforts on 20 September 2013")),
  "stereo_b": ("2016-09-23", None, "Wikipedia, STEREO (https://en.wikipedia.org/wiki/STEREO): contact lost 1 October 2014, regained 21 August 2016 (Siddiqi p. 266), last contact 23 September 2016; NASA ended recovery attempts 17 October 2018"),
  "chunge2_toutatis": ("2014-07-01", "2014 (last reported contact, about 100 million km out)", sid(292, "Chinese controllers maintained contact in 2014 at 100 million km; declared to have fulfilled its mission 23 October 2016, with no word on further contact")),
}

# key -> (operatingAsOf, source)
OPERATING = {
  "new_horizons": ("2026-07-07", "NASA Science, 'NASA's New Horizons Spacecraft Wakes from Hibernation in Good Health' (https://science.nasa.gov/missions/new-horizons/nasas-new-horizons-spacecraft-wakes-from-hibernation-in-good-health/): out of a 321-day hibernation in June 2026; extended mission in the Kuiper Belt"),
  "psp": ("2026-09-04", "JHU APL, Parker Solar Probe mission page (https://parkersolarprobe.jhuapl.edu/The-Mission/index.php): perihelion 29 on 4 September 2026; further extension under NASA review"),
  "stereo_a": ("2026-11-28", "NASA Science, STEREO A & B (https://science.nasa.gov/mission/stereo/): STEREO-A remains active (checked 2026-11-28)"),
  "aditya_l1": ("2026-07-16", "ISRO, Aditya-L1 Announcement of Opportunity, third cycle (https://www.isro.gov.in/media_isro/pdf/AdityaL1_third_Cycle_AO_16072026.pdf): observations scheduled October-December 2026"),
  "hayabusa2": ("2026-07-05", "Sci.News, 'Hayabusa-2 Snaps Stunning Close-Up Images of Asteroid Torifune during Flyby' (https://www.sci.news/space/hayabusa-2-close-up-images-asteroid-torifune-14902.html): flyby of (98943) Torifune (2001 CC21) on 5 July 2026; on to 1998 KY26 in 2031"),
  "osiris_rex": ("2026-01-04", "Technology.org, 'OSIRIS-APEX spacecraft takes selfie with Earth during flyby' (https://www.technology.org/2026/01/04/osiris-apex-spacecraft-takes-selfie-with-earth-during-flyby/); University of Arizona: cruising to Apophis, arrival 2029 (https://news.arizona.edu/news/three-years-its-second-mission-nasas-osiris-apex-sets-its-sights-2029)"),
  "hera": ("2026-11-25", "Royal Observatory of Belgium, 'Hera arrival: first high-res Didymos images revealed' (https://www.astro.oma.be/en/hera-arrival-first-high-res-didymos-images-revealed/): images taken 7 November 2026, released 25 November; ESA Hera operations (https://www.esa.int/Enabling_Support/Operations/Hera_operations)"),
  "tianwen2": ("2026-07-06", "Sky & Telescope, 'Tianwen 2 Arrives at Quasi-Moon Kamoʻoalewa, Returns Images' (https://skyandtelescope.org/astronomy-news/tianwen-2-arrives-at-quasi-moon-kamo%CA%BBoalewa-returns-images/): CNSA announced on 6 July 2026 it was within 20 km; departure planned April 2027"),
  "roman": ("2026-11-13", "Space.com, Roman Space Telescope live updates (https://www.space.com/news/live/nancy-grace-roman-telescope-live-updates-nasa-begins-spacecraft-commissioning-september-2026): in commissioning on the way to L2; instruments aligned 13 November 2026"),
  "mars_odyssey": ("2026-11-25", "Technology.org, 'Perseverance and Mars Odyssey Pause Science as NASA Works on Radio and Reaction Wheel Faults' (https://www.technology.org/2026/11/25/perseverance-uhf-radio-mars-odyssey-reaction-wheel-science-paused/): in contact and out of safe mode, science paused after a second reaction wheel stopped; about 1-2 months of thruster fuel in that mode"),
}

FIELDS = ("lastContact", "lastContactApprox", "lastContactSource", "operatingAsOf", "operatingSource")

def write(key, fields):
    path = os.path.join(ROOT, "data", "flights", key + ".json")
    text = open(path, encoding="utf-8").read()
    for f in FIELDS:  # drop old copies of these top-level fields
        text = re.sub(r'\n  "%s": (?:"(?:[^"\\]|\\.)*"|null),' % f, "", text)
    lines = "".join(f'\n  "{k}": {json.dumps(v, ensure_ascii=False)},' for k, v in fields.items() if v is not None)
    text = text.replace("{", "{" + lines, 1)
    json.loads(text)
    open(path, "w", encoding="utf-8").write(text)

for k, (lc, approx, src) in ENDED.items():
    write(k, {"lastContact": lc, "lastContactApprox": approx, "lastContactSource": src})
for k, (asof, src) in OPERATING.items():
    write(k, {"operatingAsOf": asof, "operatingSource": src})
print(f"{len(ENDED)} ended, {len(OPERATING)} operating")
