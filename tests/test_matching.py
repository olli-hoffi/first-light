"""
Tests for the soft-match layer (matching.py): weighted draw-space scoring + accommodation
expansion. These are pure functions, so we build tiny Entries and assert the score arithmetic
and the ranking order directly.
"""

from fyn.schema import (
    TravelerProfile, AccommodationStyle, TripCharacter,
)
from fyn.data_loader import Entry
from fyn.matching import score_area, rank_areas, accommodation_targets


def _area(name, **meta) -> Entry:
    return Entry(name=name, kind="area", metadata=meta, body=f"{name} notes", source="test")


def _profile(**over) -> TravelerProfile:
    base = dict(
        trip_duration_days=7, travel_month="August", travel_party="couple",
        budget_per_person_per_day_usd=300, travel_mode="self-drive",
        primary_interest=["wildlife"],
    )
    base.update(over)
    return TravelerProfile(**base)


# --- the weighting -------------------------------------------------------

def test_primary_draw_outweighs_secondary():
    primary = _area("A", primary_draw="wildlife")
    secondary = _area("B", primary_draw="landscape", secondary_draw=["wildlife"])
    p = _profile(primary_interest=["wildlife"])
    assert score_area(primary, p) == 3
    assert score_area(secondary, p) == 2


def test_corroborating_evidence_adds_one():
    # No primary/secondary wildlife, but a wildlife_highlights field mentions it.
    area = _area("C", primary_draw="landscape", wildlife_highlights=["wildlife sightings"])
    p = _profile(primary_interest=["wildlife"])
    assert score_area(area, p) == 1


def test_no_overlap_scores_zero():
    area = _area("D", primary_draw="culture")
    p = _profile(primary_interest=["stargazing"])
    assert score_area(area, p) == 0


def test_disconnect_modifier_boosts_offgrid_notes():
    area = _area("E", primary_draw="wildlife", disconnect_signals=["off-grid", "remote"])
    plain = _profile(primary_interest=["wildlife"])
    keen = _profile(primary_interest=["wildlife"], trip_character=[TripCharacter.disconnect])
    assert score_area(area, keen) == score_area(area, plain) + 1


def test_conservation_modifier_boosts_community_owned():
    area = _area("F", primary_draw="wildlife", community_owned=True)
    keen = _profile(primary_interest=["wildlife"], trip_character=[TripCharacter.conservation])
    assert score_area(area, keen) == 3 + 1


def test_landscape_type_overlap_counts():
    area = _area("G", primary_draw="landscape", landscape_type=["dunes", "mountain"])
    p = _profile(primary_interest=["landscape"], landscape_types=["dunes"])
    # 3 (primary) + 1 (one landscape_type overlap)
    assert score_area(area, p) == 4


def test_rank_orders_best_first():
    areas = [
        _area("weak", primary_draw="culture"),
        _area("strong", primary_draw="wildlife"),
        _area("mid", primary_draw="landscape", secondary_draw=["wildlife"]),
    ]
    p = _profile(primary_interest=["wildlife"])
    ordered = [e.name for e, _ in rank_areas(areas, p)]
    assert ordered == ["strong", "mid", "weak"]


# --- accommodation expansion ---------------------------------------------

def _wnote(name, draw="wildlife", body="", **meta):
    meta["primary_draw"] = draw
    return Entry(name=name, kind="area", metadata=meta, body=body, source="t")


def test_personalize_rare_desert_adapted_boosts_desert_note():
    desert = _wnote("Damaraland", wildlife_highlights=["desert elephant", "black rhino"], zone="west")
    plain = _wnote("Etosha", wildlife_highlights=["lion", "zebra"], zone="north")
    base = _profile(primary_interest=["wildlife"])
    keen = _profile(primary_interest=["wildlife"], wildlife_priority="rare_desert_adapted")
    # the desert note gains the boost; the plain one doesn't
    assert score_area(desert, keen) == score_area(desert, base) + 0.6
    assert score_area(plain, keen) == score_area(plain, base)


def test_personalize_cultural_himba_boosts_kaokoland():
    note = _wnote("Epupa", draw="culture", body="A Himba region in Kaokoland.")
    base = _profile(primary_interest=["culture"])
    keen = _profile(primary_interest=["culture"], cultural_interests=["himba"])
    assert score_area(note, keen) == score_area(note, base) + 0.6


def test_personalize_is_capped():
    # A note matching many cue groups still can't exceed the cap above its draw score.
    # (Cap raised 2.0 -> 3.0 in Survey v4: species-grade cues earn a bigger say.)
    note = _wnote("Everything", draw="wildlife",
                  wildlife_highlights=["desert elephant", "rhino"],
                  activities_available=["hiking trail", "kayak", "rock art walk"],
                  body="german colonial ghost town, dunes, wetland flamingo, dark sky")
    base = _profile(primary_interest=["wildlife"])
    loaded = _profile(primary_interest=["wildlife"], wildlife_priority="rare_desert_adapted",
                      cultural_interests=["german_colonial"], adventure_activities=["hiking", "kayak"],
                      history_threads=["colonial"], geology_focus=["dunes"], birding_focus=["wetland"],
                      astro_level="serious")
    assert score_area(note, loaded) - score_area(note, base) <= 3.0 + 1e-9


# --- v4: season term -------------------------------------------------------

def test_travel_month_scores_best_and_avoid_season():
    p = _profile(primary_interest=["wildlife"], travel_month="August")
    in_season = _area("S1", primary_draw="wildlife", best_season="May–October")
    off_season = _area("S2", primary_draw="wildlife",
                       avoid_season="June–September: example prose after the range.")
    neutral = _area("S3", primary_draw="wildlife")
    assert score_area(in_season, p) == score_area(neutral, p) + 1.0
    assert score_area(off_season, p) == score_area(neutral, p) - 1.5


def test_season_term_ignores_months_outside_ranges():
    p = _profile(primary_interest=["wildlife"], travel_month="April")
    note = _area("S4", primary_draw="wildlife", best_season="May–October",
                 avoid_season="January–March: heat.")
    assert score_area(note, p) == 3


# --- v4: species wish list, sighting style, conservation depth, images -----

def test_wildlife_species_boost_areas_with_matching_cues():
    keen = _profile(primary_interest=["landscape"], wildlife_species=["cheetah"])
    base = _profile(primary_interest=["landscape"])
    okonjima = _area("Okonjima", primary_draw="wildlife",
                     wildlife_highlights=["Cheetah (AfriCat)"], landscape_type=["savanna"])
    dunes = _area("Sossusvlei", primary_draw="landscape")
    assert score_area(okonjima, keen) == score_area(okonjima, base) + 0.8
    assert score_area(dunes, keen) == score_area(dunes, base)


def test_species_boosts_have_their_own_cap():
    note = _wnote("Etosha", wildlife_highlights=["cheetah", "black rhino", "elephant", "lion"])
    base = _profile(primary_interest=["wildlife"])
    keen = _profile(primary_interest=["wildlife"],
                    wildlife_species=["cheetah", "rhino", "elephant", "lion"])
    assert abs(score_area(note, keen) - score_area(note, base) - 2.4) < 1e-9  # SPECIES_CAP


def test_sighting_style_earned_boosts_remote_tracking_notes():
    note = _wnote("Palmwag", disconnect_signals=["remote", "off-grid"],
                  activities_available=["Rhino tracking on foot"])
    base = _profile(primary_interest=["wildlife"])
    keen = _profile(primary_interest=["wildlife"], sighting_style="earned")
    assert score_area(note, keen) == score_area(note, base) + 0.6


def test_conservation_depth_committed_boosts_community_owned():
    note = _wnote("Grootberg", draw="culture", community_owned=True)
    base = _profile(primary_interest=["culture"])
    keen = _profile(primary_interest=["culture"], conservation_depth="committed")
    assert score_area(note, keen) == score_area(note, base) + 1.5


def test_landscape_images_map_to_named_places():
    note = Entry(name="Namib", kind="area", metadata={"primary_draw": "landscape"},
                 body="The dunes of Sossusvlei and Deadvlei at first light.", source="t")
    base = _profile(primary_interest=["landscape"])
    keen = _profile(primary_interest=["landscape"], landscape_images=["sossusvlei"])
    assert score_area(note, keen) == score_area(note, base) + 0.6


# --- v4: road-comfort honesty ----------------------------------------------

def test_tar_2wd_penalizes_4wd_required_areas():
    rough = _area("Kaokoland", primary_draw="wildlife", road_access="4WD-required")
    soft = _area("Kaokoland2", primary_draw="wildlife", road_access="4WD-recommended")
    base = _profile(primary_interest=["wildlife"])
    careful = _profile(primary_interest=["wildlife"], road_comfort="tar_2wd")
    happy = _profile(primary_interest=["wildlife"], road_comfort="gravel_4x4")
    assert score_area(rough, careful) == score_area(rough, base) - 2.5
    assert score_area(soft, careful) == score_area(soft, base) - 1.0
    assert score_area(rough, happy) == score_area(rough, base)


def test_no_branch_answers_leaves_score_unchanged():
    note = _wnote("X", wildlife_highlights=["desert elephant"])
    p = _profile(primary_interest=["wildlife"])     # no branch answers
    assert score_area(note, p) == 3                  # pure draw score, no personalization


# --- v4: branch answers select experiences, not just areas ------------------

def _exp(name, draw, body=""):
    return Entry(name=name, kind="experience", metadata={"primary_draw": draw},
                 body=body, source="t")


def test_species_wishes_keep_matching_experiences():
    from fyn.matching import relevant_experiences
    dunes_walk = _exp("Dune walk", "landscape")
    rhino_track = _exp("Rhino tracking", "wildlife", body="Track black rhino on foot at Palmwag.")
    base = _profile(primary_interest=["landscape"])
    keen = _profile(primary_interest=["landscape"], wildlife_species=["rhino"])
    assert rhino_track not in relevant_experiences([dunes_walk, rhino_track], base)
    assert rhino_track in relevant_experiences([dunes_walk, rhino_track], keen)


def test_birding_focus_and_food_interest_keep_experiences():
    from fyn.matching import relevant_experiences
    dunes_walk = _exp("Dune walk", "landscape")
    raptor_hide = _exp("Raptor hide morning", "birdwatching", body="Raptors over the cliffs.")
    kapana = _exp("Kapana lunch", "culture", body="Kapana at the open market.")
    base = _profile(primary_interest=["landscape"])
    birder = _profile(primary_interest=["landscape"], birding_focus=["raptors"])
    foodie = _profile(primary_interest=["landscape"], food_interest=True)
    pool = [dunes_walk, raptor_hide, kapana]
    assert raptor_hide not in relevant_experiences(pool, base)
    assert raptor_hide in relevant_experiences(pool, birder)
    assert kapana in relevant_experiences(pool, foodie)


def test_accommodation_targets_expand():
    assert accommodation_targets([AccommodationStyle.camping]) == {"camping", "rest-camp"}
    both = accommodation_targets([AccommodationStyle.camping, AccommodationStyle.lodge])
    assert both == {"camping", "rest-camp", "lodge", "tented-camp", "hotel"}
    assert accommodation_targets([]) == set()
