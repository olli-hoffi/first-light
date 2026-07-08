"""
costs — "the budget, real" (Survey/Survey-v4-Redesign.md §12, item 11).

The report ends with one honest budget table per person, in EUR:

  - per stop: nights x the vault's bed range, converted from USD to EUR;
  - a fuel estimate from the REAL route km (self-drive / mix only);
  - the one-offs the traveller knowingly kept (R3b `budget_acknowledged`);
  - the total range, checked against the stated budget with a plain verdict.

House standard: real numbers, not adjectives. Where the vault has no bed figure
for a stop we say so (the stop is counted in `unknown_stays` and left OUT of the
total) rather than guessing — the same no-hallucination discipline as the rest
of the engine. Everything is per person; bed ranges arrive as USD per person per
night and are converted with EUR = USD / EUR_TO_USD (the rate lives in schema.py,
so the whole engine converts one way, in one place).
"""

from fyn.schema import TravelerProfile, EUR_TO_USD


# --- Module constants ----------------------------------------------------
# Indicative one-off floors used by the R3b guardrail and this table. These are
# per-person activity prices in EUR; an acknowledged key with no entry here is
# silently dropped (we don't invent a number).
ONE_OFF_PRICES_EUR = {
    "balloon": 420,           # [ASSUMPTION], verify — Sossusvlei sunrise balloon, per person
    "rhino_tracking": 180,    # [ASSUMPTION], verify — Damaraland rhino tracking, per person
    "sandwich_harbour": 150,  # [ASSUMPTION], verify — Sandwich Harbour 4x4 day, per person
    "marine_cruise": 60,      # [ASSUMPTION], verify — Walvis Bay marine cruise, per person
    "canyon_trail": 120,      # [ASSUMPTION], verify — Fish River Canyon trail permit, per person
}

FUEL_L_PER_100KM = 11.0      # [ASSUMPTION], verify — mid-size 4x4 on mixed tar/gravel
FUEL_EUR_PER_L = 1.60        # [ASSUMPTION], verify — Namibian pump price, EUR equivalent
PARTY_SHARES_FUEL = 2        # [ASSUMPTION], verify — fuel is per vehicle; assume two people share unless solo


# --- Helpers -------------------------------------------------------------

def _usd_to_eur(usd: float) -> float:
    """USD -> EUR. The survey thinks in euros; the vault stores USD per night."""
    return usd / EUR_TO_USD


def _drives(travel_mode) -> bool:
    """True when the traveller pays their own fuel (self-drive or a mixed trip).

    Accepts the TravelMode enum or its string value. Guided and fly-in trips fold
    transport into the package price, so there's no separate fuel line for them.
    """
    mode = getattr(travel_mode, "value", travel_mode)
    return mode in ("self-drive", "mix")


def _is_solo(travel_party) -> bool:
    party = getattr(travel_party, "value", travel_party)
    return party == "solo"


# --- Public API ----------------------------------------------------------

def budget_table(stops: list[dict], total_km: float, profile: TravelerProfile,
                 budget_total_eur: int | None) -> dict:
    """Build the per-person budget table (all figures EUR).

    stops:  [{"area": str, "nights": int, "range": {"from": int, "to": int} | None}]
            where `range` is USD per person per night, or None when the vault has
            no bed figure for that area.
    total_km: the route's real driving distance (from legs.build_route).
    budget_total_eur: the traveller's stated total budget per person, or None.

    Returns the dict documented in the module/spec: rows, fuel_eur, one_offs,
    total_from / total_to, unknown_stays, budget_eur, verdict.
    """
    rows: list[dict] = []
    stay_from_total = 0
    stay_to_total = 0
    unknown_stays = 0

    for stop in stops:
        rng = stop.get("range")
        nights = stop.get("nights", 0)
        if rng is None:
            # Honesty: no vault figure. Show the stop, count it, add nothing.
            rows.append({
                "area": stop.get("area"),
                "nights": nights,
                "stay_from": None,
                "stay_to": None,
            })
            unknown_stays += 1
            continue

        # EUR per night (float), times nights, rounded once — most accurate, and
        # the rounded row int is exactly what the report shows and what we total.
        stay_from = round(nights * _usd_to_eur(rng["from"]))
        stay_to = round(nights * _usd_to_eur(rng["to"]))
        rows.append({
            "area": stop.get("area"),
            "nights": nights,
            "stay_from": stay_from,
            "stay_to": stay_to,
        })
        stay_from_total += stay_from
        stay_to_total += stay_to

    # Fuel: only self-drive / mix carry it. Per vehicle, split unless solo.
    fuel_eur: int | None = None
    if _drives(profile.travel_mode):
        shares = 1 if _is_solo(profile.travel_party) else PARTY_SHARES_FUEL
        litres = total_km * FUEL_L_PER_100KM / 100
        fuel_eur = round(litres * FUEL_EUR_PER_L / shares)

    # One-offs the traveller knowingly kept; unknown keys are dropped, order kept.
    one_offs = [
        {"key": key, "eur": ONE_OFF_PRICES_EUR[key]}
        for key in profile.budget_acknowledged
        if key in ONE_OFF_PRICES_EUR
    ]
    one_offs_total = sum(item["eur"] for item in one_offs)

    extras = (fuel_eur or 0) + one_offs_total
    total_from = stay_from_total + extras
    total_to = stay_to_total + extras

    verdict = _verdict(total_from, total_to, budget_total_eur)

    return {
        "rows": rows,
        "fuel_eur": fuel_eur,
        "one_offs": one_offs,
        "total_from": total_from,
        "total_to": total_to,
        "unknown_stays": unknown_stays,
        "budget_eur": budget_total_eur,
        "verdict": verdict,
    }


def _verdict(total_from: int, total_to: int, budget: int | None) -> str:
    """Plain-language read on the range vs the budget.

    The warning in the report never shames: 'tight' means the budget lands inside
    the plausible range, not that the trip is impossible. Boundaries favour the
    traveller — a budget exactly equal to the top of the range still reads
    'within'.
    """
    if budget is None:
        return "unknown"
    if total_to <= budget:
        return "within"
    if total_from <= budget:          # budget < total_to, but covers the floor
        return "tight"
    return "over"                     # budget < total_from
