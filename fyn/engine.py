"""
engine — the conductor. It ties the whole recommendation together:

    profile + database
        -> apply the hard filters (drop impossible lodges)
        -> build the prompt
        -> ask the LLM backend to generate
        -> validate the reply into an Itinerary (retry once if it doesn't fit)

It does NOT know or care whether the backend is local Ollama or cloud Claude — that's the
point of the swappable backend.
"""

from pydantic import ValidationError

from fyn.schema import TravelerProfile, Itinerary
from fyn.data_loader import Database
from fyn.filters import apply_hard_filters
from fyn.prompt_builder import build_prompt
from fyn.llm import LLMBackend, OllamaBackend
from fyn.routing import reorder_itinerary
from fyn.lodging import assign_lodges


def recommend(profile: TravelerProfile, db: Database, backend: LLMBackend | None = None,
              max_areas: int | None = None) -> Itinerary:
    """Produce a validated Itinerary for this traveler. `backend` defaults to local Ollama;
    pass a different backend (e.g. a fake one in tests, or Claude later) to swap providers.
    `max_areas` caps how many (best-matched) areas go into the prompt — set it for a local model
    so the prompt fits its context window; leave None for a large-context cloud model."""
    backend = backend or OllamaBackend()

    filtered = apply_hard_filters(db, profile)
    system, user = build_prompt(profile, filtered, max_areas=max_areas)
    schema = Itinerary.model_json_schema()

    last_error: Exception | None = None
    for attempt in range(2):
        nudge = "" if attempt == 0 else (
            "\n\nIMPORTANT: your previous reply was not valid. Return ONLY JSON that matches the schema."
        )
        raw = backend.generate(system, user + nudge, schema)
        try:
            itinerary = Itinerary.model_validate_json(raw)   # parse + validate in one step
            # Geography is a fact, not the model's call: reorder the circuit into a sane
            # Windhoek loop so we never show a zig-zag route, regardless of the model.
            itinerary = reorder_itinerary(itinerary, db)
            # Guarantee a real bed every night (keep the model's valid picks, fill the rest).
            return assign_lodges(itinerary, filtered, db, profile)
        except (ValidationError, ValueError) as exc:     # ValueError covers malformed JSON
            last_error = exc

    raise ValueError(f"The model did not return a valid Itinerary after 2 attempts: {last_error}")
