"""
runner — run a batch of traveler profiles through the FULL engine and score each result.

The unit tests proved each piece in isolation; this is the acceptance / integration harness that
proves the WHOLE pipeline works for several real-shaped travelers at once:

    load -> filter -> build prompt -> model -> validate -> EVAL -> render

Because the live model is non-deterministic, the harness deliberately does NOT assert an exact
itinerary. It runs the pipeline and lets the evals (Increment 6) score the real output, so we get
an honest scorecard instead of a brittle pass/fail. The backend is injectable (the same swappable
seam as the engine), so this one harness serves three jobs:
  - the live acceptance run against local Ollama,
  - deterministic tests with a FakeBackend, and
  - a regression baseline to re-run against Claude later and compare scorecards.

Note on which database to pass: we hand the FULL database to both recommend() and evaluate().
recommend() filters it internally before prompting; evaluate() needs the full set so it can look
up a lodge's real tier/season. That keeps the verdicts honest — a made-up name fails
`lodges_in_database`, while a real-but-filtered-out lodge fails `budget_respected`/`season_respected`.
"""

from pydantic import BaseModel

from fyn.schema import TravelerProfile, Itinerary
from fyn.data_loader import Database
from fyn.engine import recommend
from fyn.evals import evaluate, EvalReport
from fyn.llm import LLMBackend


class ProfileResult(BaseModel):
    """The end-to-end outcome for one traveler: either an itinerary + its eval report,
    or an `error` string if the pipeline failed for that profile."""
    label: str
    profile: TravelerProfile
    itinerary: Itinerary | None = None
    report: EvalReport | None = None
    error: str | None = None

    @property
    def ok(self) -> bool:
        """True only if we got a valid itinerary AND every eval passed."""
        return self.report is not None and self.report.passed


def run_profile(label: str, profile: TravelerProfile, db: Database,
                backend: LLMBackend | None = None, max_areas: int | None = None) -> ProfileResult:
    """Run ONE profile end-to-end. Never raises: any pipeline failure is captured in `error`,
    so a single bad profile can't abort a whole batch. `max_areas` caps prompt areas (set it for
    a local model so the prompt fits its context window)."""
    try:
        itinerary = recommend(profile, db, backend=backend, max_areas=max_areas)
    except Exception as exc:  # broad on purpose — a harness records failures, it doesn't crash
        return ProfileResult(label=label, profile=profile, error=str(exc))
    report = evaluate(itinerary, db, profile)
    return ProfileResult(label=label, profile=profile, itinerary=itinerary, report=report)


def run_profiles(labeled_profiles: list[tuple[str, TravelerProfile]], db: Database,
                 backend: LLMBackend | None = None, max_areas: int | None = None) -> list[ProfileResult]:
    """Run several (label, profile) pairs end-to-end; one result each, order preserved."""
    return [run_profile(label, profile, db, backend=backend, max_areas=max_areas)
            for label, profile in labeled_profiles]


def format_scorecard(results: list[ProfileResult]) -> str:
    """A compact, human-readable scorecard across all results, with each failure spelled out."""
    passed = sum(1 for r in results if r.ok)
    lines = [f"SCORECARD — {passed}/{len(results)} profiles passed every check", ""]
    for r in results:
        if r.error is not None:
            lines.append(f"- {r.label}: ERROR — {r.error}")
            continue
        checks_passed = sum(1 for c in r.report.results if c.passed)
        verdict = "PASS" if r.report.passed else "FAIL"
        lines.append(f"- {r.label}: [{verdict}] {checks_passed}/{len(r.report.results)} checks")
        for c in r.report.failures:
            lines.append(f"    - failed {c.check}: {c.detail}")
    return "\n".join(lines)
