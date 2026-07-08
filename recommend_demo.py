"""
A live, end-to-end run of the engine against the fixtures, using the LOCAL Ollama model.
No API key, no cost.

    python recommend_demo.py    # run from inside the engine/ folder (Ollama must be running)
"""

from pathlib import Path

from fyn.schema import TravelerProfile, TravelParty, TravelMode, Interest
from fyn.data_loader import load_database
from fyn.engine import recommend

FIX = Path(__file__).resolve().parent / "tests" / "fixtures"
db = load_database(lodges_dir=FIX / "lodges", experiences_dir=FIX / "experiences")

profile = TravelerProfile(
    trip_duration_days=9,
    travel_month="August",
    travel_party=TravelParty.couple,
    budget_per_person_per_day_usd=600,
    travel_mode=TravelMode.self_drive,
    primary_interest=[Interest.wildlife, Interest.landscape],
    photography_level="enthusiast",
)

print("Calling local Ollama (qwen3:30b-a3b)... the first call loads the model into memory, so give it a minute.\n")
itinerary = recommend(profile, db)

print("=== ITINERARY (raw JSON) ===")
print(itinerary.model_dump_json(indent=2))

print("\n=== quick summary ===")
print(itinerary.title)
print(" -> ".join(f"{stop.area} ({stop.nights}n)" for stop in itinerary.circuit))
print("Honest caveats:")
for caveat in itinerary.honest_caveats:
    print(f" - {caveat}")
