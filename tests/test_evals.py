"""
Tests for the evals: automated quality checks over a generated Itinerary.

The schema proves an itinerary is well-FORMED. These checks prove it is well-FOUNDED:
that it keeps the promises we made the model in the system prompt. Each check is a pure
function, so we feed it a hand-built itinerary that deliberately PASSES or FAILS and assert
the verdict. These are exactly the checks that would have caught our local model's slips.
"""

from fyn.schema import (
    TravelerProfile, Itinerary, CircuitStop, ItineraryDay,
)
from fyn.data_loader import Database, Entry
from fyn.evals import (
    evaluate,
    check_nights_sum_to_trip,
    check_lodges_in_database,
    check_budget_respected,
    check_season_respected,
    check_caveat_present,
)


def _lodge(name, **meta) -> Entry:
    return Entry(name=name, kind="lodge", metadata=meta, body=f"{name} notes", source="test")


def _db() -> Database:
    return Database(
        areas=[Entry(name="Etosha National Park", kind="area",
                     metadata={"primary_draw": "wildlife"}, body="...", source="test")],
        lodges=[
            _lodge("Acacia Rest Camp (TEST)", area="Etosha National Park",
                   price_tier="budget", access="2WD", operational_months="year-round"),
            _lodge("Dune Mirage Lodge (TEST)", area="Sossusvlei",
                   price_tier="luxury", access="2WD", operational_months="year-round"),
            _lodge("Green Season Camp (TEST)", area="Zambezi",
                   price_tier="mid", access="2WD", operational_months="April–November"),
        ],
        experiences=[],
    )


def _profile(days=5, budget=600, month="August", mode="self-drive") -> TravelerProfile:
    return TravelerProfile(
        trip_duration_days=days, travel_month=month, travel_party="couple",
        budget_per_person_per_day_usd=budget, travel_mode=mode,
        primary_interest=["wildlife"],
    )


def _itin(*, circuit_nights=(5,), lodges=("Acacia Rest Camp (TEST)",),
          caveats=("A genuine trade-off you should know about.",)) -> Itinerary:
    """Flexible itinerary builder so each test can set just the part it cares about."""
    return Itinerary(
        title="Test Itinerary",
        circuit=[CircuitStop(area=f"Area {i + 1}", nights=n) for i, n in enumerate(circuit_nights)],
        why_this_circuit="reasons",
        days=[ItineraryDay(day=i + 1, area="Area 1", lodge=name) for i, name in enumerate(lodges)],
        experiences_to_prebook=[],
        honest_caveats=list(caveats),
    )


# --- nights must sum to the trip length (the slip we actually saw) -------

def test_nights_sum_passes_when_they_match():
    result = check_nights_sum_to_trip(_itin(circuit_nights=(2, 3)), _profile(days=5))
    assert result.passed


def test_nights_sum_fails_when_short():
    # 3 + 4 = 7 nights for a 9-day trip — exactly what llama3.1:8b returned.
    result = check_nights_sum_to_trip(_itin(circuit_nights=(3, 4)), _profile(days=9))
    assert not result.passed
    assert "7" in result.detail and "9" in result.detail


# --- every recommended lodge must exist in the database ------------------

def test_lodges_in_database_passes_for_real_lodge():
    result = check_lodges_in_database(_itin(lodges=("Acacia Rest Camp (TEST)",)), _db())
    assert result.passed


def test_lodges_in_database_flags_a_hallucination():
    itin = _itin(lodges=("Acacia Rest Camp (TEST)", "Imaginary Bush Camp"))
    result = check_lodges_in_database(itin, _db())
    assert not result.passed
    assert "Imaginary Bush Camp" in result.detail


# --- budget must be respected (reuses filters.allowed_tiers) -------------

def test_budget_passes_when_lodge_is_affordable():
    # $600/day allows every tier, so a luxury lodge is fine.
    result = check_budget_respected(_itin(lodges=("Dune Mirage Lodge (TEST)",)), _db(), _profile(budget=600))
    assert result.passed


def test_budget_fails_when_lodge_is_too_expensive():
    # $120/day allows only the budget tier; a luxury lodge violates it.
    result = check_budget_respected(_itin(lodges=("Dune Mirage Lodge (TEST)",)), _db(), _profile(budget=120))
    assert not result.passed
    assert "Dune Mirage Lodge (TEST)" in result.detail


# --- season must be respected (reuses filters.is_open_in_month) ----------

def test_season_passes_when_lodge_is_open():
    # Green Season Camp is open April–November, so August is fine.
    result = check_season_respected(_itin(lodges=("Green Season Camp (TEST)",)), _db(), _profile(month="August"))
    assert result.passed


def test_season_fails_when_lodge_is_closed():
    # Closed in January (only April–November).
    result = check_season_respected(_itin(lodges=("Green Season Camp (TEST)",)), _db(), _profile(month="January"))
    assert not result.passed
    assert "Green Season Camp (TEST)" in result.detail


# --- at least one substantive honest caveat ------------------------------

def test_caveat_passes_with_real_text():
    assert check_caveat_present(_itin(caveats=("Long drives between parks.",))).passed


def test_caveat_fails_on_blank_only():
    # A whitespace-only "caveat" satisfies the schema (min_length=1 list) but is not honest.
    assert not check_caveat_present(_itin(caveats=("   ",))).passed


# --- the aggregate report ------------------------------------------------

def test_evaluate_collects_failures():
    flawed = _itin(
        circuit_nights=(3, 4),                                   # 7 != 9  -> nights fail
        lodges=("Acacia Rest Camp (TEST)", "Imaginary Bush Camp"),  # -> lodges fail
    )
    report = evaluate(flawed, _db(), _profile(days=9))
    assert not report.passed
    failed_checks = {r.check for r in report.failures}
    assert "nights_sum_to_trip" in failed_checks
    assert "lodges_in_database" in failed_checks


# --- name normalisation: tolerate harmless reformatting, still catch fakes ----
# (Increment 8: the live model wrote "Acacia Rest Camp (budget)" for the real
#  "Acacia Rest Camp (TEST)" — that should pass, but "Onduli Haven" must still fail.)

def test_lodges_in_database_accepts_a_reformatted_real_name():
    itin = _itin(lodges=("Acacia Rest Camp (budget)",))   # real lodge, model reformatted the suffix
    assert check_lodges_in_database(itin, _db()).passed


def test_lodges_in_database_still_flags_a_true_hallucination():
    result = check_lodges_in_database(_itin(lodges=("Onduli Haven (budget)",)), _db())
    assert not result.passed
    assert "Onduli Haven" in result.detail


def test_budget_check_still_finds_a_lodge_despite_reformatting():
    # "Dune Mirage Lodge (luxury)" is the real luxury lodge; on a $120 budget it must STILL be
    # flagged as over budget — i.e. normalisation must not let a real violation slip through.
    result = check_budget_respected(_itin(lodges=("Dune Mirage Lodge (luxury)",)), _db(), _profile(budget=120))
    assert not result.passed
    assert "Dune Mirage Lodge" in result.detail
