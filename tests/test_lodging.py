"""
Tests for the lodging safety net: every night gets a real bed, the model's valid
picks are kept, area matching is geographic (not 'connects well with'), and an
honest note appears when nothing in the database fits.
"""

from fyn.schema import Itinerary, CircuitStop, ItineraryDay, TravelerProfile
from fyn.data_loader import Database, Entry
from fyn.lodging import assign_lodges


def _lodge(name, area, tier="mid", **extra):
    md = {"name": name, "type": "lodge", "area": area, "price_tier": tier,
          "operational_months": "year-round"}
    md.update(extra)
    return Entry(name=name, kind="lodge", metadata=md, body="", source="t")


def _profile():
    return TravelerProfile(trip_duration_days=4, travel_month="August", travel_party="couple",
                           budget_per_person_per_day_usd=300, travel_mode="self-drive",
                           primary_interest=["wildlife"])


def _db():
    lodges = [
        _lodge("Dolomite Camp", "Western Etosha National Park"),
        _lodge("Grootberg Lodge", "Damaraland / Etendeka Plateau"),
        # An Erongo lodge that *connects well with* Etosha — must NOT match an Etosha stop.
        _lodge("Ai-Aiba Lodge", "Erongo Mountains", connects_well_with="Etosha, Swakopmund"),
    ]
    return Database(areas=[], lodges=lodges, experiences=[])


def _itin(*areas_lodges):
    days = [ItineraryDay(day=i + 1, area=a, lodge=l) for i, (a, l) in enumerate(areas_lodges)]
    circuit = [CircuitStop(area=a, nights=1) for a, _ in areas_lodges]
    return Itinerary(title="t", circuit=circuit, why_this_circuit="x", days=days,
                     honest_caveats=["c"])


def test_fills_missing_lodge_with_in_area_match():
    db = _db()
    out = assign_lodges(_itin(("Etosha National Park", None)), db, db, _profile())
    assert out.days[0].lodge == "Dolomite Camp"           # matched by the 'Etosha' token
    assert out.days[0].lodge_reason                          # a reason was written


def test_does_not_match_via_connects_well_with():
    db = _db()
    out = assign_lodges(_itin(("Etosha National Park", None)), db, db, _profile())
    assert out.days[0].lodge != "Ai-Aiba Lodge"            # Erongo lodge, only *connects* to Etosha


def test_keeps_a_valid_model_pick():
    db = _db()
    out = assign_lodges(_itin(("Damaraland", "Grootberg Lodge")), db, db, _profile())
    assert out.days[0].lodge == "Grootberg Lodge"


def test_honest_note_when_no_lodge_fits_area():
    db = _db()
    out = assign_lodges(_itin(("Sossusvlei", None)), db, db, _profile())
    assert out.days[0].lodge is None
    assert "directly" in (out.days[0].lodge_reason or "")   # honest fallback, no invented lodge


def test_one_lodge_per_stop_across_its_nights():
    db = _db()
    it = _itin(("Etosha National Park", None), ("Etosha National Park", None))
    out = assign_lodges(it, db, db, _profile())
    assert out.days[0].lodge == out.days[1].lodge == "Dolomite Camp"


# --- v4: lodge assignment finally reads the traveller's preferences ----------

def _profile_v4(**over):
    base = dict(trip_duration_days=4, travel_month="August", travel_party="couple",
                budget_per_person_per_day_usd=300, travel_mode="self-drive",
                primary_interest=["wildlife"])
    base.update(over)
    return TravelerProfile(**base)


def _pick(db, profile, area="Etosha National Park"):
    out = assign_lodges(_itin((area, None)), db, db, profile)
    return out.days[0].lodge


def test_accommodation_preference_breaks_ties():
    db = Database(areas=[], experiences=[], lodges=[
        _lodge("Etosha Lodge House", "Etosha National Park", accommodation_style=["lodge"]),
        _lodge("Etosha Rest Camp", "Etosha National Park", accommodation_style=["camping"]),
    ])
    assert _pick(db, _profile_v4(accommodation_style=["camping"])) == "Etosha Rest Camp"
    assert _pick(db, _profile_v4(accommodation_style=["lodge"])) == "Etosha Lodge House"


def test_comfort_first_prefers_the_upper_tier():
    db = Database(areas=[], experiences=[], lodges=[
        _lodge("Etosha Mid Camp", "Etosha National Park", tier="mid"),
        _lodge("Etosha Luxury Villas", "Etosha National Park", tier="luxury"),
    ])
    assert _pick(db, _profile_v4(comfort_floor="comfort_first")) == "Etosha Luxury Villas"


def test_star_bed_wish_prefers_sleepout_lodges():
    db = Database(areas=[], experiences=[], lodges=[
        _lodge("Etosha Plain Lodge", "Etosha National Park"),
        _lodge("Etosha Sky Camp", "Etosha National Park", good_for=["stargazer"],
               unique_character="An open-air star bed above the waterhole."),
    ])
    assert _pick(db, _profile_v4(star_bed="yes")) == "Etosha Sky Camp"


def test_young_children_penalize_min_age_lodges():
    db = Database(areas=[], experiences=[], lodges=[
        _lodge("Etosha Adults Hideaway", "Etosha National Park", family_min_age=12),
        _lodge("Etosha Family Camp", "Etosha National Park", family_min_age=0),
    ])
    assert _pick(db, _profile_v4(children_ages=[5])) == "Etosha Family Camp"


def test_first_light_prefers_inside_gate_options():
    db = Database(areas=[], experiences=[], lodges=[
        _lodge("Sossus Outside Lodge", "Sossusvlei"),
        _lodge("Sesriem Inside Camp", "Sossusvlei",
               unique_character="Inside the park gate: at the dunes before everyone else."),
    ])
    assert _pick(db, _profile_v4(light_priority="first_light"),
                 area="Sossusvlei") == "Sesriem Inside Camp"
