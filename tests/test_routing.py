"""
Tests for the geographic router: a model's zig-zag circuit becomes a sane Windhoek loop, in code.
"""

from fyn.schema import Itinerary, CircuitStop, ItineraryDay, ActivityOption
from fyn.data_loader import Database, Entry
from fyn.routing import reorder_itinerary, route_line, ZONE_LOOP_ORDER


def _area(name, zone):
    return Entry(name=name, kind="area", metadata={"zone": zone}, body="", source="t")


def _db():
    return Database(areas=[
        _area("Etosha National Park", "north"),
        _area("Swakopmund", "west"),
        _area("Zambezi Region", "caprivi"),
        _area("Namib-Naukluft", "south"),
    ], lodges=[], experiences=[])


def _jumbled():
    # The exact shape the user reported: north -> west -> caprivi -> south (-> north again-ish).
    return Itinerary(
        title="Wild zig-zag",
        circuit=[
            CircuitStop(area="Etosha National Park", nights=2),
            CircuitStop(area="Swakopmund", nights=2),
            CircuitStop(area="Zambezi Region", nights=2),
            CircuitStop(area="Namib-Naukluft", nights=2),
        ],
        why_this_circuit="x",
        days=[
            ItineraryDay(day=1, area="Etosha National Park",
                         activity_options=[ActivityOption(mood="Active", activity="game drive")]),
            ItineraryDay(day=2, area="Swakopmund"),
            ItineraryDay(day=3, area="Zambezi Region"),
            ItineraryDay(day=4, area="Namib-Naukluft"),
        ],
        honest_caveats=["c"],
    )


def test_circuit_reordered_into_loop():
    out = reorder_itinerary(_jumbled(), _db())
    areas = [s.area for s in out.circuit]
    # south -> west -> north -> caprivi, the natural loop order
    assert areas == ["Namib-Naukluft", "Swakopmund", "Etosha National Park", "Zambezi Region"]


def test_days_follow_new_order_and_renumber():
    out = reorder_itinerary(_jumbled(), _db())
    assert [d.area for d in out.days] == ["Namib-Naukluft", "Swakopmund", "Etosha National Park", "Zambezi Region"]
    assert [d.day for d in out.days] == [1, 2, 3, 4]          # renumbered sequentially
    # day content is preserved (the activity moved with its area)
    etosha_day = next(d for d in out.days if d.area == "Etosha National Park")
    assert etosha_day.activity_options[0].activity == "game drive"


def test_stable_within_zone():
    # Two west stops keep their given order (match ranking) after the zone sort.
    db = Database(areas=[_area("Swakopmund", "west"), _area("Damaraland", "west"),
                         _area("Etosha National Park", "north")], lodges=[], experiences=[])
    it = Itinerary(title="t", circuit=[
        CircuitStop(area="Etosha National Park", nights=1),
        CircuitStop(area="Swakopmund", nights=1),
        CircuitStop(area="Damaraland", nights=1),
    ], why_this_circuit="x", days=[ItineraryDay(day=1, area="Etosha National Park")],
        honest_caveats=["c"])
    areas = [s.area for s in reorder_itinerary(it, db).circuit]
    assert areas == ["Swakopmund", "Damaraland", "Etosha National Park"]  # west(in order) then north


def test_duplicate_stops_are_merged():
    # The reported bug: the model split one place into two adjacent stops.
    db = Database(areas=[_area("Kunene Region", "north"), _area("Swakopmund", "west")],
                  lodges=[], experiences=[])
    it = Itinerary(title="t", circuit=[
        CircuitStop(area="Kunene Region", nights=5, summary="first"),
        CircuitStop(area="Kunene Region", nights=4, summary="second"),
        CircuitStop(area="Swakopmund", nights=2),
    ], why_this_circuit="x", days=[ItineraryDay(day=1, area="Kunene Region")],
        honest_caveats=["c"])
    out = reorder_itinerary(it, db)
    kunene = [s for s in out.circuit if s.area == "Kunene Region"]
    assert len(kunene) == 1            # merged into one stop
    assert kunene[0].nights == 9       # nights summed, none lost
    assert kunene[0].summary == "first"


def test_route_line_anchors_windhoek():
    out = reorder_itinerary(_jumbled(), _db())
    line = route_line(out)
    assert line.startswith("Windhoek →") and line.endswith("→ Windhoek")
    assert "Etosha National Park" in line
