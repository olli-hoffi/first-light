"""
Tests for the renderer: an Itinerary -> readable markdown.

The renderer is a PURE function (data in, string out, no I/O), so we test it the easy way:
build a known Itinerary, render it, and assert the important pieces show up in the text —
the per-stop "why here", the mood-labelled activity options, and that optional empty fields
(a day with no lodge) never leak the literal word "None".
"""

from fyn.schema import Itinerary, CircuitStop, ItineraryDay, ActivityOption
from fyn.renderer import render


def _itinerary() -> Itinerary:
    return Itinerary(
        title="Desert & Wildlife Loop",
        circuit=[
            CircuitStop(area="Sossusvlei", nights=2,
                        summary="Dunes at their best while you're fresh — ideal for a photographer."),
            CircuitStop(area="Etosha National Park", nights=3),
        ],
        why_this_circuit="Dunes first while you are fresh, then the big game in the north.",
        days=[
            ItineraryDay(
                day=1, area="Sossusvlei",
                lodge="Dune Mirage Lodge (TEST)",
                lodge_reason="closest to the gate, so you make the sunrise",
                activity_options=[
                    ActivityOption(mood="Active", activity="climb Dune 45 at first light"),
                    ActivityOption(mood="Easy", activity="wander Deadvlei after the crowds thin"),
                ],
            ),
            # A deliberately sparse day: no lodge, no options.
            ItineraryDay(day=2, area="Sossusvlei"),
        ],
        experiences_to_prebook=["Sossusvlei sunrise drive"],
        honest_caveats=["August is peak season — book lodges months ahead."],
    )


def test_render_includes_title_and_every_area():
    out = render(_itinerary())
    assert "Desert & Wildlife Loop" in out
    assert "Sossusvlei" in out
    assert "Etosha National Park" in out


def test_render_shows_total_nights():
    out = render(_itinerary())
    assert "5 nights" in out          # 2 + 3, only the total line says "5 nights"


def test_render_includes_why_here_and_activity_options():
    out = render(_itinerary())
    assert "Why here:" in out
    assert "climb Dune 45 at first light" in out   # the activity
    assert "Active" in out and "Easy" in out        # the mood labels


def test_render_includes_experiences_and_caveats():
    out = render(_itinerary())
    assert "Sossusvlei sunrise drive" in out
    assert "August is peak season — book lodges months ahead." in out


def test_render_handles_days_with_missing_optional_fields():
    # Day 2 has no lodge / options. The renderer must not crash or print the literal word "None".
    out = render(_itinerary())
    assert "None" not in out
