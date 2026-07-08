"""
Tests for fyn.costs — "the budget, real" (Survey-v4-Redesign §12.11).

Every expected number is computed by hand in the test (not by importing the
module's own helpers), so the test is an independent check on the arithmetic:
per-stop bed ranges from the vault (USD per person per night, converted to EUR),
fuel from real route km, acknowledged one-offs, totalled against the budget.
"""

from fyn.schema import TravelerProfile, EUR_TO_USD
from fyn import costs


# A minimal profile per the brief: a self-drive couple who kept the balloon.
def _profile(**over):
    base = dict(
        trip_duration_days=8,
        travel_month="August",
        travel_party="couple",
        budget_per_person_per_day_usd=250,
        travel_mode="self-drive",
        primary_interest=["wildlife"],
        budget_acknowledged=["balloon"],
    )
    base.update(over)
    return TravelerProfile(**base)


# Two real stops with vault bed ranges (USD pp/night) + one with no figure.
STOPS = [
    {"area": "Sossusvlei", "nights": 3, "range": {"from": 40, "to": 120}},
    {"area": "Swakopmund", "nights": 2, "range": {"from": 80, "to": 200}},
]


def test_headline_table_exact_math():
    """Self-drive couple, 1500 km, balloon acknowledged, budget €2500."""
    result = costs.budget_table(STOPS, total_km=1500, profile=_profile(), budget_total_eur=2500)

    # Rows: EUR per night = USD / EUR_TO_USD; multiply by nights; round once.
    # Stop 1: 3 * 40/1.08 = 111.11 -> 111 ; 3 * 120/1.08 = 333.33 -> 333
    # Stop 2: 2 * 80/1.08 = 148.15 -> 148 ; 2 * 200/1.08 = 370.37 -> 370
    assert result["rows"] == [
        {"area": "Sossusvlei", "nights": 3, "stay_from": 111, "stay_to": 333},
        {"area": "Swakopmund", "nights": 2, "stay_from": 148, "stay_to": 370},
    ]

    # Fuel (couple shares one vehicle): 1500 * 11.0/100 * 1.60 / 2 = 132.0 -> 132
    assert result["fuel_eur"] == 132

    # One-off: balloon = 420 EUR.
    assert result["one_offs"] == [{"key": "balloon", "eur": 420}]

    # Totals = stays (known ranges) + fuel + one-offs.
    # from: 111 + 148 + 132 + 420 = 811 ; to: 333 + 370 + 132 + 420 = 1255
    assert result["total_from"] == 811
    assert result["total_to"] == 1255

    # Both stops had a range, so nothing is unknown.
    assert result["unknown_stays"] == 0

    assert result["budget_eur"] == 2500
    # total_to (1255) <= budget (2500) -> within.
    assert result["verdict"] == "within"


def test_conversion_matches_constant():
    """Guard the conversion direction: EUR is cheaper-numbered than USD here."""
    result = costs.budget_table(STOPS, total_km=0, profile=_profile(), budget_total_eur=None)
    row = result["rows"][0]
    assert row["stay_from"] == round(3 * 40 / EUR_TO_USD) == 111


def test_solo_pays_full_fuel():
    """A solo traveller carries the whole tank (no PARTY_SHARES_FUEL split)."""
    p = _profile(travel_party="solo")
    result = costs.budget_table(STOPS, total_km=1500, profile=p, budget_total_eur=None)
    # 1500 * 11.0/100 * 1.60 / 1 = 264.0 -> 264
    assert result["fuel_eur"] == 264


def test_guided_has_no_fuel():
    """Guided travellers don't pay fuel — it's in the tour price, so fuel_eur is None."""
    p = _profile(travel_mode="guided")
    result = costs.budget_table(STOPS, total_km=1500, profile=p, budget_total_eur=5000)
    assert result["fuel_eur"] is None
    # Totals then exclude fuel: from 259, to 703 (+ balloon 420) = 679 / 1123.
    assert result["total_from"] == 259 + 420
    assert result["total_to"] == 703 + 420


def test_mix_mode_pays_fuel():
    """'mix' is part self-drive, so it carries a fuel estimate too."""
    p = _profile(travel_mode="mix")
    result = costs.budget_table(STOPS, total_km=1500, profile=p, budget_total_eur=None)
    assert result["fuel_eur"] == 132  # couple split


def test_fly_in_has_no_fuel():
    p = _profile(travel_mode="fly-in")
    result = costs.budget_table(STOPS, total_km=1500, profile=p, budget_total_eur=None)
    assert result["fuel_eur"] is None


def test_unknown_range_counted_and_excluded():
    """A stop with range None is shown (null cells) and counted, but never added to totals."""
    stops = STOPS + [{"area": "Kaokoveld", "nights": 2, "range": None}]
    p = _profile(budget_acknowledged=[])  # no one-offs, keep totals to stays + fuel
    result = costs.budget_table(stops, total_km=1500, profile=p, budget_total_eur=None)

    # The unknown stop appears as a row with null money cells.
    assert result["rows"][-1] == {
        "area": "Kaokoveld", "nights": 2, "stay_from": None, "stay_to": None,
    }
    assert result["unknown_stays"] == 1

    # Totals = only the two known stays + fuel (the unknown stop adds nothing).
    assert result["total_from"] == 259 + 132
    assert result["total_to"] == 703 + 132


def test_unknown_keys_skipped():
    """A budget_acknowledged key with no listed price is silently dropped."""
    p = _profile(budget_acknowledged=["balloon", "not_a_real_one_off"])
    result = costs.budget_table(STOPS, total_km=0, profile=p, budget_total_eur=None)
    assert result["one_offs"] == [{"key": "balloon", "eur": 420}]


def test_multiple_known_one_offs():
    p = _profile(budget_acknowledged=["balloon", "rhino_tracking"])
    result = costs.budget_table(STOPS, total_km=0, profile=p, budget_total_eur=None)
    assert result["one_offs"] == [
        {"key": "balloon", "eur": 420},
        {"key": "rhino_tracking", "eur": 180},
    ]


def test_verdict_none_budget_is_unknown():
    result = costs.budget_table(STOPS, total_km=1500, profile=_profile(), budget_total_eur=None)
    assert result["budget_eur"] is None
    assert result["verdict"] == "unknown"


def test_verdict_over():
    """budget below the cheapest plausible total -> over."""
    # total_from = 811 (couple, balloon). A budget below that is 'over'.
    result = costs.budget_table(STOPS, total_km=1500, profile=_profile(), budget_total_eur=500)
    assert result["total_from"] == 811
    assert result["verdict"] == "over"


def test_verdict_tight():
    """total_from <= budget < total_to -> tight (the range straddles the budget)."""
    # total_from 811, total_to 1255. A budget of 1000 sits inside.
    result = costs.budget_table(STOPS, total_km=1500, profile=_profile(), budget_total_eur=1000)
    assert result["verdict"] == "tight"


def test_verdict_boundary_equal_to_top_is_within():
    """Exactly-equal budget is 'within' (total_to <= budget)."""
    # total_to = 1255. Budget exactly 1255 -> within.
    result = costs.budget_table(STOPS, total_km=1500, profile=_profile(), budget_total_eur=1255)
    assert result["total_to"] == 1255
    assert result["verdict"] == "within"


def test_verdict_boundary_equal_to_floor_is_tight():
    """Budget exactly == total_from (but < total_to) is 'tight', not 'over'."""
    # total_from = 811. Budget exactly 811, total_to 1255 -> tight.
    result = costs.budget_table(STOPS, total_km=1500, profile=_profile(), budget_total_eur=811)
    assert result["total_from"] == 811
    assert result["verdict"] == "tight"


def test_verdict_just_below_floor_is_over():
    """One euro under the floor is 'over'."""
    result = costs.budget_table(STOPS, total_km=1500, profile=_profile(), budget_total_eur=810)
    assert result["verdict"] == "over"


def test_empty_stops():
    """No stops, no one-offs, guided -> all-zero totals, no crash."""
    p = _profile(travel_mode="guided", budget_acknowledged=[])
    result = costs.budget_table([], total_km=0, profile=p, budget_total_eur=1000)
    assert result["rows"] == []
    assert result["fuel_eur"] is None
    assert result["total_from"] == 0
    assert result["total_to"] == 0
    assert result["unknown_stays"] == 0
    assert result["verdict"] == "within"  # 0 <= 1000
