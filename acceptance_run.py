"""
Increment 7 — the acceptance run (the prototype's "definition of done").

Runs three genuinely different travelers through the FULL pipeline against the LOCAL Ollama model,
then prints a scorecard and the rendered itineraries. This is a live, non-deterministic run, so the
evals score the REAL model output honestly. It doubles as the regression baseline we re-run when we
swap in Claude (same profiles, compare scorecards).

    python acceptance_run.py     # from inside engine/, with Ollama running

The three profiles are chosen to hit different filter paths (budget is the discriminator across the
current fixtures, which are all year-round):
  - $130/day  -> only the BUDGET lodge survives the filter
  - $300/day  -> budget + MID survive (luxury filtered out)
  - $850/day  -> ALL tiers survive
"""

from pathlib import Path

from fyn.schema import TravelerProfile, TravelParty, TravelMode, Interest
from fyn.data_loader import load_database
from fyn.runner import run_profiles, format_scorecard
from fyn.renderer import render

FIX = Path(__file__).resolve().parent / "tests" / "fixtures"
db = load_database(lodges_dir=FIX / "lodges", experiences_dir=FIX / "experiences")

PROFILES = [
    ("Budget self-drive first-timer", TravelerProfile(
        trip_duration_days=6, travel_month="September", travel_party=TravelParty.solo,
        budget_per_person_per_day_usd=130, travel_mode=TravelMode.self_drive,
        primary_interest=[Interest.wildlife],
        pace_preference="relaxed", discovery_appetite="classics",
    )),
    ("Mid-budget mix, wildlife + photography", TravelerProfile(
        trip_duration_days=9, travel_month="August", travel_party=TravelParty.couple,
        budget_per_person_per_day_usd=300, travel_mode=TravelMode.mix,
        primary_interest=[Interest.wildlife, Interest.landscape],
        photography_level="enthusiast",
    )),
    ("Luxury fly-in photography couple", TravelerProfile(
        trip_duration_days=7, travel_month="July", travel_party=TravelParty.couple,
        budget_per_person_per_day_usd=850, travel_mode=TravelMode.fly_in,
        primary_interest=[Interest.landscape],
        photography_level="enthusiast", landscape_types=["dunes"],
    )),
]

print("Database loaded:", db.counts)
print("Lodges:", [l.name for l in db.lodges])
print(f"\nRunning {len(PROFILES)} profiles against local Ollama (qwen3:30b-a3b).")
print("The first call loads the model into memory — give it a minute.\n")

results = run_profiles(PROFILES, db)

print(format_scorecard(results))

for r in results:
    print("\n" + "=" * 70)
    print(f"PROFILE: {r.label}")
    if r.error:
        print(f"  pipeline error: {r.error}")
        continue
    print()
    print(render(r.itinerary))
