"""
The v4 form mapping (webapp/forms.py): raw POST strings in, a valid
TravelerProfile out. Pure function, so the wizard's contract is testable
without a server or a model.
"""

from fyn.schema import per_day_usd_from_trip_eur
from webapp.forms import profile_from_form


def _raw(**over):
    base = dict(
        trip_duration_days=9, travel_month="August", travel_party="couple",
        budget_total_eur=2800, travel_mode="self-drive",
        primary_interest=["wildlife", "landscape"],
    )
    base.update(over)
    return base


def test_wishlist_parses_species_and_keeps_leftovers():
    p = profile_from_form(**_raw(wildlife_wishlist="Gepard, tiger, rhino"))
    assert p.wildlife_species == ["cheetah", "rhino"]
    assert p.wildlife_freetext == "tiger"


def test_children_ages_parse_from_free_text():
    p = profile_from_form(**_raw(travel_party="family", children_ages="6, 9"))
    assert p.children_ages == [6, 9]


def test_interest_ranking_orders_interests():
    p = profile_from_form(**_raw(primary_interest=["wildlife", "landscape"],
                                 interest_priority="landscape,wildlife"))
    assert [i.value for i in p.primary_interest] == ["landscape", "wildlife"]


def test_budget_converts_to_per_day_usd():
    p = profile_from_form(**_raw(trip_duration_days=8, budget_total_eur=2500))
    assert p.budget_per_person_per_day_usd == per_day_usd_from_trip_eur(2500, 8)


def test_v4_fields_flow_through():
    p = profile_from_form(**_raw(
        road_comfort="tar_2wd", max_drive_hours="4-5", sighting_style="earned",
        landscape_images=["sossusvlei"], light_priority="first_light",
        conservation_depth="committed", diet=["vegan"], food_interest="yes",
        drone="yes", structure_level="improvise", region_focus="south",
        budget_acknowledged="balloon,rhino_tracking", couple_dynamic="negotiation",
        party_notes=["over_70"], africa_before="first_time",
        namibia_pull="the dunes photo", star_bed="yes",
    ))
    assert p.road_comfort == "tar_2wd" and p.food_interest is True and p.drone is True
    assert p.budget_acknowledged == ["balloon", "rhino_tracking"]
    assert p.namibia_pull == "the dunes photo"


def test_form_without_deprecated_v3_fields_validates():
    p = profile_from_form(**_raw())
    assert p.wildlife_priority is None and p.photography_level is None
