"""
prompt_builder — turn a traveler profile + the (already filtered) database into the two
messages we send the LLM: a SYSTEM prompt (the rules and voice) and a USER prompt (the data).

Keeping this separate from the LLM call means we can read, tweak, and test the exact wording
without touching anything else — separation of concerns again.
"""

from fyn.schema import TravelerProfile
from fyn.data_loader import Database, Entry
from fyn.matching import rank_areas, relevant_experiences
from fyn.lodging import _match_score, _rating   # reuse the engine's lodge↔area association

# Hard ceiling on lodges sent to the model. The model picks one lodge per stop and assign_lodges
# refines that deterministically afterward, so a generous candidate set is plenty — and this keeps
# the prompt bounded no matter how large the vault's lodge inventory grows. We spread the budget a
# few lodges per candidate area (best-match areas first) so no likely stop is left without lodging.
MAX_PROMPT_LODGES = 60
MAX_LODGES_PER_AREA = 6


SYSTEM_PROMPT = """You are a knowledgeable, honest Namibian field guide acting as a travel \
advisor for "First Light". You design a personalised itinerary for one traveler.

Rules you MUST follow:
- Recommend ONLY areas, lodges and experiences that appear in the DATABASE below. Never invent \
a lodge, a price, or a place. If nothing in the database fits a need, say so honestly in the caveats.
- Use each lodge, area and experience name EXACTLY as written in the database — copy it verbatim. \
Do not reformat it, translate it, or append labels (such as the price tier).
- Build a geographically sensible circuit, and make the nights across all stops add up to the \
traveler's total trip length.
- Every circuit stop must be a SPECIFIC place you can stay at or beside — a park, town, reserve, \
or named area with lodges. Never use a broad administrative Region (e.g. "Kunene Region") as a \
stop; a region is context, not a destination. Do not repeat the same place as two separate stops.
- The AREAS are listed BEST-MATCH FIRST (each carries a `match=` score for this traveler's \
interests and trip character). Prefer the higher-scoring areas, but use geography and pace to \
decide the final route — a perfect-match area that's a long detour may not be worth it.
- Respect the traveler's budget, party, travel month and travel mode.
- ALWAYS include at least one honest caveat: what this trip will NOT include, or a real trade-off. \
You are an honest guide, not a salesperson.
- For EACH circuit stop, write a `summary`: one or two sentences on why THIS place fits THIS \
traveller, grounded in the area's data and the traveller's interests. Specific, not generic.
- For EACH day, give TWO or THREE `activity_options`, each with a short `mood` label so the \
traveller can choose by energy on the day. Use labels like "Active", "Easy", "Cultural", \
"After dark", "Scenic". Draw the activities from the area's `activities_available` and the \
relevant experiences. Do not pad with filler — two strong options beat three weak ones.
- Write in a dry, specific, knowledgeable voice. No marketing fluff, no generic superlatives.
- Write ALL output in English, regardless of the language of the traveller's free-text answers.

Return your answer as JSON matching the provided schema exactly. Output nothing except the JSON."""


# The decision-relevant frontmatter the model needs to assemble a circuit. The vault carries far
# more per note (long prose like conservation_context, plus vault bookkeeping); dumping all of it
# for 200+ areas blew the prompt past 200k tokens. We send only what matters for the choice.
_PROMPT_FIELDS = [
    "zone", "region", "primary_draw", "secondary_draw", "best_season", "avoid_season",
    "operational_months", "road_access", "access", "price_tier", "accommodation_style",
    "connects_to", "min_recommended_nights", "ideal_nights", "distance_from_windhoek",
    "landscape_type", "activities_available", "wildlife_highlights", "traveler_fit", "good_for",
    "budget_range_per_night_usd", "family_min_age", "disconnect_signals", "conservation_model",
    "community_owned", "area",
]
# For a zero-match area we keep only enough to know it exists and how it connects.
_PROMPT_FIELDS_MIN = ["zone", "primary_draw", "best_season", "road_access", "connects_to"]


def profile_constraints(profile: TravelerProfile) -> list[str]:
    """Survey v4: structural answers become explicit constraints the model must respect,
    instead of hoping it notices them inside the profile JSON. Pure function, testable."""
    out: list[str] = []
    if profile.region_focus == "south":
        out.append("Keep the whole circuit south of Windhoek plus the central coast; "
                   "do NOT include Etosha or the far north.")
    elif profile.region_focus == "north":
        out.append("Keep the whole circuit north of Windhoek (Etosha, Damaraland, the "
                   "northwest); do NOT include Sossusvlei or the deep south.")
    if profile.max_drive_hours in ("3", "4-5"):
        cap = "3" if profile.max_drive_hours == "3" else "5"
        out.append(f"No single driving day may exceed about {cap} hours; "
                   "split long legs with an overnight stop.")
    if profile.road_comfort == "tar_2wd":
        out.append("The traveller drives a normal 2WD: avoid 4WD-required areas entirely "
                   "and warn about long corrugated gravel.")
    if (profile.pace_preference or "") == "base-and-explore":
        out.append("Prefer fewer stops with 3+ nights each over one-night stands.")
    if profile.wildlife_species:
        out.append("Wish-list species: " + ", ".join(profile.wildlife_species) + ". "
                   "Route and activities should give each a real chance, and the caveats "
                   "must give honest odds for the long shots.")
    if profile.wildlife_freetext:
        out.append(f"The traveller also asked to see: {profile.wildlife_freetext}. If "
                   "Namibia cannot honestly deliver it, say so in the caveats (dry, "
                   "factual, kind).")
    if profile.dates_flexible:
        out.append("The dates are flexible: if a different month clearly serves these "
                   "wishes better, name the better window in the caveats.")
    if "malaria_free" in (profile.party_notes or []):
        out.append("Keep the route out of the malaria zones (the Zambezi strip and the "
                   "far northeast); the centre, coast and south are fine.")
    if profile.zambezi_choice == "add_strip":
        out.append("Include the Zambezi strip as its own chapter; the wish-list species "
                   "need it.")
    elif profile.zambezi_choice == "skip_strip":
        out.append("Do NOT route into the Zambezi strip; note honestly in the caveats "
                   "which wishes that parks for a future trip.")
    return out


def is_circuit_candidate(entry: Entry) -> bool:
    """A stop must be a specific, stayable place — not a broad administrative region.

    We key off the source folder, not `type`: the vault tags both the official
    administrative regions (Kunene Region, Erongo Region…) AND legitimate tourist
    areas like Damaraland and Kaokoland as `type: region`, but only the former live
    in the "Regions of Namibia" folder. Those stay in the database (for coordinate
    and context lookups) but are never offered to the model as circuit stops."""
    return "Regions of Namibia" not in (entry.source or "")


def _entry_block(entry: Entry, max_body: int = 500, match: float | None = None) -> str:
    """A compact text block for one entry: its decision-relevant fields, then a trimmed snippet of
    prose. We keep it short so the call stays fast and inside context.
    `match` (when given) is the draw-space fit score, surfaced so the model can prefer better fits."""
    keys = _PROMPT_FIELDS_MIN if match == 0 else _PROMPT_FIELDS
    meta = ", ".join(f"{k}={entry.metadata[k]}" for k in keys if k in entry.metadata)
    body = " ".join(entry.body.split())[:max_body]   # collapse whitespace, then trim
    head = f"### {entry.name}" + (f"  (match={match:g})" if match is not None else "")
    return f"{head}\n{meta}\nNotes: {body}"


def build_prompt(profile: TravelerProfile, db: Database, max_areas: int | None = None) -> tuple[str, str]:
    """Return (system_prompt, user_prompt). Areas are ordered best-match-first by the draw-space
    matcher so the model leads with the areas that actually fit this traveller.

    `max_areas` caps how many areas are sent. None = all of them (the default; right for a
    large-context cloud model). A small cap (e.g. 30) keeps the prompt inside a local model's
    context window — without it, a 200+ area vault would be silently TRUNCATED by the backend.
    The cap keeps the highest-scoring areas, so the cut is the worst matches, never the best."""
    parts: list[str] = ["## TRAVELER PROFILE", profile.model_dump_json(indent=2)]

    # v4: structural answers as explicit constraints (region focus, drive caps, wish list).
    constraints = profile_constraints(profile)
    if constraints:
        parts.append("\n## HARD CONSTRAINTS FOR THIS TRAVELLER")
        parts += [f"- {c}" for c in constraints]

    parts.append("\n## DATABASE")

    # Areas best-match-first. A zero-match area gets only a short snippet — that keeps the prompt
    # from ballooning now that the real vault has 200+ areas, while the areas that actually fit
    # this traveller keep their full context.
    candidates = [a for a in db.areas if is_circuit_candidate(a)]
    ranked = rank_areas(candidates, profile)
    dropped = 0
    if max_areas is not None and len(ranked) > max_areas:
        dropped = len(ranked) - max_areas
        ranked = ranked[:max_areas]
    header = "\n### AREAS (best match first"
    header += f"; showing top {max_areas} of {max_areas + dropped})" if dropped else ")"
    parts.append(header)
    parts += [_entry_block(a, max_body=(500 if score > 0 else 140), match=score)
              for a, score in ranked]

    # Only send lodges for the areas the model can actually pick. Dumping the WHOLE filtered
    # inventory (600+ lodges once the vault grew) blew the prompt past num_ctx and Ollama silently
    # truncated it. We match lodges to the candidate areas with the SAME scorer assign_lodges uses.
    # Allocate the budget PER AREA (best-match areas first) so every likely stop keeps some lodging
    # rather than a global top-N starving whole areas — and cap the total so size is bounded by
    # geography, never by vault size.
    lodges: list[Entry] = []
    seen: set[int] = set()
    for area, _score in ranked:
        if len(lodges) >= MAX_PROMPT_LODGES:
            break
        matches = [l for l in db.lodges if id(l) not in seen and _match_score(area.name, l) > 0]
        matches.sort(key=_rating, reverse=True)
        for l in matches[:MAX_LODGES_PER_AREA]:
            if len(lodges) >= MAX_PROMPT_LODGES:
                break
            lodges.append(l)
            seen.add(id(l))

    parts.append("\n### AVAILABLE LODGES (the ONLY lodges you may recommend)")
    # A lodge is a pick-list entry: its decision fields (area, tier, access, season) are in the
    # metadata line, so a short prose snippet is enough — keeps the lodge section compact.
    parts += [_entry_block(l, max_body=200) for l in lodges] if lodges else ["(none available for this traveler)"]

    parts.append("\n### EXPERIENCES (relevant to the chosen interests)")
    exps = relevant_experiences(db.experiences, profile)
    parts += [_entry_block(e, max_body=300) for e in exps] if exps else ["(none)"]

    return SYSTEM_PROMPT, "\n".join(parts)
