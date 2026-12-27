"""Which stretches of a flight the app draws as planned (build_v2_data.planned_spans): made-up fixes, one per case.

    tools/.venv/bin/python tools/check_planned_spans.py
"""
import sys

from build_v2_data import planned_spans

DAY = "2020-01-{:02d}T00:00:00Z".format
COLS = ["id", "t", "source", "kind"]


def flight(kinds, through=None, legs=None, estimate=()):
    """Fixes f1, f2, ... on 1, 11, 21 January 2020, a leg between each two."""
    days = [1 + 10 * i for i in range(len(kinds))]
    fixes = [[f"f{i + 1}", DAY(d), "s", k] for i, (d, k) in enumerate(zip(days, kinds))]
    legs = legs or [{"fromBody": {"fix": a[0]}, "toBody": {"fix": b[0]}, "departDate": a[1], "arrivalDate": b[1],
                     **({"estimate": True} if i in estimate else {})} for i, (a, b) in enumerate(zip(fixes, fixes[1:]))]
    return {"fixColumns": COLS, "fixes": fixes, "sources": [{"id": "s", "fitThrough": through}], "legs": legs}


T, P = "tracked", "predicted"
CASES = [
    ("tracked all the way: none", flight([T, T, T]), []),
    ("planned legs that meet are one span", flight([T, P, P]), [[DAY(1), DAY(21)]]),
    ("tracking stops inside a leg: planned from the end of that day", flight([T, P, P], "2020-01-04"), [[DAY(5), DAY(21)]]),
    ("tracking reaches the first planned fix: planned from there", flight([T, P, P], "2020-01-10"), [[DAY(11), DAY(21)]]),
    ("a plan although tracking comes later: the whole leg", flight([T, P, T], "2020-01-30"), [[DAY(1), DAY(11)]]),
    ("a calculated leg isn't a planned one", flight([T, P, P], None, None, (1,)), [[DAY(1), DAY(11)]]),
    ("a last leg to a body, from a planned fix", flight([P], None, [{"fromBody": {"fix": "f1"}, "toBody": "Mars",
     "departDate": DAY(1), "arrivalDate": DAY(9)}]), [[DAY(1), DAY(9)]]),
    ("no fixes: none", {"legs": [{"fromBody": "Earth", "toBody": "Mars", "departDate": DAY(1), "arrivalDate": DAY(9)}]}, []),
]


def main():
    bad = 0
    for name, raw, want in CASES:
        got = planned_spans(raw)
        bad += got != want
        print(f"{'ok  ' if got == want else 'FAIL'} {name}" + ("" if got == want else f": {got}, expected {want}"))
    print(f"{bad} failed" if bad else "all passed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
