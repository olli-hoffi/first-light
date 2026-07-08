"""
Survey v4: the traveller's structural answers (region focus, drive caps, road
comfort, pace, the animal wish list) must reach the model as explicit HARD
constraints, not just sit in the profile JSON.
"""

from fyn.schema import TravelerProfile
from fyn.data_loader import Database, Entry
from fyn.prompt_builder import build_prompt, profile_constraints


def _profile(**over) -> TravelerProfile:
    base = dict(trip_duration_days=8, travel_month="August", travel_party="couple",
                budget_per_person_per_day_usd=250, travel_mode="self-drive",
                primary_interest=["wildlife"])
    base.update(over)
    return TravelerProfile(**base)


def _tiny_db() -> Database:
    area = Entry(name="Etosha National Park", kind="area",
                 metadata={"primary_draw": "wildlife", "zone": "north"},
                 body="Waterholes.", source="t")
    lodge = Entry(name="Okaukuejo", kind="lodge",
                  metadata={"area": "Etosha National Park", "price_tier": "mid"},
                  body="Floodlit waterhole.", source="t")
    return Database(areas=[area], lodges=[lodge], experiences=[])


def test_prompt_carries_v4_constraints():
    p = _profile(region_focus="south", max_drive_hours="3",
                 pace_preference="base-and-explore", road_comfort="tar_2wd",
                 wildlife_freetext="caracal", wildlife_species=["cheetah"])
    _system, user = build_prompt(p, _tiny_db())
    assert "HARD CONSTRAINTS" in user
    assert "south of Windhoek" in user
    assert "3 hours" in user
    assert "2WD" in user
    assert "caracal" in user
    assert "cheetah" in user


def test_no_constraints_section_when_profile_sets_none():
    _system, user = build_prompt(_profile(), _tiny_db())
    assert "HARD CONSTRAINTS" not in user


def test_constraint_list_is_pure_and_specific():
    lines = profile_constraints(_profile(region_focus="north", max_drive_hours="4-5"))
    assert any("north of Windhoek" in l for l in lines)
    assert any("5 hours" in l for l in lines)
    assert len(lines) == 2
