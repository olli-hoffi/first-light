"""
First Light — interactive command-line questionnaire.

This is the first thing you can actually *use*: it asks you the survey questions, builds a
TravelerProfile, runs the proven engine against the local model, and prints your itinerary plus
the engine's honest self-assessment. It is deliberately a THIN shell — all the real work lives in
the tested engine (filters, prompt, model, evals, renderer). This file only does input/output.

    ~/.venvs/find-your-namibia/bin/python find_your_namibia.py     # run from inside engine/, Ollama running

Note: the lodges are still TEST fixtures (placeholder data) until we load the real lodge database,
so treat the specific lodge names as stand-ins — the *pipeline* is what's real here.
"""

from pathlib import Path

from fyn.schema import (
    TravelerProfile, TravelParty, TravelMode, Interest,
    AccommodationStyle, TripCharacter, per_day_usd_from_trip_eur,
)
from fyn.data_loader import load_database
from fyn.runner import run_profile
from fyn.renderer import render
from fyn.evals import format_report


# --- tiny input helpers (the only logic in this file) --------------------

def ask_int(prompt: str, lo: int, hi: int) -> int:
    """Ask for a whole number in [lo, hi], re-prompting until it's valid."""
    while True:
        raw = input(prompt).strip()
        try:
            value = int(raw)
        except ValueError:
            print(f"  Please enter a whole number between {lo} and {hi}.")
            continue
        if lo <= value <= hi:
            return value
        print(f"  Please enter a number between {lo} and {hi}.")


def ask_choice(prompt: str, options: list[tuple]) -> object:
    """Show a numbered menu and return the chosen option's value."""
    print(prompt)
    for i, (_, label) in enumerate(options, start=1):
        print(f"  {i}. {label}")
    while True:
        raw = input("  > ").strip()
        try:
            idx = int(raw)
        except ValueError:
            idx = -1
        if 1 <= idx <= len(options):
            return options[idx - 1][0]
        print(f"  Please enter a number from 1 to {len(options)}.")


def ask_multi_choice(prompt: str, options: list[tuple], min_n: int, max_n: int) -> list:
    """Show a numbered menu and return 1-many chosen values (comma-separated input)."""
    print(f"{prompt}  (choose {min_n}–{max_n}, comma-separated, e.g. 1,2)")
    for i, (_, label) in enumerate(options, start=1):
        print(f"  {i}. {label}")
    while True:
        raw = input("  > ").strip()
        try:
            idxs = [int(p.strip()) for p in raw.split(",") if p.strip()]
        except ValueError:
            idxs = []
        chosen = [options[i - 1][0] for i in idxs if 1 <= i <= len(options)]
        chosen = list(dict.fromkeys(chosen))   # de-duplicate, keep order
        if min_n <= len(chosen) <= max_n:
            return chosen
        print(f"  Please choose {min_n} to {max_n} option numbers.")


# --- the questionnaire ----------------------------------------------------

def collect_profile() -> TravelerProfile:
    print("=" * 70)
    print("FIRST LIGHT. Let's shape a trip. A few quick questions.")
    print("=" * 70)

    duration = ask_int("\nHow many days is your trip? (1-30): ", 1, 30)
    month = input("Which month are you travelling? (e.g. August): ").strip() or "August"
    party = ask_choice("\nWho's travelling?", [
        (TravelParty.solo, "Solo"),
        (TravelParty.couple, "Couple"),
        (TravelParty.family, "Family (with children)"),
        (TravelParty.group, "Group"),
    ])
    budget_total_eur = ask_int(
        "\nTotal budget per person for the whole trip, in EUR? (excl. flights; rough guide): ",
        1, 1_000_000)
    budget = per_day_usd_from_trip_eur(budget_total_eur, duration)
    mode = ask_choice("\nHow will you get around?", [
        (TravelMode.self_drive, "Self-drive"),
        (TravelMode.guided, "Guided"),
        (TravelMode.mix, "A mix of both"),
        (TravelMode.fly_in, "Fly-in"),
    ])
    interests = ask_multi_choice("\nWhat are you most here for?  (primary first, then the niche four)", [
        (Interest.wildlife, "Wildlife & safari"),
        (Interest.landscape, "Big landscapes"),
        (Interest.culture, "Culture & people"),
        (Interest.adventure, "Adventure & active"),
        (Interest.stargazing, "Stargazing"),
        (Interest.history, "History & heritage"),
        (Interest.geology, "Geology & deep time"),
        (Interest.water, "Water & rivers"),
        (Interest.birdwatching, "Birdwatching"),
    ], min_n=1, max_n=3)

    # --- Trip-shape block (everyone) ---
    accommodation = ask_multi_choice("\nWhere do you want to sleep?", [
        (AccommodationStyle.camping, "Camping / rooftop tent"),
        (AccommodationStyle.self_catering, "Self-catering (own cooking, cottages, guest farms)"),
        (AccommodationStyle.lodge, "Lodges (catered comfort)"),
        (AccommodationStyle.fly_in, "Fly-in camps (remote, flown between)"),
    ], min_n=0, max_n=4)
    pace = ask_choice("\nWhat pace suits you?", [
        ("keep-moving", "Keep moving — a new place most nights"),
        ("mix", "A mix"),
        ("base-and-explore", "Base-and-explore — 3+ nights, day trips out"),
    ])
    character = ask_multi_choice("\nAnything that defines the character of this trip?", [
        (TripCharacter.disconnect, "Disconnect & slow down (off-grid, quiet)"),
        (TripCharacter.conservation, "Support conservation directly"),
        (TripCharacter.comfort, "Comfort and the little extras matter"),
    ], min_n=0, max_n=3)
    discovery = ask_choice("\nClassics or off the beaten path?", [
        ("classics", "The classics (Etosha, Sossusvlei, Swakopmund)"),
        ("mix", "A mix"),
        ("off-the-beaten-path", "Places most tourists skip"),
    ])

    # --- Branches (only for the primary-tier interests picked) ---
    wildlife_priority = wildlife_mode = crowd_tolerance = None
    if Interest.wildlife in interests:
        wildlife_priority = ask_choice("\n[Wildlife] What matters most?", [
            ("large_concentrations", "Large concentrations (waterholes, herds, Big Five)"),
            ("rare_desert_adapted", "Rare & desert-adapted"),
            ("marine", "Marine wildlife (seals, dolphins, coastal birds)"),
            ("no_preference", "No preference"),
        ])
        wildlife_mode = ask_choice("[Wildlife] How do you want to experience it?", [
            ("self_drive_parks", "Self-drive parks"),
            ("guided_drives", "Guided game drives"),
            ("walking_tracking", "Walking / tracking on foot"),
            ("mix", "A mix"),
        ])
        crowd_tolerance = ask_choice("[Wildlife] Big numbers, or wild and uncrowded?", [
            ("see_as_much", "See as much as possible"),
            ("quiet_raw", "Quiet and raw, fewer guarantees"),
            ("middle", "In between"),
        ])

    landscape_types: list = []
    photography_level = None
    if Interest.landscape in interests:
        landscape_types = ask_multi_choice("\n[Landscapes] Which landscapes pull you?", [
            ("dunes", "Dunes & desert"), ("mountain", "Mountains & rock"),
            ("coastal", "Coast & ocean"), ("riverine", "Wetlands & rivers"),
            ("canyon", "Canyon"), ("savanna", "Savanna & bushveld"),
        ], min_n=0, max_n=6)
        photography_level = ask_choice("[Landscapes] How serious is your photography?", [
            ("serious", "Serious / semi-pro"), ("enthusiast", "Enthusiast"), ("casual", "Casual"),
        ])

    cultural_interests: list = []
    engagement_style = None
    if Interest.culture in interests:
        cultural_interests = ask_multi_choice("\n[Culture] Which encounters?", [
            ("himba", "Himba (Kaokoland)"), ("san", "San / Bushmen"),
            ("german_colonial", "German-colonial history"),
            ("modern", "Modern Namibian life (townships, markets)"),
            ("herero_nama", "Herero & Nama heritage"), ("no_preference", "No preference"),
        ], min_n=0, max_n=6)
        engagement_style = ask_choice("[Culture] How do you like to engage?", [
            ("observational", "Observational"), ("participatory", "Participatory / hands-on"),
            ("historical", "Historical / intellectual (museums, ruins)"),
        ])

    adventure_activities: list = []
    comfort_vs_adventure = None
    if Interest.adventure in interests:
        adventure_activities = ask_multi_choice("\n[Adventure] Which activities?", [
            ("hiking", "Multi-day hiking"), ("overlanding", "4x4 overlanding"),
            ("sandboard_quad", "Sandboard / quad"), ("kayak", "Kayak / canoe"),
            ("horseback", "Horseback"), ("climbing", "Climbing"),
        ], min_n=0, max_n=6)
        comfort_vs_adventure = ask_choice("[Adventure] Comfort vs rawness?", [
            ("remote_is_point", "Remoteness is the point"),
            ("hot_shower", "Adventure but a hot shower at the end"),
            ("comfort_first", "Comfort is non-negotiable"),
        ])

    astro_level = astro_interest = None
    if Interest.stargazing in interests:
        astro_level = ask_choice("\n[Stargazing] Level?", [
            ("serious", "Serious (dark-sky reserve, guided sessions)"),
            ("enthusiast", "Enthusiast (clear Milky Way, someone to point things out)"),
            ("casual", "Casual (a beautiful night sky as part of it)"),
        ])
        astro_interest = ask_choice("[Stargazing] Astrophotography?", [
            ("main_reason", "A main reason I'm coming"), ("try", "I'd like to try"), ("no", "No"),
        ])

    return TravelerProfile(
        trip_duration_days=duration,
        travel_month=month,
        travel_party=party,
        budget_per_person_per_day_usd=budget,
        travel_mode=mode,
        primary_interest=interests,
        accommodation_style=accommodation,
        pace_preference=pace,
        trip_character=character,
        discovery_appetite=discovery,
        wildlife_priority=wildlife_priority,
        wildlife_mode=wildlife_mode,
        crowd_tolerance=crowd_tolerance,
        landscape_types=landscape_types,
        photography_level=photography_level,
        cultural_interests=cultural_interests,
        engagement_style=engagement_style,
        adventure_activities=adventure_activities,
        comfort_vs_adventure=comfort_vs_adventure,
        astro_level=astro_level,
        astro_interest=astro_interest,
    )


def main() -> None:
    profile = collect_profile()

    # The real Knowledge-Vault is the source of truth now (205 areas / 50 lodges & camps /
    # 41 experiences). max_areas caps the prompt to the best-matched areas so it fits the local
    # model's context window instead of being silently truncated.
    db = load_database()

    print("\nThinking it through with the local model — the first call loads it, so give it a minute...\n")
    result = run_profile(profile.travel_month + " trip", profile, db, max_areas=25)

    if result.error or result.itinerary is None:
        print("Sorry — the model didn't return a usable itinerary this time.")
        print(f"(reason: {result.error})")
        print("Try running it again, or widen the budget so more lodges qualify.")
        return

    print(render(result.itinerary, db=db, profile=profile))
    print("\n" + "-" * 70)
    print("HONEST QUALITY CHECK (the engine grading its own answer):")
    print(format_report(result.report))
    print("\nNote: areas, lodges and experiences are real Knowledge-Vault data. The local 8B model "
          "is the dev backend — swap in Claude (same interface) for production-grade reasoning.")


if __name__ == "__main__":
    main()
