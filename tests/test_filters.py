"""
Tests for the hard filters, written TEST-FIRST (TDD): each test states a rule, fails
first, then we write the filter until it passes.

Unit tests build their own tiny inputs (small Entry objects) instead of loading real
files — that keeps each test fast, predictable, and focused on one rule.
"""

from fyn.schema import TravelMode, TravelerProfile
from fyn.data_loader import Entry, Database
from fyn.filters import (
    accessible_lodges,
    allowed_tiers,
    affordable_lodges,
    is_open_in_month,
    open_lodges,
    matching_accommodation,
    apply_hard_filters,
)
from fyn.schema import AccommodationStyle


def make_lodge(name, access="2WD", price_tier="mid", operational_months="year-round"):
    """A minimal lodge Entry — only the fields the filters look at."""
    return Entry(
        name=name,
        kind="lodge",
        metadata={"access": access, "price_tier": price_tier, "operational_months": operational_months},
        body="",
        source="test",
    )


# --- travel-mode filter ---------------------------------------------------

def test_self_drive_excludes_fly_in_only_lodge():
    lodges = [make_lodge("Drive-up Camp", access="2WD"), make_lodge("Remote Fly-In Camp", access="fly-in-only")]
    result = accessible_lodges(lodges, TravelMode.self_drive)
    names = [lodge.name for lodge in result]
    assert "Drive-up Camp" in names
    assert "Remote Fly-In Camp" not in names


def test_fly_in_traveler_keeps_everything():
    lodges = [make_lodge("Drive-up Camp", access="2WD"), make_lodge("Remote Fly-In Camp", access="fly-in-only")]
    result = accessible_lodges(lodges, TravelMode.fly_in)
    assert len(result) == 2


# --- budget filter --------------------------------------------------------

def test_allowed_tiers_mapping():
    assert allowed_tiers(120) == {"budget"}
    assert allowed_tiers(250) == {"budget", "mid"}
    assert allowed_tiers(600) == {"budget", "mid", "luxury"}


def test_low_budget_keeps_only_budget_tier():
    lodges = [make_lodge("Cheap", price_tier="budget"), make_lodge("Mid", price_tier="mid"), make_lodge("Posh", price_tier="luxury")]
    result = affordable_lodges(lodges, 120)
    assert [lodge.name for lodge in result] == ["Cheap"]


def test_high_budget_keeps_all_tiers():
    lodges = [make_lodge("Cheap", price_tier="budget"), make_lodge("Mid", price_tier="mid"), make_lodge("Posh", price_tier="luxury")]
    result = affordable_lodges(lodges, 600)
    assert len(result) == 3


# --- season filter --------------------------------------------------------

def test_is_open_year_round():
    assert is_open_in_month("year-round", "August") is True


def test_is_open_within_range():
    assert is_open_in_month("April–November", "August") is True
    assert is_open_in_month("April–November", "February") is False


def test_is_open_wraps_across_new_year():
    assert is_open_in_month("November–March", "January") is True
    assert is_open_in_month("November–March", "June") is False


def test_is_open_unknown_defaults_to_open():
    assert is_open_in_month("", "August") is True


# --- accommodation filter (only hard in the camping-only case) -----------

def _acc_lodge(name, *styles):
    return Entry(name=name, kind="lodge",
                 metadata={"accommodation_style": list(styles)} if styles else {},
                 body="", source="test")


def test_accommodation_no_preference_keeps_everything():
    lodges = [_acc_lodge("Lodge A", "lodge"), _acc_lodge("Camp B", "camping")]
    assert len(matching_accommodation(lodges, [])) == 2


def test_accommodation_mixed_choice_is_not_a_hard_filter():
    lodges = [_acc_lodge("Lodge A", "lodge"), _acc_lodge("Camp B", "camping")]
    chosen = [AccommodationStyle.camping, AccommodationStyle.lodge]
    assert len(matching_accommodation(lodges, chosen)) == 2


def test_camping_only_keeps_camping_and_unknown_drops_lodge_only():
    lodges = [
        _acc_lodge("Pure Camp", "camping"),
        _acc_lodge("Rest Camp", "rest-camp"),
        _acc_lodge("Posh Lodge", "lodge"),
        _acc_lodge("Mystery"),                 # no accommodation_style → kept (don't drop on unknown)
    ]
    result = matching_accommodation(lodges, [AccommodationStyle.camping])
    names = [l.name for l in result]
    assert "Pure Camp" in names and "Rest Camp" in names and "Mystery" in names
    assert "Posh Lodge" not in names


# --- all filters combined -------------------------------------------------

def test_apply_hard_filters_combines_the_rules():
    db = Database(
        areas=[],
        lodges=[
            make_lodge("Acacia", access="2WD", price_tier="budget"),
            make_lodge("Twyfel", access="4WD-recommended", price_tier="mid"),
            make_lodge("Dune Mirage", access="2WD", price_tier="luxury"),
            make_lodge("Fly Camp", access="fly-in-only", price_tier="budget"),
        ],
        experiences=[],
    )
    profile = TravelerProfile(
        trip_duration_days=7,
        travel_month="August",
        travel_party="solo",
        budget_per_person_per_day_usd=120,
        travel_mode="self-drive",
        primary_interest=["wildlife"],
    )
    result = apply_hard_filters(db, profile)
    names = [lodge.name for lodge in result.lodges]
    assert names == ["Acacia"]   # budget tier, 2WD, year-round — the only one that survives all three rules
