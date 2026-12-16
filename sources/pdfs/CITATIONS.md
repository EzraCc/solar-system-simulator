# PDFs used in our work

Local copies of the PDFs this project reads and cites. The PDFs are
git-ignored (only this file is tracked): they are other people's work,
kept here so we can re-read them without fetching again. Credit for
anything that reaches the app or data is in `docs/CREDITS.md`.

Add a row when you save a new PDF here (tools: `source_store.pdf_path()`).
"Accessed" is the date the copy was downloaded.

| File | Citation | Source URL | Accessed | Used for |
|---|---|---|---|---|
| `196C.pdf` | W. M. Folkner, J. G. Williams, D. H. Boggs, R. S. Park & P. Kuchynka, "The Planetary and Lunar Ephemerides DE430 and DE431", *IPN Progress Report* 42-196 (2014) | https://ipnpr.jpl.nasa.gov/progress_report/42-196/196C.pdf | 2026-12-16 | n-body engine 0.12.0: EIH relativity (eq. 27), Earth tides on the Moon (eq. 31-32), lunar figure |
| `beyond-earth.pdf` | A. A. Siddiqi, *Beyond Earth: A Chronicle of Deep Space Exploration, 1958–2016*, NASA SP-2018-4041 (2018) | https://www.nasa.gov/sites/default/files/atoms/files/beyond-earth-tagged.pdf | 2026-11-27 | Launch dates and mission events cross-check (`tools/check_siddiqi.py`, `tools/build_mission_list.py`) |
| `IBEX-Data-Release-9_Schwadron-Data.pdf` | IBEX Data Release 9 (Schwadron et al.), NASA SPDF | https://spdf.gsfc.nasa.gov/pub/data/ibex/release9/Schwadron-Data/IBEX-Data-Release-9_Schwadron-Data.pdf | 2026-12-16 | Interstellar helium flow direction (heliosphere nose) |
| `AdityaL1_third_Cycle_AO_16072026.pdf` | ISRO, Aditya-L1 Announcement of Opportunity, third cycle (2026-07-16) | https://www.isro.gov.in/media_isro/pdf/AdityaL1_third_Cycle_AO_16072026.pdf | 2026-12-16 | Aditya-L1 mission status (`tools/mission_status_data.py`) |
| `Gazette_Notification_OGDL.pdf` | Government of India, Government Open Data License – India (GODL-India), Gazette notification | https://data.gov.in/sites/default/files/Gazette_Notification_OGDL.pdf | 2026-12-16 | Licence terms for ISRO images (`docs/CREDITS.md`) |

Cited but not stored here: T. D. Moyer, *Formulation for Observed and
Computed Values of Deep Space Network Data Types for Navigation*, JPL
Monograph 2 (2003), eq. 4-61 (EIH equations, engine 0.12.0).
