"""
Rental-vehicle section for the report (Survey v4, §12.5 — self-drive/mix only).

Three vehicle categories, each with a short list of named providers, plus the
gotcha briefing that makes this read like a consultant's letter rather than a
listicle. The provider list and every gotcha line are STATIC curated copy: the
LLM narrates around this section, it never invents the facts (the cover terms,
the AA driving rules, the providers are all things a wrong word could get a
traveller hurt or out-of-pocket).

The selection is a small deterministic rule on `road_comfort` (Q4a) with a
camping upgrade from `accommodation_style`. Honest default for an unanswered
road_comfort is the 4x4 lodge-hopper: most of Namibia's map is 4WD-recommended.
"""

# provider list + homepage URLs curated 06/2026, [verify links + affiliate decision — Oliver]

from .schema import AccommodationStyle, TravelerProfile

# The three categories, keyed by the value `rental_section` returns as "key".
# Order matters: "others" is built from this dict's order minus the primary.
CATEGORIES: dict[str, dict] = {
    "2wd": {
        "key": "2wd",
        "title": "The 2WD",
        "blurb": "tar + main gravel in the dry season, the tightest budget",
        "providers": [
            {"name": "Avis Namibia", "url": "https://www.avis.com.na/", "note": "airport desks for the internationals"},
            {"name": "Europcar Namibia", "url": "https://www.europcar.co.za/", "note": "airport desks for the internationals"},
            {"name": "Namibia2Go", "url": "https://www.namibia2go.com/", "note": "local desk + one-way options"},
        ],
    },
    "4x4": {
        "key": "4x4",
        "title": "The 4x4 lodge-hopper",
        "blurb": "clearance and gravel comfort, no camping kit",
        "providers": [
            {"name": "Asco Car Hire", "url": "https://www.ascocarhire.com/", "note": "gravel-ready fleet, lodge-hopper spec"},
            {"name": "Savanna Car Hire", "url": "https://www.savannacarhire.com.na/", "note": "clearance without the camping kit"},
            {"name": "Avis Safari fleet", "url": "https://www.avis.com.na/", "note": "the international with a 4x4 line"},
        ],
    },
    "4x4_camp": {
        "key": "4x4_camp",
        "title": "The 4x4 camper",
        "blurb": "rooftop tent, fridge, full kit, the classic Namibia rig",
        "providers": [
            {"name": "Asco Car Hire", "url": "https://www.ascocarhire.com/", "note": "rooftop tent and fridge, fully kitted"},
            {"name": "Africa on Wheels", "url": "https://www.africa-on-wheels.com/", "note": "camper specialist, full Namibia kit"},
            {"name": "Melbic 4x4", "url": "https://www.melbic.com/", "note": "the classic rig with the whole camp setup"},
        ],
    },
}

# Gotchas that ship on EVERY self-drive/mix report (dry voice, AA-sourced where
# noted). Index 5 (the second-spare line) is added only on the expedition flag.
_GOTCHAS_ALWAYS_HEAD = [
    "gravel/tyre/windscreen/underbody damage is usually excluded from standard "
    "cover; book the zero-excess tier or carry the risk yourself",
    "rentals carry GPS trackers and documented speeding can void your insurance "
    "(AA, Stand 06/2026)",
    "an International Driving Permit is required alongside your national licence (AA)",
    "left-hand traffic; give yourself the first hour in town, not on the B1",
    "never drive after dark outside town: kudu on the road are the reason rental "
    "contracts say so",
]

_GOTCHA_EXPEDITION = (
    "for Kaokoland or any expedition route: second spare wheel, and check the jack "
    "works in sand"
)

_GOTCHAS_ALWAYS_TAIL = [
    "fuel up at every real town; supply hiccups happen (reported around Etosha, 06/2026)",
    "the deposit blocks a real amount on a credit card; know your card limit before "
    "the counter",
]


def _primary_key(profile: TravelerProfile) -> str:
    """Map road_comfort (+ a camping upgrade) to a category key."""
    camping = AccommodationStyle.camping in profile.accommodation_style

    if profile.road_comfort == "tar_2wd":
        return "2wd"
    if profile.road_comfort == "expedition":
        return "4x4_camp"
    # "gravel_4x4" and the honest default (road_comfort unset) both land on the
    # 4x4 lodge-hopper, but camping kit upgrades either to the full camper.
    if camping:
        return "4x4_camp"
    return "4x4"


def rental_section(profile: TravelerProfile) -> dict | None:
    """Build the rental-vehicle report section, or None if the traveller isn't driving.

    Returns None unless travel_mode is self-drive or mix. Otherwise a dict with
    the matched `primary` category, the two `others` (in CATEGORIES order, never
    including the primary), and the `gotchas` briefing (the second-spare line is
    present only on the expedition flag).
    """
    if profile.travel_mode not in ("self-drive", "mix"):
        return None

    primary_key = _primary_key(profile)
    primary = CATEGORIES[primary_key]
    others = [cat for key, cat in CATEGORIES.items() if key != primary_key]

    gotchas = list(_GOTCHAS_ALWAYS_HEAD)
    if profile.road_comfort == "expedition":
        gotchas.append(_GOTCHA_EXPEDITION)
    gotchas.extend(_GOTCHAS_ALWAYS_TAIL)

    return {"primary": primary, "others": others, "gotchas": gotchas}
