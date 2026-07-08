"""
lodging — guarantee a real bed for every night.

The model picks lodges from the (already budget/season/style-filtered) shortlist we
hand it, and it's usually right. But a night should never be left without a concrete
place to sleep. So after the circuit is built we run a deterministic safety net:

  - keep the model's lodge whenever it names a REAL lodge in the database;
  - otherwise assign the best-matching real lodge for that stop's area, from the
    same filtered pool, within budget / open in the month / right style;
  - use ONE lodge per stop, applied to all of that stop's nights (you don't
    re-pack every morning);
  - if nothing in the database fits a stop's area, leave an honest note rather
    than invent a lodge.

Matching is by the place tokens in a lodge's `area` text (e.g. "Damaraland",
"Etosha", "Fish River Canyon") — lodges don't carry coordinates yet, and their
admin `region` splits awkwardly (Damaraland and Etosha are both "Kunene"), so the
area text is the most reliable signal we have.
"""

import re

from fyn.schema import Itinerary, ItineraryDay, TravelerProfile, TripCharacter
from fyn.data_loader import Database, Entry
from fyn.matching import accommodation_targets

# Words that carry no geographic signal — dropped before matching a stop to a lodge.
_GENERIC = {
    "national", "park", "reserve", "conservancy", "region", "area", "lodge",
    "camp", "camps", "namibia", "namibian", "private", "the", "and", "near",
    "greater", "central", "northern", "southern", "eastern", "western",
    "nature", "game", "ranch", "farm", "community", "rest",
    # shared physical-feature words — too common across areas to identify a place
    # (note: "canyon" is kept distinctive — it's how Fish River Canyon matches)
    "plateau", "river", "mountains", "mountain", "valley", "falls", "strip",
    "coast", "desert",
}


def _norm(text) -> str:
    if text is None:
        return ""
    if isinstance(text, (list, tuple)):
        text = " ".join(str(v) for v in text)
    return re.sub(r"\s+", " ", str(text).strip().lower())


def _tokens(name: str) -> list[str]:
    """Distinctive place tokens of a stop name (>=5 letters, not generic)."""
    words = re.findall(r"[a-zà-ÿ]+", name.lower())
    return [w for w in words if len(w) >= 5 and w not in _GENERIC]


def _lodge_haystack(lodge: Entry) -> str:
    # Only where the lodge physically IS (its `area`) + its name. NOT
    # `connects_well_with` — that lists other areas the lodge pairs with on a
    # tour (an Erongo lodge "connects well with Etosha"), which would mis-match.
    md = lodge.metadata
    return _norm(f"{md.get('area') or ''} {lodge.name}")


def _match_score(stop_area: str, lodge: Entry) -> int:
    hay = _lodge_haystack(lodge)
    return sum(1 for t in _tokens(stop_area) if t in hay)


def _rating(lodge: Entry) -> float:
    try:
        return float(lodge.metadata.get("overall_rating") or 0)
    except (TypeError, ValueError):
        return 0.0


_TIER_RANK = {"budget": 0, "mid": 1, "luxury": 2}


def _accom_set(lodge: Entry) -> set[str]:
    # Same reading as filters._accommodation_set; copied (3 lines) rather than imported
    # because filters already imports from matching and we'd start a cycle chain.
    raw = lodge.metadata.get("accommodation_style")
    if raw is None:
        return set()
    if isinstance(raw, str):
        return {raw.strip().lower()} if raw.strip() else set()
    return {str(v).strip().lower() for v in raw if str(v).strip()}


def _pref_hay(lodge: Entry) -> str:
    """Lowercased text of the lodge's descriptive fields + a body snippet, for wish scans."""
    md = lodge.metadata
    bits = [lodge.name]
    for f in ("unique_character", "good_for", "traveler_fit", "disconnect_signals", "area"):
        v = md.get(f)
        if isinstance(v, (list, tuple)):
            bits += [str(x) for x in v]
        elif v:
            bits.append(str(v))
    bits.append(lodge.body[:300])
    return _norm(" ".join(bits))


def _pref_score(lodge: Entry, profile: TravelerProfile) -> float:
    """Survey v4: the traveller's stated preferences finally rank lodges (style, comfort
    floor, star bed, first light, children's ages). Small numbers: preference breaks ties
    and shifts neighbours, it never beats being in the right place (_match_score)."""
    md = lodge.metadata
    hay = _pref_hay(lodge)
    score = 0.0
    if profile.accommodation_style:
        if _accom_set(lodge) & accommodation_targets(list(profile.accommodation_style)):
            score += 2.0
    wants_comfort = (profile.comfort_floor == "comfort_first"
                     or TripCharacter.comfort in profile.trip_character)
    if wants_comfort:
        score += _TIER_RANK.get(str(md.get("price_tier") or "").strip().lower(), 0) * 0.5
    if profile.comfort_floor == "remote_is_point" and any(
            w in hay for w in ("off-grid", "remote", "wilderness")):
        score += 1.0
    if profile.star_bed in ("yes", "weather") and any(
            w in hay for w in ("star bed", "sleep-out", "sleepout", "dark sky", "stargaz")):
        score += 1.5
    if profile.light_priority == "first_light" and any(
            w in hay for w in ("inside the park", "sesriem", "park gate")):
        score += 1.5
    if profile.children_ages:
        try:
            min_age = int(md.get("family_min_age"))
        except (TypeError, ValueError):
            min_age = None
        if min_age is not None and min(profile.children_ages) < min_age:
            score -= 3.0
    return score


def _best_lodge(stop_area: str, pool: list[Entry], profile: TravelerProfile) -> Entry | None:
    """Best in-area lodge from the (already filtered) pool, or None if none match."""
    scored = [(l, _match_score(stop_area, l)) for l in pool]
    scored = [(l, s) for l, s in scored if s > 0]
    if not scored:
        return None
    # Most place-token overlap first, then the traveller's preferences, then the rating.
    scored.sort(key=lambda pair: (pair[1], _pref_score(pair[0], profile), _rating(pair[0])),
                reverse=True)
    return scored[0][0]


def assign_lodges(itinerary: Itinerary, pool_db: Database, full_db: Database,
                  profile: TravelerProfile) -> Itinerary:
    """Return a copy of the itinerary with a real lodge on every day. `pool_db` is the
    hard-filtered database (lodges the traveller can actually use); `full_db` is the
    complete one (to validate a model-named lodge that filtering may have removed)."""
    pool = pool_db.lodges
    all_by_name = {_norm(l.name): l for l in full_db.lodges}

    # Decide ONE lodge per stop area, preserving the order areas appear in the days.
    areas_in_order: list[str] = []
    for d in itinerary.days:
        if d.area not in areas_in_order:
            areas_in_order.append(d.area)

    chosen: dict[str, Entry | None] = {}
    for area in areas_in_order:
        days = [d for d in itinerary.days if d.area == area]
        # 1) keep a model pick if it's a real lodge (prefer one still in the filtered pool)
        model_picks = [all_by_name[_norm(d.lodge)] for d in days
                       if d.lodge and _norm(d.lodge) in all_by_name]
        pool_names = {_norm(l.name) for l in pool}
        in_pool = [l for l in model_picks if _norm(l.name) in pool_names]
        if in_pool:
            chosen[area] = in_pool[0]
        elif model_picks:
            chosen[area] = model_picks[0]
        else:
            # 2) otherwise assign the best in-area lodge from the filtered pool
            chosen[area] = _best_lodge(area, pool, profile)

    new_days = []
    for d in itinerary.days:
        lodge = chosen.get(d.area)
        if lodge is not None:
            reason = d.lodge_reason
            if _norm(d.lodge) != _norm(lodge.name):  # we filled/changed it — explain why
                tier = lodge.metadata.get("price_tier")
                reason = f"In {d.area}{f' · {tier}' if tier else ''} · within your budget and open in {profile.travel_month}."
            new_days.append(d.model_copy(update={"lodge": lodge.name, "lodge_reason": reason}))
        else:
            # No partner lodge in the database for this area — be honest, don't invent.
            note = "No partner lodge listed for this area yet — we'll suggest one directly."
            new_days.append(d.model_copy(update={"lodge": None, "lodge_reason": note}))

    return itinerary.model_copy(update={"days": new_days})
