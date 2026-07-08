"""
warm_legs.py — pre-fill the driving-leg cache (fyn/legs) for the common routes,
so the shipped report shows real road distances instantly and offline.

Run occasionally (it's a one-off / maintenance tool, not request-time code):

    ~/.venvs/find-your-namibia/bin/python scripts/warm_legs.py

It warms Windhoek <-> each headline destination, plus consecutive pairs along
the canonical Windhoek loop. Everything else fills in organically the first time
a traveller's plan needs it. Be a good citizen of the public OSRM demo server:
we pause briefly between calls.
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fyn.data_loader import load_database  # noqa: E402
from fyn.geo import parse_coordinates  # noqa: E402
from fyn.legs import get_leg  # noqa: E402

WINDHOEK = (-22.5694, 17.0836)

# Headline destinations, in canonical Windhoek-loop order (south -> west -> north -> east).
HEADLINES = [
    "Sossusvlei", "Fish River Canyon", "Lüderitz", "Swakopmund", "Walvis Bay Lagoon & Salt Works",
    "Spitzkoppe", "Damaraland", "Skeleton Coast National Park", "Etosha National Park",
    "Caprivi Strip", "Waterberg Plateau Park", "Okonjima Nature Reserve",
]


def main():
    areas = {a.name: a for a in load_database().areas}
    places = []
    for name in HEADLINES:
        entry = areas.get(name)
        coords = parse_coordinates(entry.metadata.get("coordinates")) if entry else None
        if coords:
            places.append((name, coords))
        else:
            print(f"  skip (no coords): {name}")

    # Windhoek <-> each, then consecutive loop pairs.
    pairs = [(("Windhoek", WINDHOEK), p) for p in places]
    pairs += [(places[i], places[i + 1]) for i in range(len(places) - 1)]

    for (na, a), (nb, b) in pairs:
        leg = get_leg(a, b)
        print(f"  {na:32} -> {nb:32} {leg['km']:>6} km  [{leg['source']}]")
        time.sleep(0.4)  # gentle on the public OSRM demo server

    print(f"\ndone — warmed {len(pairs)} legs")


if __name__ == "__main__":
    main()
