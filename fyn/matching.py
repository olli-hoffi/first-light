"""
matching — the SOFT-match layer: weighted draw-space scoring.

The hard filters (filters.py) remove what's impossible. This module ranks what's left by how
well it FITS the traveller, so the prompt can present the best-matching areas first and the
results page can explain *why* each stop was chosen. It is the code half of the "weighted
draw-space, never primary_draw alone" rule from the gap analysis.

Pure functions: an Entry + a profile in, a number out. No I/O, no model, easy to test.

Weighting (per interest the traveller picked):
    primary_draw match      +3   (the note is centrally about this)
    secondary_draw match    +2   (the note also offers this)
    corroborating evidence  +1   (landscape_type / activities / wildlife_highlights / good_for)
Modifiers (from trip_character + the branches) add small, bounded boosts on top.
"""

from fyn.schema import (
    TravelerProfile, AccommodationStyle, TripCharacter, Interest,
)
from fyn.data_loader import Entry
from fyn.lexicon import species_cues, species_experience_cues


# Each survey accommodation choice expands to the set of vault `accommodation_style` values it
# covers (the vault has nine fine-grained values; the survey asks four coarse ones).
ACCOMMODATION_TARGETS: dict[AccommodationStyle, set[str]] = {
    AccommodationStyle.camping: {"camping", "rest-camp"},
    AccommodationStyle.self_catering: {"self-catering", "guest-farm", "guesthouse"},
    AccommodationStyle.lodge: {"lodge", "tented-camp", "hotel"},
    AccommodationStyle.fly_in: {"fly-in-camp"},
}


# Priority weights by interest rank (index 0 = the traveller's #1 interest). Rank 1 is 1.0 so a
# single-interest profile scores exactly as before; lower ranks pull less. Longer trips can pick
# up to 5 interests, so the table runs to 5.
RANK_WEIGHTS = [1.0, 0.8, 0.6, 0.45, 0.35]

# ─────────────────────────────────────────────────────────────────────────────
# PERSONALIZATION CUES — branch answers nudge matching destinations up.
# Each cue group, if its keywords appear in a note, adds a SMALL boost (PERSONALIZE_BOOST). The
# total is capped (PERSONALIZE_CAP) so the core draw (primary=3) always stays dominant: a wrong
# cue re-orders by a place or two, it never overturns the match. Boosts only fire when the
# traveller actually gave that answer, so a skipped branch changes nothing.
# ─────────────────────────────────────────────────────────────────────────────
PERSONALIZE_BOOST = 0.6
PERSONALIZE_CAP = 3.0    # raised from 2.0 in Survey v4: species-grade cues earn a bigger say

# v4 — the species wish list gets its OWN budget, separate from the cue cap, so a
# three-species list visibly moves areas without letting cues swamp the draw axis.
SPECIES_BOOST = 0.8
SPECIES_CAP = 2.4

# v4 — season term: the traveller's month against the note's honest season fields.
SEASON_BOOST = 1.0
SEASON_PENALTY = 1.5

# v4 — sighting style (W2): how the traveller wants their sightings to happen.
_SIGHTING_CUES = {
    "come_to_me": ["etosha", "waterhole", "floodlit", "hide"],
    "earned": ["tracking", "on foot", "remote", "wilderness", "off-grid", "expedition"],
    "both": ["waterhole", "tracking"],
}

# v4 — landscape images (L1): concrete pictures, each mapping to named places.
_IMAGE_CUES = {
    "sossusvlei": ["sossusvlei", "deadvlei", "sesriem", "sand sea"],
    "fish_river": ["fish river", "canyon"],
    "spitzkoppe": ["spitzkoppe", "granite", "arch", "erongo"],
    "kolmanskop": ["kolmanskop", "ghost town", "lüderitz", "luderitz"],
    "skeleton_coast": ["skeleton coast", "shipwreck", "wreck", "fog"],
    "quiver_trees": ["quiver tree", "kokerboom", "giant's playground", "keetmanshoop"],
    "epupa": ["epupa", "kunene river", "kaokoland"],
    "moon_landscape": ["moon landscape", "welwitschia", "swakop valley"],
}

# v4 — People & past (P1): merged culture+history encounters.
_PEOPLE_CUES = {
    "himba": ["himba", "kaokoland", "kunene", "epupa", "opuwo", "purros"],
    "san": ["san", "bushman", "ju/'hoansi", "nyae nyae", "tsumkwe", "living museum"],
    "rock_art": ["rock art", "rock-art", "twyfelfontein", "engraving"],
    "german_layer": ["colonial", "german", "swakopmund", "lüderitz", "luderitz",
                     "christuskirche", "fort"],
    "diamond_rush": ["kolmanskop", "diamond", "ghost town", "mining"],
    "independence": ["independence", "liberation", "heroes", "memorial"],
    "modern": ["township", "katutura", "windhoek", "market", "urban"],
    "roots": ["guest farm", "farm stay", "archive", "german"],
}

# scalar profile fields -> { answer value -> [keywords] }
_CUES_SCALAR = {
    "sighting_style": _SIGHTING_CUES,                    # v4
    "wildlife_priority": {
        "rare_desert_adapted": ["desert-adapted", "desert adapted", "black rhino", "rhino",
                                "desert elephant", "desert lion", "kaokoland", "damaraland",
                                "kunene", "palmwag"],
        "large_concentrations": ["waterhole", "big five", "herds", "etosha", "floodlit"],
    },
    "wildlife_mode": {
        "walking_tracking": ["walk", "tracking", "on foot"],
        "guided_drives": ["game drive"],
    },
    "crowd_tolerance": {
        "quiet_raw": ["remote", "off-grid", "wilderness", "private reserve", "seldom", "few visitors"],
        "see_as_much": ["etosha", "waterhole", "big five"],
    },
    "engagement_style": {
        "participatory": ["hands-on", "participatory", "workshop", "volunteer", "living museum"],
        "historical": ["museum", "ruin", "fort", "heritage", "rock art"],
    },
    "astro_level": {
        "serious": ["dark sky", "dark-sky", "stargaz", "milky way", "observatory", "namibrand"],
    },
}

# list profile fields -> { answer value -> [keywords] }  (at most one boost per field per note)
_CUES_LIST = {
    "landscape_images": _IMAGE_CUES,                     # v4
    "people_encounters": _PEOPLE_CUES,                   # v4
    "cultural_interests": {
        "himba": ["himba", "kaokoland", "kunene", "epupa", "opuwo", "purros"],
        "san": ["san", "bushman", "ju/'hoansi", "nyae nyae", "tsumkwe", "living museum"],
        "german_colonial": ["colonial", "german", "lüderitz", "luderitz", "swakopmund",
                            "kolmanskop", "ghost town", "fort", "christuskirche"],
        "modern": ["township", "katutura", "windhoek", "market", "urban"],
        "herero_nama": ["herero", "nama", "heritage"],
    },
    "adventure_activities": {
        "hiking": ["hike", "hiking", "trail", "fish river", "waterberg", "naukluft"],
        "overlanding": ["4x4", "4wd", "overland", "van zyl", "off-road"],
        "sandboard_quad": ["sandboard", "quad bik", "quad-bik"],
        "kayak": ["kayak", "canoe", "mokoro", "boat"],
        "horseback": ["horse"],
        "climbing": ["climb", "spitzkoppe", "via ferrata"],
    },
    "history_threads": {
        "colonial": ["colonial", "german", "lüderitz", "luderitz", "kolmanskop", "ghost town",
                    "fort", "christuskirche"],
        "rock_art": ["rock art", "rock-art", "twyfelfontein", "san", "engraving", "painting"],
        "independence": ["independence", "liberation", "struggle", "heroes", "memorial"],
        "mining_ghost": ["mining", "kolmanskop", "ghost town", "diamond", "tsumeb"],
    },
    "geology_focus": {
        "dunes": ["dune", "sand sea", "sossusvlei", "namib"],
        "canyons": ["canyon", "gorge", "fish river", "sesriem"],
        "craters": ["crater", "meteorite", "hoba"],
        "fossils": ["fossil", "petrified", "welwitschia"],
    },
    "water_focus": {
        "perennial": ["kavango", "zambezi", "okavango", "kunene river", "orange river", "perennial"],
        "ephemeral": ["ephemeral", "riverbed", "dry river", "tsauchab", "hoanib", "huab"],
        "coast": ["coast", "lagoon", "walvis", "sandwich", "pelican", "atlantic"],
        "springs": ["spring", "oasis", "ai-ais", "hot spring"],
    },
    "birding_focus": {
        "wetland": ["wetland", "lagoon", "ramsar", "floodplain", "waterbird", "flamingo"],
        "raptors": ["raptor", "eagle", "vulture", "falcon"],
        "endemics": ["endemic", "desert special", "dune lark", "damara"],
        "general": ["bird"],
    },
}
_OCCASION_CUES = ["honeymoon", "romantic", "private", "intimate", "exclusive", "secluded"]


def _haystack(entry: Entry) -> str:
    """One lowercased text blob from the note's matchable fields + a prose snippet, for cue scans."""
    m = entry.metadata
    parts: list[str] = []
    for f in ("wildlife_highlights", "activities_available", "landscape_type", "good_for",
              "traveler_fit", "disconnect_signals", "biomes"):
        parts += _as_list(m.get(f))
    for f in ("zone", "region", "unique_character", "conservation_partner", "conservation_model",
              "primary_draw"):
        v = m.get(f)
        if v:
            parts.append(str(v))
    parts += _as_list(m.get("secondary_draw"))
    parts.append(entry.body[:400])
    return " ".join(parts).lower()


def _personalize(entry: Entry, profile: TravelerProfile) -> float:
    """Sum of small, capped boosts from the traveller's branch answers (0 if none apply).
    The species wish list has its own separate budget (SPECIES_CAP): the animals ARE the
    point for many travellers, so they may move areas further than ordinary cues."""
    hay = _haystack(entry)
    boost = 0.0
    for field, mapping in _CUES_SCALAR.items():
        cues = mapping.get(str(getattr(profile, field, None) or ""))
        if cues and any(c in hay for c in cues):
            boost += PERSONALIZE_BOOST
    for field, mapping in _CUES_LIST.items():
        for v in (getattr(profile, field, None) or []):
            cues = mapping.get(v)
            if cues and any(c in hay for c in cues):
                boost += PERSONALIZE_BOOST
                break    # one boost per field per note
    if (profile.occasion_type in ("honeymoon", "anniversary")) and any(c in hay for c in _OCCASION_CUES):
        boost += PERSONALIZE_BOOST
    species = 0.0
    for cues in species_cues(profile.wildlife_species or []).values():
        if any(c in hay for c in cues):
            species += SPECIES_BOOST
    return min(PERSONALIZE_CAP, boost) + min(SPECIES_CAP, species)


def accommodation_targets(styles: list[AccommodationStyle]) -> set[str]:
    """Expand the survey's accommodation choices to the vault values they cover."""
    out: set[str] = set()
    for s in styles:
        out |= ACCOMMODATION_TARGETS.get(s, set())
    return out


# --- helpers that read messy frontmatter safely --------------------------

def _as_list(value) -> list[str]:
    """Frontmatter values come as str, list, or absent. Return a clean lowercased str list."""
    if value is None:
        return []
    if isinstance(value, str):
        return [value.strip().lower()] if value.strip() else []
    if isinstance(value, (list, tuple)):
        return [str(v).strip().lower() for v in value if str(v).strip()]
    return [str(value).strip().lower()]


def _text_blob(meta: dict, *fields: str) -> str:
    """Join several list/str frontmatter fields into one lowercased haystack for `in` checks."""
    chunks: list[str] = []
    for f in fields:
        chunks += _as_list(meta.get(f))
    return " ".join(chunks)


def _month_in_range(season_text: str, month: str) -> bool:
    """Is `month` inside a season field like "May–October" or
    "January–March: peak heat …"? Reuses the lodge-open month parser; the import is
    lazy because filters.py imports from THIS module (cycle otherwise). Season fields
    often carry prose after a colon — only the leading range token is parsed."""
    from fyn.filters import is_open_in_month
    head = season_text.split(":", 1)[0].strip()
    if not head:
        return False
    # is_open_in_month is permissive: unparseable -> True ("never wrongly drop a lodge").
    # For SCORING we need the opposite default: unparseable -> no effect.
    probe = is_open_in_month(head, month)
    if probe and "year" not in head.lower():
        # Distinguish a real in-range hit from the parser's permissive fallback:
        # a fallback returns True for EVERY month; a real range excludes some month.
        all_months = ["January", "February", "March", "April", "May", "June", "July",
                      "August", "September", "October", "November", "December"]
        if all(is_open_in_month(head, m) for m in all_months):
            return False
    return probe


# --- the score ------------------------------------------------------------

def score_area(entry: Entry, profile: TravelerProfile) -> float:
    """How well this area/experience fits the traveller. Higher = better. 0 = no draw overlap."""
    meta = entry.metadata
    primary = (str(meta.get("primary_draw") or "")).strip().lower()
    secondary = set(_as_list(meta.get("secondary_draw")))
    corroborate = _text_blob(meta, "landscape_type", "activities_available",
                             "wildlife_highlights", "good_for")

    # Interests are weighted by PRIORITY: their order in primary_interest is the traveller's
    # ranking (rank 1 first). Rank 1 counts full; later ranks count less, so the top interest
    # pulls the route hardest. Rank 1 weight is 1.0, which keeps single-interest scoring unchanged.
    score = 0.0
    for i, interest in enumerate(profile.primary_interest):
        weight = RANK_WEIGHTS[i] if i < len(RANK_WEIGHTS) else 0.4
        draw = interest.value          # Interest values are 1:1 with canonical draws
        if primary == draw:
            score += 3 * weight
        if draw in secondary:
            score += 2 * weight
        if draw in corroborate:
            score += 1 * weight

    # Landscape branch: direct overlap between chosen landscape_types and the note's.
    if profile.landscape_types:
        note_ls = set(_as_list(meta.get("landscape_type")))
        chosen = {s.strip().lower() for s in profile.landscape_types}
        score += min(2.0, float(len(note_ls & chosen)))

    # Modifier — disconnect: reward notes that genuinely signal off-grid/remote/slow/dark-sky.
    if TripCharacter.disconnect in profile.trip_character and _as_list(meta.get("disconnect_signals")):
        score += 1

    # Modifier — conservation: reward community-owned / research-linked / partnered notes.
    if TripCharacter.conservation in profile.trip_character:
        if (_as_list(meta.get("conservation_model"))
                or meta.get("community_owned") is True
                or str(meta.get("conservation_partner") or "").strip()):
            score += 1

    # Modifier — photography-led: float notes that are good for photographers. (occasion is a
    # prompt-only hint — no honest vault field maps to it — so it isn't scored here.)
    if TripCharacter.photography in profile.trip_character and "photographer" in _as_list(meta.get("good_for")):
        score += 0.5

    # v4 — conservation depth (Q9, the brand axis): a stated commitment outweighs the old
    # one-checkbox modifier. "just_trip" adds nothing, on purpose; no guilt mechanics.
    if profile.conservation_depth in ("committed", "hands_on"):
        if (_as_list(meta.get("conservation_model"))
                or meta.get("community_owned") is True
                or str(meta.get("conservation_partner") or "").strip()):
            score += 1.5

    # v4 — season term: month vs the note's honest best/avoid season fields. The data has been
    # on every note all along; this is what finally makes the month a personalization axis.
    month = (profile.travel_month or "").strip()
    if month:
        best = str(meta.get("best_season") or "").strip()
        avoid = str(meta.get("avoid_season") or "").strip()
        if best and _month_in_range(best, month):
            score += SEASON_BOOST
        if avoid and _month_in_range(avoid, month):
            score -= SEASON_PENALTY

    # v4 — road-comfort honesty: a 2WD traveller shouldn't be routed toward 4WD country.
    # Penalty, not removal: the geography stays visible to the model, ranked down hard.
    if profile.road_comfort == "tar_2wd":
        road = str(meta.get("road_access") or "").lower()
        if "4wd" in road:
            score -= 2.5 if "required" in road else 1.0

    # Discovery appetite — off the beaten path nudges the genuinely thin zones up.
    if (profile.discovery_appetite or "").lower().startswith("off") \
            and str(meta.get("zone") or "").strip().lower() in ("east", "caprivi"):
        score += 0.5

    # Branch-answer personalization: small, capped boosts that make the traveller's detailed
    # answers actually move destinations (not just sit in the prompt). Capped so the core draw stays
    # dominant; fires only on answers they gave, so it can re-order but never overturn the match.
    score += _personalize(entry, profile)

    return score


def rank_areas(areas: list[Entry], profile: TravelerProfile) -> list[tuple[Entry, float]]:
    """Areas paired with their fit score, best first. Stable for ties (preserves input order)."""
    scored = [(a, score_area(a, profile)) for a in areas]
    return sorted(scored, key=lambda pair: pair[1], reverse=True)


def relevant_experiences(experiences: list[Entry], profile: TravelerProfile) -> list[Entry]:
    """Experiences whose draw matches one of the traveller's interests (LLM-Approach.md says the
    experience set should be filtered to the primary interest). An experience with NO draw is
    kept — unknown data shouldn't silently drop a real option. If nothing matches at all, return
    everything rather than an empty list.

    v4: branch answers select experiences too. A rhino on the wish list keeps the rhino
    tracking even for a landscape-first traveller; a raptor birder keeps the raptor hide;
    food_interest keeps the food experiences. (This was the gap where a raptor birder and a
    wetland birder got identical experience lists.)"""
    wanted = {i.value for i in profile.primary_interest}
    extra_cues = [c.lower() for c in species_experience_cues(profile.wildlife_species or [])]
    extra_cues += [str(v).lower() for v in (profile.adventure_activities or [])]
    extra_cues += [str(v).lower() for v in (profile.birding_focus or [])]
    if profile.food_interest:
        extra_cues += ["food", "cuisine", "braai", "kapana", "tasting", "market"]
    keep = []
    for e in experiences:
        primary = (str(e.metadata.get("primary_draw") or "")).strip().lower()
        secondary = set(_as_list(e.metadata.get("secondary_draw")))
        if not primary or primary in wanted or (secondary & wanted):
            keep.append(e)
        elif extra_cues:
            hay = f"{e.name.lower()} {_haystack(e)}"
            if any(c in hay for c in extra_cues):
                keep.append(e)
    return keep or list(experiences)
