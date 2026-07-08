"""
evals — automated quality checks over a generated Itinerary.

The schema (schema.py) proves an itinerary is well-FORMED — the right fields, the right
types. These checks prove it is well-FOUNDED — that it keeps the promises we made the model
in the system prompt:
  - the nights across the circuit add up to the trip length,
  - every recommended lodge actually exists in the database (no hallucinations),
  - the budget is respected,
  - the travel month is respected (no closed lodges),
  - there is at least one substantive honest caveat.

These are exactly the slips our small local model made (it returned 7 nights for a 9-day
trip). A human spotted them by eye; these functions catch them automatically, every run.

Every check is a PURE function: (itinerary, ...) -> EvalResult. No I/O, no LLM. Each returns
a small structured verdict instead of just True/False, so a failure tells you *what* and
*why* — useful in a report, a test, or a future web UI.
"""

import re

from pydantic import BaseModel

from fyn.schema import Itinerary, TravelerProfile
from fyn.data_loader import Database, Entry
from fyn.filters import allowed_tiers, is_open_in_month


class EvalResult(BaseModel):
    """The verdict of one check."""
    check: str       # short machine-name, e.g. "budget_respected"
    passed: bool
    detail: str      # human-readable: why it passed, or exactly what failed


class EvalReport(BaseModel):
    """All the verdicts for one itinerary, plus convenience views."""
    results: list[EvalResult]

    @property
    def passed(self) -> bool:
        """True only if every check passed."""
        return all(r.passed for r in self.results)

    @property
    def failures(self) -> list[EvalResult]:
        """Just the checks that failed (empty list = all good)."""
        return [r for r in self.results if not r.passed]


def _recommended_lodges(itinerary: Itinerary) -> list[str]:
    """The distinct lodge names the itinerary actually recommends, ignoring empty days
    and preserving first-seen order."""
    seen: list[str] = []
    for day in itinerary.days:
        if day.lodge and day.lodge not in seen:
            seen.append(day.lodge)
    return seen


def _normalize_name(name: str) -> str:
    """Canonical form for comparing lodge names. Drops any parenthetical annotation
    (e.g. '(TEST)', '(budget)'), collapses whitespace, and lowercases. This tolerates a
    model that reformats a real name, while a genuinely different name still won't match.
    Trade-off: two real lodges that differ ONLY by a parenthetical would collide — none do
    in our data, and instructing the model to copy names verbatim guards the other side."""
    without_parens = re.sub(r"\([^)]*\)", "", name)
    return " ".join(without_parens.split()).lower()


def _lodge_index(db: Database) -> dict[str, Entry]:
    """Map each lodge's normalized name -> its entry, for tolerant name lookups."""
    return {_normalize_name(lodge.name): lodge for lodge in db.lodges}


# --- the individual checks -----------------------------------------------

def check_nights_sum_to_trip(itinerary: Itinerary, profile: TravelerProfile) -> EvalResult:
    """The system prompt instructs: nights across all stops add up to the trip length.
    So we hold the output to that exact rule."""
    total = sum(stop.nights for stop in itinerary.circuit)
    want = profile.trip_duration_days
    ok = total == want
    detail = f"circuit nights add up to {total}; trip is {want} days"
    if not ok:
        detail += " — they must match"
    return EvalResult(check="nights_sum_to_trip", passed=ok, detail=detail)


def check_lodges_in_database(itinerary: Itinerary, db: Database) -> EvalResult:
    """No invented lodges. Every recommended lodge name must exist in the database.
    This is the honesty check — the brand promise is no hallucinated places."""
    known = set(_lodge_index(db))      # the normalized lodge names
    invented = [name for name in _recommended_lodges(itinerary)
                if _normalize_name(name) not in known]
    ok = not invented
    detail = ("every recommended lodge exists in the database" if ok
              else f"NOT in the database (possible hallucination): {invented}")
    return EvalResult(check="lodges_in_database", passed=ok, detail=detail)


def check_budget_respected(itinerary: Itinerary, db: Database, profile: TravelerProfile) -> EvalResult:
    """Every recommended lodge sits within the price tiers the daily budget allows.
    Reuses the same allowed_tiers() rule the hard filter used, so filter and eval agree."""
    allowed = allowed_tiers(profile.budget_per_person_per_day_usd)
    index = _lodge_index(db)
    over_budget: list[str] = []
    for name in _recommended_lodges(itinerary):
        lodge = index.get(_normalize_name(name))
        if lodge is None:
            continue  # not in DB -> that's the lodges_in_database check's job, not ours
        tier = lodge.metadata.get("price_tier")
        if tier not in allowed:
            over_budget.append(f"{name} ({tier})")
    ok = not over_budget
    detail = (f"all lodges within allowed tiers {sorted(allowed)}" if ok
              else f"over budget (allowed tiers {sorted(allowed)}): {over_budget}")
    return EvalResult(check="budget_respected", passed=ok, detail=detail)


def check_season_respected(itinerary: Itinerary, db: Database, profile: TravelerProfile) -> EvalResult:
    """Every recommended lodge is open in the traveler's month.
    Reuses is_open_in_month() so filter and eval use one definition of 'open'."""
    index = _lodge_index(db)
    closed: list[str] = []
    for name in _recommended_lodges(itinerary):
        lodge = index.get(_normalize_name(name))
        if lodge is None:
            continue
        months = lodge.metadata.get("operational_months", "")
        if not is_open_in_month(months, profile.travel_month):
            closed.append(f"{name} (open: {months})")
    ok = not closed
    detail = (f"all lodges open in {profile.travel_month}" if ok
              else f"closed in {profile.travel_month}: {closed}")
    return EvalResult(check="season_respected", passed=ok, detail=detail)


def check_caveat_present(itinerary: Itinerary) -> EvalResult:
    """At least one honest caveat with real content. The schema already forces the list to
    be non-empty; this goes further and rejects a blank/whitespace-only 'caveat', which would
    satisfy the schema but break the brand promise."""
    substantive = [c for c in itinerary.honest_caveats if c and c.strip()]
    ok = len(substantive) >= 1
    detail = (f"{len(substantive)} substantive honest caveat(s)" if ok
              else "no substantive honest caveat (the brand requires at least one)")
    return EvalResult(check="caveat_present", passed=ok, detail=detail)


# --- the aggregate --------------------------------------------------------

def evaluate(itinerary: Itinerary, db: Database, profile: TravelerProfile) -> EvalReport:
    """Run every check over one itinerary and collect the verdicts into a report."""
    return EvalReport(results=[
        check_nights_sum_to_trip(itinerary, profile),
        check_lodges_in_database(itinerary, db),
        check_budget_respected(itinerary, db, profile),
        check_season_respected(itinerary, db, profile),
        check_caveat_present(itinerary),
    ])


def format_report(report: EvalReport) -> str:
    """A short, readable pass/fail summary for the console (used by the demo).
    Plain text markers, no emoji — this is a developer tool, not brand content."""
    lines = ["ALL CHECKS PASSED" if report.passed else "SOME CHECKS FAILED"]
    for r in report.results:
        mark = "PASS" if r.passed else "FAIL"
        lines.append(f"  [{mark}] {r.check}: {r.detail}")
    return "\n".join(lines)
