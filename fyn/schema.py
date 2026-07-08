"""
Data models for First Light.

These are "contracts": they define the exact shape of the data moving through
the engine. Pydantic checks real data against them at runtime, so a malformed
traveler profile — or a malformed itinerary coming back from Claude — fails
loudly HERE instead of silently producing nonsense downstream.

That guardrail is the whole point. The brand promise is honest, no-hallucination
recommendations, and this is the first place we enforce it in code.
"""

from enum import Enum
from pydantic import BaseModel, Field


# The survey asks for a TOTAL trip budget per person in EUR (the DACH market thinks in euros and
# in trip totals, not USD-per-night). The engine's hard filter still works in USD-per-day, so we
# convert once at the edge. The rate is deliberately approximate: the whole budget signal is an
# indicative range, not a live quote (lodge prices shift seasonally and aren't available live).
EUR_TO_USD = 1.08


def per_day_usd_from_trip_eur(total_eur: int, trip_days: int) -> int:
    """Total EUR per person for the trip -> approx USD per person per day (what filters.py wants)."""
    days = max(1, trip_days)
    return max(1, round(total_eur * EUR_TO_USD / days))


# --- Enums: closed sets of allowed values --------------------------------
# An Enum (instead of a plain string) means a typo like "famly" is rejected
# immediately, and the rest of our code can trust the value is one of these.

class TravelParty(str, Enum):
    solo = "solo"
    couple = "couple"
    family = "family"
    group = "group"


class TravelMode(str, Enum):
    self_drive = "self-drive"
    guided = "guided"
    mix = "mix"
    fly_in = "fly-in"


class Interest(str, Enum):
    """The nine survey interests, mapped 1:1 to the vault's canonical `primary_draw`
    values (the locked June 2026 taxonomy — see Analysis/Vault-Survey-Gap-Analysis.md §6).
    Photography is a lens (not an interest); relaxation/conservation/luxury are modifiers
    handled by other fields (trip_character / disconnect_signals / conservation_model / budget)."""
    wildlife = "wildlife"
    landscape = "landscape"
    culture = "culture"
    history = "history"
    adventure = "adventure"
    geology = "geology"
    water = "water"
    birdwatching = "birdwatching"
    stargazing = "stargazing"


class AccommodationStyle(str, Enum):
    """The survey's 'where do you sleep' axis (Survey Q7). Coarser than the vault's nine
    `accommodation_style` values on purpose — the matcher expands each survey choice to the
    set of vault values it covers (see matching.ACCOMMODATION_TARGETS)."""
    camping = "camping"            # incl. rooftop tent → vault camping / rest-camp
    self_catering = "self-catering"  # cottages, guest farms, guesthouses
    lodge = "lodge"               # catered comfort → lodge / tented-camp / hotel
    fly_in = "fly-in"             # remote fly-in camps


class TripCharacter(str, Enum):
    """Cross-cutting MODIFIERS, asked once in the Trip-shape block. Each is a soft-match signal
    (or a hint to the model), not an interest."""
    disconnect = "disconnect"      # → disconnect_signals (off-grid / remote / slow-pace / dark-sky)
    conservation = "conservation"  # → conservation_model / community_owned / conservation_partner
    comfort = "comfort"            # → lean to the upper end of the affordable price range
    occasion = "occasion"          # honeymoon / anniversary / celebration → private, romantic lean (prompt)
    photography = "photography"    # photography-led → good_for: photographer notes + experiences


# --- The traveler profile (the engine's INPUT) ---------------------------

class TravelerProfile(BaseModel):
    """What the survey produces. Mirrors the v2 Adaptive-Survey-Flow doc. Everything past the
    core block is optional with a default, so a core-only profile is still valid and the engine's
    tests (which build minimal core profiles) keep working."""

    # --- CORE BLOCK (everyone) ---
    trip_duration_days: int = Field(ge=1, le=30)        # ge/le: must be 1..30
    travel_month: str                                    # e.g. "August"
    travel_party: TravelParty
    children_ages: list[int] = []                        # empty unless a family
    group_size: int | None = None                        # set only for a group
    # Almost every trip starts and ends at Windhoek (Hosea Kutako international airport); the only
    # common alternative is flying into Walvis Bay. Anchors the route's start/end.
    arrival_city: str = "Windhoek"                        # "Windhoek" | "Walvis Bay"
    # First trip to Namibia, or a returning visitor — shapes how much hand-holding vs depth.
    namibia_before: str | None = None                    # "first-time" | "returning"
    previous_experience: str | None = None               # free text, only if returning
    budget_per_person_per_day_usd: int = Field(gt=0)     # gt=0: must be positive
    travel_mode: TravelMode
    primary_interest: list[Interest] = Field(min_length=1, max_length=5)

    # --- TRIP-SHAPE BLOCK (everyone) ---
    accommodation_style: list[AccommodationStyle] = []   # empty = no preference
    pace_preference: str | None = None                   # keep-moving / mix / base-and-explore
    trip_character: list[TripCharacter] = []             # the cross-cutting modifiers (Q9)
    discovery_appetite: str | None = None                # classics / mix / off-the-beaten-path

    # --- Wildlife & Safari branch ---
    # DEPRECATED v3 (accepted for back-compat, no longer asked by the v4 wizard;
    # superseded by wildlife_species / sighting_style below):
    wildlife_priority: str | None = None
    wildlife_mode: str | None = None
    crowd_tolerance: str | None = None

    # --- Big Landscapes branch (+ photography lens) ---
    landscape_types: list[str] = []
    # DEPRECATED v3 (superseded by light_priority):
    photography_level: str | None = None

    # --- Culture & People branch ---
    cultural_interests: list[str] = []
    engagement_style: str | None = None

    # --- Adventure & Active branch ---
    adventure_activities: list[str] = []
    comfort_vs_adventure: str | None = None

    # --- Stargazing branch ---
    astro_level: str | None = None
    astro_interest: str | None = None

    # --- Niche-interest branches (only if that niche interest was chosen) ---
    history_threads: list[str] = []      # colonial / rock_art / independence / mining_ghost
    geology_focus: list[str] = []        # dunes / canyons / craters / fossils
    water_focus: list[str] = []          # perennial / ephemeral / coast / springs
    birding_focus: list[str] = []        # wetland / raptors / endemics / general

    # --- Special occasion (only if trip_character includes 'occasion') ---
    occasion_type: str | None = None      # honeymoon / anniversary / milestone / other
    occasion_note: str | None = None      # free text, anything to arrange

    # --- v4 fields (Survey/Survey-v4-Redesign.md — the four-lever contract) ---
    # Wildlife wish list (W1/Q7b): lexicon-matched species keys + honest leftovers.
    wildlife_species: list[str] = []
    wildlife_freetext: str | None = None
    sighting_style: str | None = None     # come_to_me / earned / both
    tracking_on_foot: str | None = None   # yes / curious / no
    carnivore_centres: str | None = None  # feature / wild_only / no_stance
    # Getting around (Q4a–c):
    road_comfort: str | None = None       # tar_2wd / gravel_4x4 / expedition
    max_drive_hours: str | None = None    # "3" / "4-5" / "any"
    tour_style: str | None = None         # lodge_tour / participation_camping / private_guide
    # Landscape branch (L1/L2):
    landscape_images: list[str] = []      # sossusvlei / fish_river / spitzkoppe / ...
    light_priority: str | None = None     # first_light / golden_hour / whenever
    # People & past (merged culture+history, P1/P2 — engagement_style reused):
    people_encounters: list[str] = []     # himba / san / rock_art / german_layer / ...
    # Adventure (A2/A3):
    canyon_commitment: str | None = None  # trail / day_walks
    comfort_floor: str | None = None      # remote_is_point / hot_shower / comfort_first
    # Stargazing (S2):
    star_bed: str | None = None           # yes / weather / no
    # Everyone:
    conservation_depth: str | None = None  # curious / committed / hands_on / just_trip
    structure_level: str | None = None     # all_booked / improvise
    # Party texture (Q3c/Q3d + multi-gen chips):
    couple_dynamic: str | None = None      # same / negotiation / split_up
    solo_style: str | None = None          # remote_alone / sociable
    party_notes: list[str] = []            # under_12 / over_70 / mobility / health
    africa_before: str | None = None       # first_time / africa_yes / know_namibia
    # The opener (Q0) + practicals:
    namibia_pull: str | None = None        # free text: what put Namibia on the list
    diet: list[str] = []                   # vegetarian / vegan / allergies / religious
    food_interest: bool = False            # "food is part of the trip for me"
    drone: bool = False                    # flying a drone → permit briefing
    # Reactions:
    region_focus: str | None = None        # south / north / sprint  (R2 radius answer)
    budget_acknowledged: list[str] = []    # one-off keys kept despite the R3b warning
    vehicle_budgeted: str | None = None    # yes / not_yet  (budget honesty toggle)
    dates_flexible: bool = False           # R1: green-season dates could move
    zambezi_choice: str | None = None      # R6: add_strip / skip_strip

    # --- Follow-ups (everyone) ---
    must_have_text: str | None = None
    avoid_text: str | None = None


# --- The itinerary (the engine's OUTPUT) ---------------------------------

class CircuitStop(BaseModel):
    area: str
    nights: int = Field(ge=1)
    # A short, professional reason this place fits THIS traveller (model-authored, grounded in
    # the vault data we hand the model). The renderer pairs it with the area's own description.
    summary: str | None = None


class ActivityOption(BaseModel):
    """One way to spend part of a day, labelled by mood/energy so the traveller can pick by how
    they feel (Active / Easy / Cultural / After dark …). A day offers two or three of these."""
    mood: str        # short label, e.g. "Active", "Easy", "Cultural", "After dark"
    activity: str    # the suggestion itself


class ItineraryDay(BaseModel):
    day: int = Field(ge=1)
    area: str
    lodge: str | None = None
    lodge_reason: str | None = None
    # Two or three options for the day, so the plan flexes with energy/weather/mood.
    activity_options: list[ActivityOption] = []


class Itinerary(BaseModel):
    """What Claude must return. If the model replies with anything that does
    not fit this shape, Pydantic raises — and the engine will retry."""

    title: str
    circuit: list[CircuitStop] = Field(min_length=1)
    why_this_circuit: str
    days: list[ItineraryDay] = Field(min_length=1)
    experiences_to_prebook: list[str] = []
    # min_length=1 enforces the PRD rule: every itinerary carries at least one
    # honest caveat. Honesty is not optional.
    honest_caveats: list[str] = Field(min_length=1)
