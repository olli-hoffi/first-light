"""
routing — make the circuit geographically sane, in code.

The LLM is good at *what* fits a traveller and at writing the prose; it is unreliable at *where
things are* (a local 8B model will happily route Etosha -> coast -> Caprivi -> Namib -> Etosha,
which is ~3000 km of zig-zag). Geography is a FACT, not a judgement, so we fix the ORDER here,
deterministically, after the model has chosen the places.

How: every vault area carries a `zone` (central/south/west/north/caprivi/east). A normal Namibia
self-drive trip is a loop out of Windhoek, and the zones fall on that loop in a natural order:

    Windhoek (central) -> south (Sossusvlei/Fish River) -> west (coast, Damaraland)
        -> north (Etosha) -> caprivi (Zambezi, far NE) -> east (Waterberg) -> back to Windhoek

So we sort the chosen stops by their zone's position on that loop. The sort is STABLE, so within a
zone the model's own order (its match ranking) is preserved. Days are then regrouped to follow the
new stop order and renumbered 1..N. We never invent or drop a stop; we only reorder.
"""

from fyn.schema import Itinerary, ItineraryDay, CircuitStop
from fyn.data_loader import Database


# Position of each zone on the canonical Windhoek loop. Lower = earlier in the trip.
ZONE_LOOP_ORDER = {
    "central": 0,   # Windhoek hub (start / end)
    "south": 1,     # Sossusvlei, NamibRand, Fish River, Kalahari, Lüderitz
    "west": 2,      # Swakopmund / Walvis Bay coast, Damaraland, Erongo, Skeleton Coast
    "north": 3,     # Etosha, Kaokoland / Kunene
    "caprivi": 4,   # Zambezi region, far north-east (long-trip extension)
    "east": 5,      # Waterberg and the eastern Kalahari, usually on the way back
}
# An area whose zone we don't recognise sits mid-loop, so it never gets flung to an extreme end.
_DEFAULT_POS = 3.5


def _zone_pos(area_name: str, area_index: dict) -> float:
    entry = area_index.get((area_name or "").strip().lower())
    zone = str(entry.metadata.get("zone") or "").strip().lower() if entry else ""
    return ZONE_LOOP_ORDER.get(zone, _DEFAULT_POS)


def reorder_itinerary(itinerary: Itinerary, db: Database) -> Itinerary:
    """Return a copy of the itinerary with its circuit (and day-by-day) reordered along the
    Namibia loop. Stable within a zone, so the model's ranking inside a region is kept."""
    area_index = {a.name.strip().lower(): a for a in db.areas}

    # Stable sort the circuit by zone position.
    new_circuit = sorted(itinerary.circuit, key=lambda s: _zone_pos(s.area, area_index))

    # Merge stops for the SAME area into one (the model sometimes splits a single
    # place into two adjacent stops, e.g. "Kunene Region" 5n then 4n). After the
    # stable zone sort, same-area stops are adjacent, so we fold each into the
    # previous one and sum the nights. We never lose nights; we only de-duplicate.
    merged: list[CircuitStop] = []
    for stop in new_circuit:
        if merged and merged[-1].area.strip().lower() == stop.area.strip().lower():
            prev = merged[-1]
            merged[-1] = prev.model_copy(update={
                "nights": prev.nights + stop.nights,
                "summary": prev.summary or stop.summary,
            })
        else:
            merged.append(stop)
    new_circuit = merged
    order = [s.area for s in new_circuit]

    # Regroup the days to follow the new stop order (days for an area stay together, in their
    # original internal order); days whose area isn't in the circuit fall to the end.
    def day_key(day: ItineraryDay):
        try:
            return order.index(day.area)
        except ValueError:
            return len(order)
    new_days_sorted = sorted(itinerary.days, key=day_key)
    new_days = [
        ItineraryDay(day=i + 1, area=d.area, lodge=d.lodge,
                     lodge_reason=d.lodge_reason, activity_options=d.activity_options)
        for i, d in enumerate(new_days_sorted)
    ]

    return itinerary.model_copy(update={"circuit": new_circuit, "days": new_days})


def route_line(itinerary: Itinerary, arrival_city: str = "Windhoek") -> str:
    """A plain 'Windhoek → A → B → Windhoek' string for the (already ordered) circuit, so the
    displayed route is always the source of truth even if the model's prose drifted. The anchor is
    the arrival/departure city (Windhoek by default, or Walvis Bay if they fly into the coast)."""
    stops = [s.area for s in itinerary.circuit]
    if not stops:
        return ""
    anchor = (arrival_city or "Windhoek").strip() or "Windhoek"
    parts = stops[:]
    if anchor.lower() not in stops[0].lower():
        parts = [anchor] + parts
    if anchor.lower() not in stops[-1].lower():
        parts = parts + [anchor]
    return " → ".join(parts)
