"""
renderer — turn a validated Itinerary into clean, readable markdown.

This is the human-facing layer. The engine returns an `Itinerary` (structured data); the renderer
turns it into the text a traveller reads. It is a PURE function (data in, string out, no I/O), so
it is trivial to test and can feed a CLI, a web page, or a PDF unchanged.

When the caller passes the `db` (and optionally the `profile`), each stop is enriched with its real
vault description and a discreet spec line (zone · season · access) plus honest flags — presented
as polished prose, NOT a raw field dump. Without `db` it still renders a clean itinerary.
"""

from fyn.schema import Itinerary, TravelerProfile, TravelMode
from fyn.data_loader import Database, Entry
from fyn.filters import is_open_in_month
from fyn.routing import route_line


# --- small, safe frontmatter readers -------------------------------------

def _as_list(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, (list, tuple)):
        return [str(v) for v in value if str(v).strip()]
    return [str(value)]


def _index(entries: list[Entry]) -> dict[str, Entry]:
    """Name → Entry, lowercased, for joining itinerary stops back to vault notes."""
    return {e.name.strip().lower(): e for e in entries}


def _lookup(idx: dict[str, Entry], name: str) -> Entry | None:
    if not name:
        return None
    key = name.strip().lower()
    if key in idx:
        return idx[key]
    for k, e in idx.items():        # tolerant fallback: substring either way
        if key in k or k in key:
            return e
    return None


def _spec_line(entry: Entry) -> str:
    """A discreet one-line spec strip — the brand's 'modern field guide' look, readable."""
    m = entry.metadata
    bits = []
    zone = str(m.get("zone") or "").strip()
    if zone:
        bits.append(zone.capitalize())
    season = str(m.get("best_season") or "").strip()
    if season:
        bits.append(f"Best season {season}")
    road = str(m.get("road_access") or "").strip()
    if road:
        bits.append(road)
    return " · ".join(bits)


def _flags(entry: Entry, profile: TravelerProfile | None) -> list[str]:
    """Honest warnings for this stop, given the traveller's month and travel mode."""
    if profile is None:
        return []
    m = entry.metadata
    out = []
    best = str(m.get("best_season") or "").strip()
    if best and profile.travel_month and not is_open_in_month(best, profile.travel_month):
        out.append(f"{profile.travel_month} is outside this area's best season ({best}) — expect trade-offs.")
    if profile.travel_mode in (TravelMode.self_drive, TravelMode.mix):
        r = str(m.get("road_access") or "").lower()
        if "4wd-required" in r or "4wd required" in r:
            out.append("Self-drivers need a 4WD here, not a 2WD.")
        elif "fly-in-only" in r or "fly in only" in r:
            out.append("This stop is fly-in-only — it doesn't fit a self-drive trip.")
    return out


def _fallback_activities(entry: Entry) -> list[tuple[str, str]]:
    """If the model gave no day options, offer 2–3 from the area's real activities."""
    acts = _as_list(entry.metadata.get("activities_available"))[:3] if entry else []
    return [("Option", a) for a in acts]


# Loose keyword cues per interest, used only to RANK an area's real activities by relevance to the
# traveller (nothing is dropped — a region's activities are region-relevant by definition; we just
# float the ones that match their interests to the top).
INTEREST_KEYWORDS = {
    "wildlife": ["game", "wildlife", "safari", "rhino", "elephant", "lion", "big five", "waterhole", "predator", "track", "cheetah"],
    "landscape": ["dune", "desert", "scenic", "view", "canyon", "mountain", "plateau", "pan", "sunrise", "sunset"],
    "culture": ["cultural", "culture", "village", "himba", "san", "township", "market", "community", "craft", "people"],
    "history": ["history", "historical", "colonial", "ruin", "fort", "museum", "heritage", "rock art", "rock-art", "graveyard"],
    "adventure": ["hike", "hiking", "trail", "climb", "4x4", "4wd", "quad", "sandboard", "kayak", "canoe", "horse", "balloon", "walk", "drive"],
    "geology": ["geolog", "rock", "canyon", "crater", "fossil", "petrified", "lava"],
    "water": ["river", "boat", "kayak", "canoe", "fish", "lagoon", "mokoro", "cruise", "spring"],
    "birdwatching": ["bird"],
    "stargazing": ["star", "night sky", "astro", "dark sky", "milky way"],
}


def stop_activities(entry: Entry | None, profile: TravelerProfile | None, limit: int = 8) -> list[str]:
    """The area's full activity menu, with interest-relevant ones floated to the top. Returns the
    real `activities_available` strings (original casing), capped at `limit`. Empty if none."""
    if entry is None:
        return []
    raw = entry.metadata.get("activities_available")
    acts = [str(a).strip() for a in raw if str(a).strip()] if isinstance(raw, (list, tuple)) else (
        [raw.strip()] if isinstance(raw, str) and raw.strip() else [])
    if not acts:
        return []
    if profile is None:
        return acts[:limit]
    cues: list[str] = []
    for interest in profile.primary_interest:
        cues += INTEREST_KEYWORDS.get(interest.value, [])
    def relevant(a: str) -> bool:
        low = a.lower()
        return any(c in low for c in cues)
    ordered = [a for a in acts if relevant(a)] + [a for a in acts if not relevant(a)]
    return ordered[:limit]


def render(itinerary: Itinerary, db: Database | None = None,
           profile: TravelerProfile | None = None) -> str:
    """Render an Itinerary as readable markdown. Pass `db` (+ optional `profile`) to enrich each
    stop with its real vault description, spec line and honest flags."""
    lines: list[str] = []
    area_idx = _index(db.areas) if db else {}

    # Title + the one-paragraph rationale.
    lines.append(f"# {itinerary.title}")
    lines.append("")
    lines.append(itinerary.why_this_circuit)
    lines.append("")

    # The circuit, with a running total of nights.
    total_nights = sum(stop.nights for stop in itinerary.circuit)
    lines.append("## The circuit")
    route = route_line(itinerary, profile.arrival_city if profile else "Windhoek")
    if route:
        lines.append(f"**{route}**")
        lines.append("")
    for i, stop in enumerate(itinerary.circuit, start=1):
        word = "night" if stop.nights == 1 else "nights"
        lines.append(f"{i}. {stop.area} — {stop.nights} {word}")
    lines.append(f"_Total: {total_nights} nights_")
    lines.append("")

    # Your route, stop by stop — professional prose per stop (description + why it fits).
    lines.append("## Your route, stop by stop")
    for i, stop in enumerate(itinerary.circuit, start=1):
        word = "night" if stop.nights == 1 else "nights"
        lines.append(f"### {i:02d} · {stop.area} — {stop.nights} {word}")
        entry = _lookup(area_idx, stop.area) if db else None
        if entry:
            desc = str(entry.metadata.get("unique_character") or "").strip()
            if desc:
                lines.append(desc)
        if stop.summary:
            lines.append(f"**Why here:** {stop.summary}")
        if entry:
            spec = _spec_line(entry)
            if spec:
                lines.append(f"`{spec}`")
            for f in _flags(entry, profile):
                lines.append(f"> ⚠ {f}")
            menu = stop_activities(entry, profile)
            if menu:
                lines.append("What you can do here:")
                for a in menu:
                    lines.append(f"- {a}")
        lines.append("")

    # Day by day — lodge + two/three activity options labelled by mood.
    lines.append("## Day by day")
    for day in itinerary.days:
        lines.append(f"**Day {day.day} — {day.area}**")
        if day.lodge:
            reason = f" — {day.lodge_reason}" if day.lodge_reason else ""
            lines.append(f"- Stay: {day.lodge}{reason}")
        options = [(o.mood, o.activity) for o in day.activity_options]
        if not options and db:
            options = _fallback_activities(_lookup(area_idx, day.area))
        for mood, activity in options:
            lines.append(f"- _{mood}_ → {activity}")
        lines.append("")

    # Things to book ahead (optional list).
    if itinerary.experiences_to_prebook:
        lines.append("## Book ahead")
        for experience in itinerary.experiences_to_prebook:
            lines.append(f"- {experience}")
        lines.append("")

    # The honest caveats — never omitted; the brand depends on them.
    lines.append("## Honest caveats")
    for caveat in itinerary.honest_caveats:
        lines.append(f"- {caveat}")

    return "\n".join(lines).strip() + "\n"
