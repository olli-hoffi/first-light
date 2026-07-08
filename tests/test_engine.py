"""
Tests for the prompt builder and the engine's orchestration.

We can't unit-test what a real LLM *says* (it's non-deterministic), but we CAN test everything
around it deterministically by injecting a FAKE backend — which is exactly why the swappable
backend design is worth having. The fake returns canned text, so we can prove that:
  - a valid reply becomes an Itinerary, and
  - a bad-then-good reply triggers exactly one retry.
"""

from fyn.schema import TravelerProfile, Itinerary
from fyn.data_loader import Database, Entry
from fyn.prompt_builder import build_prompt
from fyn.engine import recommend


# A minimal, schema-valid Itinerary as JSON text (what a well-behaved model would return).
VALID_ITINERARY_JSON = (
    '{"title": "Test Trip", '
    '"circuit": [{"area": "Etosha National Park", "nights": 3}], '
    '"why_this_circuit": "Because the test says so.", '
    '"days": [{"day": 1, "area": "Etosha National Park", "lodge": "Acacia Rest Camp (TEST)", '
    '"lodge_reason": "cheap and central", "key_activity": "waterhole"}], '
    '"experiences_to_prebook": ["Okaukuejo Night Waterhole"], '
    '"honest_caveats": ["This is only a test itinerary."]}'
)


def _entry(name, kind, **meta):
    return Entry(name=name, kind=kind, metadata=meta, body=f"{name} notes", source="test")


def _db():
    return Database(
        areas=[_entry("Etosha National Park", "area", primary_draw="wildlife", best_season="May–October")],
        lodges=[_entry("Acacia Rest Camp (TEST)", "lodge", area="Etosha National Park",
                       price_tier="budget", access="2WD", operational_months="year-round")],
        experiences=[_entry("Okaukuejo Night Waterhole", "experience", area="Etosha National Park")],
    )


def _profile():
    return TravelerProfile(
        trip_duration_days=5, travel_month="August", travel_party="couple",
        budget_per_person_per_day_usd=300, travel_mode="self-drive",
        primary_interest=["wildlife"],
    )


class FakeBackend:
    """A stand-in LLM that just replays canned responses, one per call."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = 0

    def generate(self, system, user, json_schema):
        reply = self.responses[self.calls]
        self.calls += 1
        return reply


def test_build_prompt_includes_profile_and_lodges():
    system, user = build_prompt(_profile(), _db())
    assert "TRAVELER PROFILE" in user
    assert "Acacia Rest Camp (TEST)" in user      # the available lodge is in the prompt
    assert "field guide" in system.lower()        # the role is set in the system prompt


def test_recommend_returns_itinerary_with_valid_backend():
    itinerary = recommend(_profile(), _db(), backend=FakeBackend([VALID_ITINERARY_JSON]))
    assert isinstance(itinerary, Itinerary)
    assert itinerary.title == "Test Trip"
    assert itinerary.honest_caveats                # the honesty rule held


def test_recommend_retries_once_then_succeeds():
    backend = FakeBackend(["this is not valid json", VALID_ITINERARY_JSON])
    itinerary = recommend(_profile(), _db(), backend=backend)
    assert isinstance(itinerary, Itinerary)
    assert backend.calls == 2                      # it retried exactly once
