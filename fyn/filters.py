"""
filters — the HARD filters.

Plain, exact rules applied in our code BEFORE we ever call Claude. They remove options
that are simply impossible for this traveler, so the model only ever sees lodges that
actually work. Code handles the facts; Claude handles the judgment.

Each filter is a pure function: same input -> same output, no side effects. That makes
them trivial to test, which is why this is the increment where we practise TDD.
"""

from fyn.schema import TravelMode, AccommodationStyle, TravelerProfile
from fyn.data_loader import Entry, Database
from fyn.matching import accommodation_targets


# --- travel mode: can the traveler physically reach it? ------------------

def accessible_lodges(lodges: list[Entry], travel_mode: TravelMode) -> list[Entry]:
    """Remove lodges the traveler cannot reach.

    A self-driver (or a self-drive/guided mix) can't use a fly-in-only lodge. We do NOT
    exclude 4WD lodges, because the survey doesn't capture whether they'd rent a 4WD —
    that softer call is left to Claude.
    """
    if travel_mode in (TravelMode.self_drive, TravelMode.mix):
        return [lodge for lodge in lodges if lodge.metadata.get("access") != "fly-in-only"]
    return list(lodges)


# --- budget: can the traveler afford it? ---------------------------------

def allowed_tiers(budget_per_day_usd: int) -> set[str]:
    """Which price tiers a daily per-person budget can afford. Removes tiers ABOVE
    budget; keeps cheaper ones (preferring a pricier lodge is Claude's call, not a hard
    rule). Thresholds are deliberate, round, and easy to revisit."""
    if budget_per_day_usd < 150:
        return {"budget"}
    if budget_per_day_usd < 350:
        return {"budget", "mid"}
    return {"budget", "mid", "luxury"}


def affordable_lodges(lodges: list[Entry], budget_per_day_usd: int) -> list[Entry]:
    allowed = allowed_tiers(budget_per_day_usd)
    return [lodge for lodge in lodges if lodge.metadata.get("price_tier") in allowed]


# --- season: is it open in the travel month? -----------------------------

_MONTHS = {
    name: number
    for number, name in enumerate(
        ["january", "february", "march", "april", "may", "june",
         "july", "august", "september", "october", "november", "december"],
        start=1,
    )
}


def _month_num(name: str) -> int | None:
    return _MONTHS.get(name.strip().lower())


def is_open_in_month(operational_months: str, month: str) -> bool:
    """Is a lodge open in the given month?

    'year-round' is always open; a range like 'April–November' is checked inclusively and
    wraps across the new year ('November–March' includes January). If we can't parse the
    value we assume OPEN, so incomplete data never wrongly drops a real lodge.
    """
    text = (operational_months or "").strip().lower()
    if not text or "year" in text:                 # "year-round" / "year round"
        return True
    norm = text.replace("–", "-").replace("—", "-").replace(" to ", "-")
    parts = [p.strip() for p in norm.split("-") if p.strip()]
    if len(parts) != 2:
        return True
    start, end, target = _month_num(parts[0]), _month_num(parts[1]), _month_num(month)
    if not (start and end and target):
        return True
    if start <= end:
        return start <= target <= end
    return target >= start or target <= end        # range wraps across December


def open_lodges(lodges: list[Entry], month: str) -> list[Entry]:
    return [lodge for lodge in lodges if is_open_in_month(lodge.metadata.get("operational_months", ""), month)]


# --- accommodation style: only a HARD filter in the strict camping-only case --

def _accommodation_set(lodge: Entry) -> set[str]:
    raw = lodge.metadata.get("accommodation_style")
    if raw is None:
        return set()
    if isinstance(raw, str):
        return {raw.strip().lower()} if raw.strip() else set()
    return {str(v).strip().lower() for v in raw if str(v).strip()}


def matching_accommodation(lodges: list[Entry], styles: list[AccommodationStyle]) -> list[Entry]:
    """Accommodation is mostly a SOFT preference (left to the matcher/LLM). It becomes a HARD
    filter only when the traveller picks CAMPING AND NOTHING ELSE — then a lodge-only property is
    genuinely wrong for them. Even then we keep lodges with no `accommodation_style` recorded
    (unknown data must not silently drop a real option, same principle as the season filter)."""
    if styles != [AccommodationStyle.camping]:
        return list(lodges)                      # no preference, or a mix → don't hard-filter
    targets = accommodation_targets(styles)      # {camping, rest-camp}
    out = []
    for lodge in lodges:
        styles_here = _accommodation_set(lodge)
        if not styles_here or styles_here & targets:
            out.append(lodge)
    return out


# --- everything together --------------------------------------------------

def apply_hard_filters(db: Database, profile: TravelerProfile) -> Database:
    """Run the hard filters over the lodges and return a new Database. Areas and experiences pass
    through unchanged (areas are ranked, not filtered — the circuit needs the full geography)."""
    lodges = accessible_lodges(db.lodges, profile.travel_mode)
    lodges = affordable_lodges(lodges, profile.budget_per_person_per_day_usd)
    lodges = open_lodges(lodges, profile.travel_month)
    lodges = matching_accommodation(lodges, profile.accommodation_style)
    return Database(areas=db.areas, lodges=lodges, experiences=db.experiences)
