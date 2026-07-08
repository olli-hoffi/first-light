"""
Tests for the runner: the batch acceptance harness.

The live model is non-deterministic, so we can't assert what it *says*. But the harness LOGIC
around it — run N profiles, eval each, capture failures without crashing, summarise a scorecard —
is fully deterministic and worth testing. We inject the same `FakeBackend` trick we used for the
engine, so these tests never touch Ollama.
"""

from fyn.schema import TravelerProfile
from fyn.data_loader import Database, Entry
from fyn.runner import run_profiles, format_scorecard


# A schema-valid itinerary for a 3-day trip that should pass every eval against _db().
VALID = (
    '{"title": "T", "circuit": [{"area": "Etosha National Park", "nights": 3}], '
    '"why_this_circuit": "x", '
    '"days": [{"day": 1, "area": "Etosha National Park", "lodge": "Acacia Rest Camp (TEST)", '
    '"lodge_reason": "r", "key_activity": "a"}], '
    '"honest_caveats": ["A genuine trade-off."]}'
)

# Same, but the circuit nights (2) do NOT add up to a 3-day trip -> nights eval fails.
FLAWED_NIGHTS = VALID.replace('"nights": 3', '"nights": 2')


class FakeBackend:
    """Replays canned responses, one per call (same stand-in we used for the engine tests)."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = 0

    def generate(self, system, user, json_schema):
        reply = self.responses[self.calls]
        self.calls += 1
        return reply


def _db() -> Database:
    return Database(
        areas=[Entry(name="Etosha National Park", kind="area",
                     metadata={"primary_draw": "wildlife"}, body="...", source="t")],
        lodges=[Entry(name="Acacia Rest Camp (TEST)", kind="lodge",
                      metadata={"area": "Etosha National Park", "price_tier": "budget",
                                "access": "2WD", "operational_months": "year-round"},
                      body="...", source="t")],
        experiences=[],
    )


def _profile(days=3) -> TravelerProfile:
    return TravelerProfile(
        trip_duration_days=days, travel_month="August", travel_party="couple",
        budget_per_person_per_day_usd=300, travel_mode="self-drive",
        primary_interest=["wildlife"],
    )


def test_run_profiles_scores_each_profile():
    results = run_profiles([("A", _profile()), ("B", _profile())], _db(),
                           backend=FakeBackend([VALID, VALID]))
    assert len(results) == 2
    assert all(r.itinerary is not None for r in results)
    assert all(r.ok for r in results)


def test_run_profiles_flags_a_failing_itinerary():
    [result] = run_profiles([("A", _profile())], _db(), backend=FakeBackend([FLAWED_NIGHTS]))
    assert not result.ok
    assert result.report is not None
    assert any(c.check == "nights_sum_to_trip" for c in result.report.failures)


def test_run_profiles_captures_pipeline_error_without_crashing():
    # Both attempts return non-JSON, so recommend() raises after retrying — the harness must
    # record the error and keep going, not blow up the whole batch.
    backend = FakeBackend(["not json", "still not json"])
    [result] = run_profiles([("A", _profile())], _db(), backend=backend)
    assert result.error is not None
    assert result.itinerary is None
    assert not result.ok


def test_format_scorecard_summarizes():
    results = run_profiles([("Good Trip", _profile())], _db(), backend=FakeBackend([VALID]))
    text = format_scorecard(results)
    assert "SCORECARD" in text
    assert "1/1" in text
    assert "Good Trip" in text
