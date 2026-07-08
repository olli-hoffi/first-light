"""
forms — turn the wizard's raw POST data into a validated TravelerProfile.

Factored out of app.py (Survey v4) so the survey's contract is a pure, testable
function: strings and lists in, TravelerProfile out. The route stays a thin shim.
"""

from fyn.schema import TravelerProfile, per_day_usd_from_trip_eur
from fyn.lexicon import parse_wishlist


def _cap(s: str, n: int) -> str:
    """Free text flows into the LLM prompt; cap it so a paste can't bloat the call."""
    return (s or "").strip()[:n]


def _clean(values: list[str]) -> list[str]:
    """Drop blanks/duplicates from a multi-select while preserving order."""
    out: list[str] = []
    for v in values or []:
        v = (v or "").strip()
        if v and v not in out:
            out.append(v)
    return out


def _csv(value: str) -> list[str]:
    return _clean((value or "").replace(";", ",").split(","))


def _flag(value) -> bool:
    return str(value or "").strip().lower() in ("yes", "on", "true", "1")


def _opt(value: str) -> str | None:
    v = (value or "").strip()
    return v or None


def profile_from_form(
    *,
    trip_duration_days: int,
    travel_month: str,
    travel_party: str,
    budget_total_eur: int,
    travel_mode: str,
    primary_interest: list[str],
    children_ages: str = "",
    group_size: int | None = None,
    arrival_city: str = "Windhoek",
    namibia_before: str = "",
    previous_experience: str = "",
    interest_priority: str = "",
    accommodation_style: list[str] | None = None,
    pace_preference: str = "",
    trip_character: list[str] | None = None,
    discovery_appetite: str = "",
    # v4 — getting around
    road_comfort: str = "",
    max_drive_hours: str = "",
    tour_style: str = "",
    # v4 — wish list + wildlife branch
    wildlife_wishlist: str = "",
    sighting_style: str = "",
    tracking_on_foot: str = "",
    carnivore_centres: str = "",
    # v4 — landscape branch
    landscape_images: list[str] | None = None,
    light_priority: str = "",
    # v4 — people & past (merged)
    people_encounters: list[str] | None = None,
    engagement_style: str = "",
    # v4 — adventure
    adventure_activities: list[str] | None = None,
    canyon_commitment: str = "",
    comfort_floor: str = "",
    # v4 — stargazing + birding
    astro_level: str = "",
    star_bed: str = "",
    birding_focus: list[str] | None = None,
    # v4 — everyone
    conservation_depth: str = "",
    structure_level: str = "",
    couple_dynamic: str = "",
    solo_style: str = "",
    party_notes: list[str] | None = None,
    africa_before: str = "",
    namibia_pull: str = "",
    diet: list[str] | None = None,
    food_interest: str = "",
    drone: str = "",
    region_focus: str = "",
    budget_acknowledged: str = "",
    vehicle_budgeted: str = "",
    green_dates: str = "",          # R1 radio: fixed / chose_it / could_move
    zambezi_choice: str = "",       # R6 radio: add_strip / skip_strip
    kid_drive_hours: str = "",      # R4: the children's car-seat tolerance
    # occasion + finish
    occasion_type: str = "",
    occasion_note: str = "",
    must_have_text: str = "",
    avoid_text: str = "",
    # deprecated v3 fields, still accepted if an old client posts them
    landscape_types: list[str] | None = None,
    cultural_interests: list[str] | None = None,
    history_threads: list[str] | None = None,
    geology_focus: list[str] | None = None,
    water_focus: list[str] | None = None,
    wildlife_priority: str = "",
    wildlife_mode: str = "",
    crowd_tolerance: str = "",
    photography_level: str = "",
    comfort_vs_adventure: str = "",
    astro_interest: str = "",
) -> TravelerProfile:
    """Build the profile. Raises pydantic.ValidationError on bad input (caller renders it)."""
    ages = [int(tok) for tok in _csv(children_ages) if tok.isdigit()]

    # Total EUR trip budget per person -> approx USD/day for the engine's hard filter.
    per_day_usd = per_day_usd_from_trip_eur(budget_total_eur, trip_duration_days)

    # Interests in PRIORITY order: the rank step submits them highest-first; fall back to
    # the checkbox order. The matcher weights earlier entries more (matching.RANK_WEIGHTS).
    chosen = _clean(primary_interest)[:5] or ["wildlife"]
    ranked = [v for v in _csv(interest_priority) if v in chosen]
    chosen = ranked + [v for v in chosen if v not in ranked] if ranked else chosen

    species, leftovers = parse_wishlist(_csv(wildlife_wishlist))

    # R4: the kids' car-seat tolerance can only tighten the driving cap, never loosen it.
    hours = _opt(max_drive_hours)
    kid_hours = _opt(kid_drive_hours)
    if kid_hours:
        severity = {"3": 0, "4-5": 1, "any": 2}
        if hours is None or severity.get(kid_hours, 2) < severity.get(hours, 2):
            hours = kid_hours

    return TravelerProfile(
        trip_duration_days=trip_duration_days,
        travel_month=travel_month.strip() or "August",
        travel_party=travel_party,
        children_ages=ages,
        group_size=group_size,
        arrival_city=arrival_city.strip() or "Windhoek",
        namibia_before=_opt(namibia_before),
        previous_experience=_cap(previous_experience, 400) or None,
        budget_per_person_per_day_usd=per_day_usd,
        travel_mode=travel_mode,
        primary_interest=chosen,
        accommodation_style=_clean(accommodation_style or []),
        pace_preference=_opt(pace_preference),
        trip_character=_clean(trip_character or []),
        discovery_appetite=_opt(discovery_appetite),
        # v4
        road_comfort=_opt(road_comfort),
        max_drive_hours=hours,
        tour_style=_opt(tour_style),
        wildlife_species=species,
        wildlife_freetext=", ".join(leftovers)[:200] or None,
        sighting_style=_opt(sighting_style),
        tracking_on_foot=_opt(tracking_on_foot),
        carnivore_centres=_opt(carnivore_centres),
        landscape_images=_clean(landscape_images or []),
        light_priority=_opt(light_priority),
        people_encounters=_clean(people_encounters or []),
        engagement_style=_opt(engagement_style),
        adventure_activities=_clean(adventure_activities or []),
        canyon_commitment=_opt(canyon_commitment),
        comfort_floor=_opt(comfort_floor),
        astro_level=_opt(astro_level),
        star_bed=_opt(star_bed),
        birding_focus=_clean(birding_focus or []),
        conservation_depth=_opt(conservation_depth),
        structure_level=_opt(structure_level),
        couple_dynamic=_opt(couple_dynamic),
        solo_style=_opt(solo_style),
        party_notes=_clean(party_notes or []),
        africa_before=_opt(africa_before),
        namibia_pull=_cap(namibia_pull, 300) or None,
        diet=_clean(diet or []),
        food_interest=_flag(food_interest),
        drone=_flag(drone),
        region_focus=_opt(region_focus),
        budget_acknowledged=_csv(budget_acknowledged),
        vehicle_budgeted=_opt(vehicle_budgeted),
        dates_flexible=(green_dates.strip() == "could_move"),
        zambezi_choice=_opt(zambezi_choice),
        # occasion + finish
        occasion_type=_opt(occasion_type),
        occasion_note=_cap(occasion_note, 400) or None,
        must_have_text=_cap(must_have_text, 600) or None,
        avoid_text=_cap(avoid_text, 600) or None,
        # deprecated v3 (accepted, unused by the v4 wizard)
        landscape_types=_clean(landscape_types or []),
        cultural_interests=_clean(cultural_interests or []),
        history_threads=_clean(history_threads or []),
        geology_focus=_clean(geology_focus or []),
        water_focus=_clean(water_focus or []),
        wildlife_priority=_opt(wildlife_priority),
        wildlife_mode=_opt(wildlife_mode),
        crowd_tolerance=_opt(crowd_tolerance),
        photography_level=_opt(photography_level),
        comfort_vs_adventure=_opt(comfort_vs_adventure),
        astro_interest=_opt(astro_interest),
    )
