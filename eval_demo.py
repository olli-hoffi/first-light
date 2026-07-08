"""
A deterministic, offline demo of Increment 6: the evals and the renderer.

No Ollama, no API key, no randomness. We hand the checker two itineraries we built ourselves:
  1. a FLAWED one that mirrors the real slips our local model made
     (7 nights for a 9-day trip, plus an invented lodge), and
  2. a CLEAN one that respects every rule.
You see the checks catch the bad one and pass the good one — then the clean itinerary rendered
the way a traveler would read it.

    python eval_demo.py     # run from inside the engine/ folder
"""

from pathlib import Path

from fyn.schema import (
    TravelerProfile, TravelParty, TravelMode, Interest,
    Itinerary, CircuitStop, ItineraryDay,
)
from fyn.data_loader import load_database
from fyn.filters import is_open_in_month
from fyn.evals import evaluate, format_report
from fyn.renderer import render

FIX = Path(__file__).resolve().parent / "tests" / "fixtures"
db = load_database(lodges_dir=FIX / "lodges", experiences_dir=FIX / "experiences")

# For the CLEAN itinerary, reference a lodge that is genuinely in the DB AND open in August,
# so the season/lodge checks pass for the right reason (not by luck of fixture ordering).
open_in_august = [l for l in db.lodges if is_open_in_month(l.metadata.get("operational_months", ""), "August")]
real_lodge = (open_in_august or db.lodges)[0].name if db.lodges else "Unknown Lodge"

profile = TravelerProfile(
    trip_duration_days=9,
    travel_month="August",
    travel_party=TravelParty.couple,
    budget_per_person_per_day_usd=600,
    travel_mode=TravelMode.self_drive,
    primary_interest=[Interest.wildlife, Interest.landscape],
    photography_level="enthusiast",
)

print("Lodges in the (fixture) database:", [l.name for l in db.lodges])
print(f"Profile: {profile.trip_duration_days}-day {profile.travel_party.value} trip in {profile.travel_month}, "
      f"${profile.budget_per_person_per_day_usd}/day, {profile.travel_mode.value}\n")

# --- 1) a FLAWED itinerary, mirroring the real local-model slips ---------
flawed = Itinerary(
    title="Northern Loop (flawed sample)",
    circuit=[CircuitStop(area="Etosha", nights=3), CircuitStop(area="Damaraland", nights=4)],  # 7 != 9
    why_this_circuit="A quick sample with deliberate mistakes, to show the evals working.",
    days=[
        ItineraryDay(day=1, area="Etosha", lodge=real_lodge, key_activity="afternoon at the waterhole"),
        ItineraryDay(day=2, area="Damaraland", lodge="Imaginary Bush Camp", key_activity="tracking desert elephant"),
    ],
    honest_caveats=["This is a deliberately flawed sample."],
)

print("=== FLAWED itinerary — the evals should catch the problems ===")
print(format_report(evaluate(flawed, db, profile)))
print()

# --- 2) a CLEAN itinerary that respects every rule -----------------------
clean = Itinerary(
    title="Namib & Etosha in Nine Days",
    circuit=[CircuitStop(area="Sossusvlei", nights=4),
             CircuitStop(area="Etosha National Park", nights=5)],  # 9 == 9
    why_this_circuit="Dunes first while the light is best, then five unhurried nights in Etosha.",
    days=[ItineraryDay(day=d, area="Etosha National Park", lodge=real_lodge,
                       key_activity="early and late game drives") for d in range(1, 10)],
    experiences_to_prebook=["Okaukuejo night waterhole"],
    honest_caveats=[
        "August is peak season — book lodges months ahead.",
        "Long self-drive days link the two regions; this is not a slow trip.",
    ],
)

print("=== CLEAN itinerary — the evals should all pass ===")
print(format_report(evaluate(clean, db, profile)))
print()

print("=== CLEAN itinerary, rendered for the traveler ===")
print(render(clean))
