"""
Survey v4 schema contract: new fields exist with safe defaults, a minimal core
profile stays valid, and the superseded v3 fields are still accepted (the demo
scripts and old tests use them; the v4 wizard simply never sends them).
"""

from fyn.schema import TravelerProfile


def _core(**over):
    base = dict(trip_duration_days=8, travel_month="August", travel_party="couple",
                budget_per_person_per_day_usd=250, travel_mode="self-drive",
                primary_interest=["wildlife"])
    base.update(over)
    return TravelerProfile(**base)


def test_minimal_core_profile_still_valid():
    p = _core()
    assert p.wildlife_species == [] and p.conservation_depth is None


def test_v4_fields_accept_values():
    p = _core(wildlife_species=["cheetah"], wildlife_freetext="caracal",
              sighting_style="earned", road_comfort="gravel_4x4", max_drive_hours="4-5",
              landscape_images=["sossusvlei", "fish_river"], light_priority="first_light",
              conservation_depth="committed", comfort_floor="hot_shower",
              star_bed="yes", diet=["vegan"], food_interest=True, drone=True,
              structure_level="all_booked", couple_dynamic="negotiation",
              solo_style="sociable", party_notes=["over_70"], africa_before="first_time",
              namibia_pull="always dreamed of dunes", region_focus="south",
              budget_acknowledged=["balloon"], vehicle_budgeted="not_yet",
              tour_style="participation_camping", tracking_on_foot="yes",
              carnivore_centres="feature", people_encounters=["himba", "roots"],
              canyon_commitment="day_walks")
    assert p.wildlife_species == ["cheetah"] and p.region_focus == "south"
    assert p.food_interest is True and p.drone is True


def test_deprecated_v3_fields_still_accepted():
    p = _core(wildlife_priority="rare_desert_adapted", photography_level="serious")
    assert p.wildlife_priority == "rare_desert_adapted"
