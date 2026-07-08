"""
A throwaway script to see the data models working. Run it with:

    python demo.py

Nothing here talks to Claude yet — this is just the data contracts, so it
runs instantly and for free.
"""

from pydantic import ValidationError

from fyn.schema import (
    TravelerProfile, TravelParty, TravelMode, Interest,
    Itinerary, CircuitStop, ItineraryDay,
)


def show_valid_profile():
    profile = TravelerProfile(
        trip_duration_days=9,
        travel_month="August",
        travel_party=TravelParty.couple,
        budget_per_person_per_day_usd=250,
        travel_mode=TravelMode.self_drive,
        primary_interest=[Interest.landscape, Interest.wildlife],
        landscape_types=["dunes_desert", "rock_formations"],
        photography_level="enthusiast",
        wildlife_priority="large_concentrations",
        pace_preference="mix",
        must_have_text="Sossusvlei at sunrise",
    )
    print("VALID PROFILE")
    print(profile.model_dump_json(indent=2))


def show_validation_catching_a_mistake():
    print("\nTRYING AN INVALID PROFILE (a 0-day trip)")
    try:
        TravelerProfile(
            trip_duration_days=0,            # breaks the ge=1 rule
            travel_month="August",
            travel_party=TravelParty.solo,
            budget_per_person_per_day_usd=200,
            travel_mode=TravelMode.guided,
            primary_interest=[Interest.wildlife],
        )
    except ValidationError as e:
        print("Pydantic refused it (this is the point):")
        print(e)


def show_sample_itinerary():
    itinerary = Itinerary(
        title="9 Days - Self-Drive - Mid-Range - Wildlife + Photography",
        circuit=[
            CircuitStop(area="Etosha National Park", nights=3),
            CircuitStop(area="Damaraland", nights=2),
            CircuitStop(area="Swakopmund & Walvis Bay Coast", nights=1),
            CircuitStop(area="Sossusvlei & Namib Desert", nights=2),
        ],
        why_this_circuit=(
            "Wildlife density up north, desert light down south, with a coastal "
            "break to split the long drive."
        ),
        days=[ItineraryDay(day=1, area="Windhoek", key_activity="Arrive, collect vehicle")],
        experiences_to_prebook=["Okaukuejo night waterhole", "Deadvlei at sunrise"],
        honest_caveats=["This skips Kaokoland — you'd need 14+ days to add it well."],
    )
    print("\nSAMPLE ITINERARY (hand-built, just to show the output shape)")
    print(itinerary.model_dump_json(indent=2))


if __name__ == "__main__":
    show_valid_profile()
    show_validation_catching_a_mistake()
    show_sample_itinerary()
