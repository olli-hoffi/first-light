"""
Rental-vehicle section (Survey v4, §12.5): self-drive and mix travellers get a
matched vehicle category, the two others, and the honest gotcha briefing. The
provider list is a static curated dataset, never LLM-generated.
"""

from fyn.rental import CATEGORIES, rental_section
from fyn.schema import TravelerProfile

SECOND_SPARE = ("for Kaokoland or any expedition route: second spare wheel, "
                "and check the jack works in sand")


def _profile(**over):
    base = dict(trip_duration_days=8, travel_month="August", travel_party="couple",
                budget_per_person_per_day_usd=250, travel_mode="self-drive",
                primary_interest=["wildlife"])
    base.update(over)
    return TravelerProfile(**base)


def test_guided_returns_none():
    assert rental_section(_profile(travel_mode="guided")) is None


def test_fly_in_returns_none():
    assert rental_section(_profile(travel_mode="fly-in")) is None


def test_mix_gets_a_section():
    assert rental_section(_profile(travel_mode="mix")) is not None


def test_tar_2wd_primary_is_2wd():
    out = rental_section(_profile(road_comfort="tar_2wd"))
    assert out["primary"]["key"] == "2wd"


def test_expedition_primary_is_camper_with_second_spare():
    out = rental_section(_profile(road_comfort="expedition"))
    assert out["primary"]["key"] == "4x4_camp"
    assert SECOND_SPARE in out["gotchas"]


def test_gravel_with_camping_upgrades_to_camper():
    out = rental_section(_profile(road_comfort="gravel_4x4",
                                  accommodation_style=["camping"]))
    assert out["primary"]["key"] == "4x4_camp"


def test_gravel_without_camping_is_lodge_hopper_no_second_spare():
    out = rental_section(_profile(road_comfort="gravel_4x4"))
    assert out["primary"]["key"] == "4x4"
    assert SECOND_SPARE not in out["gotchas"]


def test_unset_road_comfort_defaults_to_4x4():
    out = rental_section(_profile())
    assert out["primary"]["key"] == "4x4"


def test_unset_road_comfort_with_camping_upgrades_to_camper():
    out = rental_section(_profile(accommodation_style=["camping"]))
    assert out["primary"]["key"] == "4x4_camp"


def test_every_category_has_at_least_two_providers():
    for key, cat in CATEGORIES.items():
        assert len(cat["providers"]) >= 2, key
        for prov in cat["providers"]:
            assert prov["name"]
            assert prov["note"]


def test_others_has_two_entries_and_never_contains_primary():
    for road in ("tar_2wd", "gravel_4x4", "expedition", None):
        out = rental_section(_profile(road_comfort=road))
        others_keys = [c["key"] for c in out["others"]]
        assert len(others_keys) == 2
        assert out["primary"]["key"] not in others_keys


def test_provider_notes_have_no_trailing_full_stop():
    for cat in CATEGORIES.values():
        for prov in cat["providers"]:
            assert not prov["note"].endswith(".")


def test_non_expedition_gotcha_count_is_seven():
    out = rental_section(_profile(road_comfort="tar_2wd"))
    assert len(out["gotchas"]) == 7


def test_categories_have_expected_keys():
    assert set(CATEGORIES) == {"2wd", "4x4", "4x4_camp"}
