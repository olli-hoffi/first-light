"""
Regression: the prompt must NOT scale with the whole lodge inventory.

When the vault grew from ~55 to 600+ lodges, build_prompt dumped EVERY filtered lodge into the
user prompt (~112k-164k tokens). That blew past the local model's num_ctx (32k), so Ollama
SILENTLY truncated the prompt and the model returned a degenerate circuit ("Namibia", 14 nights).

The fix: only lodges for the candidate areas the model actually sees go into the prompt, so the
prompt size is bounded by the trip's geography, not by how big the vault gets.
"""
from fyn.schema import TravelerProfile, TravelParty, TravelMode, Interest
from fyn.data_loader import Database, Entry
from fyn.prompt_builder import build_prompt, MAX_PROMPT_LODGES

PROFILE = TravelerProfile(
    trip_duration_days=14, travel_month="August", travel_party=TravelParty.couple,
    budget_per_person_per_day_usd=600, travel_mode=TravelMode.self_drive,
    primary_interest=[Interest.wildlife],
)

# Three real candidate areas the model can pick from.
AREAS = [
    Entry(name=n, kind="area", metadata={"zone": "north", "primary_draw": "wildlife"},
          body="An area.", source="test/areas")
    for n in ("Etosha National Park", "Sossusvlei", "Swakopmund")
]

def _lodge(name, area_value):
    # Each lodge carries a ~500-char body, so a big inventory genuinely bloats the prompt.
    return Entry(name=name, kind="lodge",
                 metadata={"area": area_value, "region": area_value, "price_tier": "mid"},
                 body=("Comfortable rooms and a pool. " * 30), source="test/lodges")

# Many lodges in the candidate areas (so the hard cap must engage) + 600 that belong nowhere near
# them (so we also prove the area filter excludes the irrelevant bulk).
IN_AREA = ([_lodge(f"Etosha Camp {i}", "Etosha National Park") for i in range(50)]
           + [_lodge(f"Sossus Lodge {i}", "Sossusvlei") for i in range(50)]
           + [_lodge(f"Swakop Hotel {i}", "Swakopmund") for i in range(50)])
FAR_AWAY = [_lodge(f"Nowhere Lodge {i}", f"Faraway District {i}") for i in range(600)]

DB = Database(areas=AREAS, lodges=IN_AREA + FAR_AWAY, experiences=[])


def test_prompt_stays_under_context_budget_with_a_huge_lodge_inventory():
    _system, user = build_prompt(PROFILE, DB, max_areas=25)
    # ~28k tokens ≈ 112k chars is the ceiling that fits the local model's 32k window with headroom.
    assert len(user) < 112_000, (
        f"prompt is {len(user)} chars (~{len(user)//4} tok) — it scales with the whole lodge "
        f"inventory and will be silently truncated by Ollama (num_ctx=32768)."
    )


def test_lodge_count_is_hard_capped():
    _system, user = build_prompt(PROFILE, DB, max_areas=25)
    # one "price_tier=" per lodge block — the cap must hold no matter how many lodges qualify.
    assert user.count("price_tier=") <= MAX_PROMPT_LODGES


def test_prompt_keeps_lodges_for_the_candidate_areas():
    # Bounding size must not starve the model: lodges in the areas it can pick must still appear.
    _system, user = build_prompt(PROFILE, DB, max_areas=25)
    assert "Etosha Camp 0" in user and "Sossus Lodge 0" in user and "Swakop Hotel 0" in user


def test_far_away_lodges_are_excluded():
    _system, user = build_prompt(PROFILE, DB, max_areas=25)
    assert "Nowhere Lodge 0" not in user, "lodges unrelated to any candidate area should not be sent"


def test_output_language_is_pinned_to_english():
    # German free-text answers must not flip the whole itinerary to German.
    from fyn.prompt_builder import SYSTEM_PROMPT
    assert "English" in SYSTEM_PROMPT, "system prompt must pin the output language"
