"""
The pre-departure checklist (report §12.6 + §12.7), built rule-by-rule from the
profile and the route's zones. The AA facts (§13) are the factual basis and must
survive verbatim; these tests pin the rules, not the prose.
"""

from fyn.prep import checklist
from fyn.schema import TravelerProfile


def make_profile(**overrides) -> TravelerProfile:
    """A minimal valid core profile, self-drive by default; overrides patch it."""
    base = dict(
        trip_duration_days=8,
        travel_month="August",
        travel_party="couple",
        budget_per_person_per_day_usd=250,
        travel_mode="self-drive",
        primary_interest=["wildlife"],
    )
    base.update(overrides)
    return TravelerProfile(**base)


def titles(items):
    return [it["title"] for it in items]


def joined_text(items):
    """All titles + bodies lowercased, for substring assertions on content."""
    return " ".join((it["title"] + " " + it["body"]) for it in items).lower()


# --- The always-on items -------------------------------------------------

def test_everyone_gets_the_baseline_items():
    items = checklist(make_profile(travel_mode="guided"), stop_zones=["windhoek"])
    text = joined_text(items)
    assert "visa" in text or "e-visa" in text
    assert "passport" in text
    assert "n$5,000" in text or "n$5000" in text  # cash declaration
    assert "cites" in text
    assert "insurance" in text and "evacuation" in text


def test_every_item_has_three_nonempty_keys():
    items = checklist(
        make_profile(
            travel_mode="self-drive",
            children_ages=[6, 9],
            drone=True,
            diet=["vegan"],
        ),
        stop_zones=["zambezi"],
        lead_weeks=8,
    )
    assert items, "checklist should never be empty"
    for it in items:
        assert set(it.keys()) == {"title", "body", "source"}, it
        assert it["title"].strip(), it
        assert it["body"].strip(), it
        assert it["source"].strip(), it


def test_aa_facts_carry_the_aa_source_stamp():
    items = checklist(make_profile(travel_mode="self-drive"), stop_zones=["windhoek"])
    # The visa item is AA-derived; it must carry the AA stamp.
    visa = next(it for it in items if "visa" in it["title"].lower())
    assert visa["source"] == "AA, Stand 06/2026"


# --- Family: minors' documents ------------------------------------------

def test_family_with_children_gets_minors_item():
    items = checklist(make_profile(children_ages=[4, 7]), stop_zones=["windhoek"])
    minors = [it for it in items if "minor" in it["title"].lower()
              or "birth certificate" in it["body"].lower()]
    assert minors, "a family must get the minors' documents item"
    body = minors[0]["body"].lower()
    assert "birth certificate" in body
    assert "consent" in body
    assert minors[0]["source"] == "AA, Stand 06/2026"


def test_no_children_means_no_minors_item():
    items = checklist(make_profile(children_ages=[]), stop_zones=["windhoek"])
    assert not any("birth certificate" in it["body"].lower() for it in items)


# --- Drone: NCAA permit --------------------------------------------------

def test_drone_gets_ncaa_item_flagged_verify():
    items = checklist(make_profile(drone=True), stop_zones=["windhoek"])
    drone = [it for it in items if "ncaa" in it["body"].lower()
             or "ncaa" in it["title"].lower() or "drone" in it["title"].lower()]
    assert drone, "drone=True must add the NCAA permit item"
    assert "[verify NCAA]" in drone[0]["source"]


def test_no_drone_means_no_drone_item():
    items = checklist(make_profile(drone=False), stop_zones=["windhoek"])
    assert not any("drone" in it["title"].lower() for it in items)


# --- Travel mode: self-drive vs guided ----------------------------------

def test_self_drive_gets_idp_and_arrival_and_night_items():
    items = checklist(make_profile(travel_mode="self-drive"), stop_zones=["windhoek"])
    text = joined_text(items)
    assert "international driving permit" in text or "idp" in text
    assert "licence" in text or "license" in text
    # arrival-day protocol
    assert "daylight" in text or "pre-arranged" in text
    assert "taxi" in text
    # no night driving + kudu
    assert "night" in text and "kudu" in text


def test_guided_skips_the_driving_items():
    items = checklist(make_profile(travel_mode="guided"), stop_zones=["windhoek"])
    text = joined_text(items)
    assert "international driving permit" not in text
    assert "kudu" not in text
    assert "taxi" not in text


def test_mix_mode_also_gets_driving_items():
    items = checklist(make_profile(travel_mode="mix"), stop_zones=["windhoek"])
    text = joined_text(items)
    assert "international driving permit" in text or "idp" in text
    assert "kudu" in text


# --- Malaria: route-aware ------------------------------------------------

def test_zambezi_route_gets_full_malaria_block():
    items = checklist(make_profile(), stop_zones=["Windhoek", "Etosha", "Zambezi"])
    malaria = [it for it in items if "malaria" in it["title"].lower()]
    assert malaria, "a Zambezi route must carry a malaria item"
    body = malaria[0]["body"].lower()
    assert "doctor" in body  # consult-your-doctor block
    assert "zambezi" in body or "caprivi" in body
    assert malaria[0]["source"] == "AA, Stand 06/2026"


def test_north_keyword_triggers_full_block():
    items = checklist(make_profile(), stop_zones=["Northern belt", "Tsumeb"])
    malaria = [it for it in items if "malaria" in it["title"].lower()]
    assert malaria
    assert "doctor" in malaria[0]["body"].lower()


def test_south_only_route_gets_single_line():
    items = checklist(make_profile(), stop_zones=["Windhoek", "Sossusvlei", "Fish River"])
    malaria = [it for it in items if "malaria" in it["title"].lower()]
    assert malaria, "even a malaria-free route states it once"
    body = malaria[0]["body"].lower()
    assert "malaria-free" in body or "essentially malaria" in body
    assert "doctor" not in body or "unnecessary" in body  # the single reassuring line


# --- Booking pressure ----------------------------------------------------

def test_peak_month_adds_booking_item():
    items = checklist(make_profile(travel_month="August"), stop_zones=["windhoek"])
    booking = [it for it in items if "book" in it["title"].lower()]
    assert booking, "a peak month must add the booking item"
    text = booking[0]["body"].lower()
    assert "sesriem" in text or "etosha" in text


def test_off_peak_month_has_no_booking_item():
    items = checklist(make_profile(travel_month="February"), stop_zones=["windhoek"])
    assert not any("book the pinch-points" in it["title"].lower() for it in items)


def test_lead_weeks_sharpens_the_booking_body():
    near = checklist(make_profile(travel_month="July"), stop_zones=["windhoek"], lead_weeks=8)
    booking = next(it for it in near if "book" in it["title"].lower())
    assert "8 weeks" in booking["body"] or "at 8 weeks" in booking["body"].lower()


def test_improvise_in_peak_adds_the_honest_line():
    items = checklist(
        make_profile(travel_month="August", structure_level="improvise"),
        stop_zones=["windhoek"],
    )
    booking = next(it for it in items if "book" in it["title"].lower())
    assert "improvis" in booking["body"].lower()
    assert "money" in booking["body"].lower() or "cost" in booking["body"].lower()


# --- Diet ----------------------------------------------------------------

def test_vegan_gets_lodge_notice_item():
    items = checklist(make_profile(diet=["vegan"]), stop_zones=["windhoek"])
    diet = [it for it in items if "set-menu" in it["body"].lower()
            or "vegan" in it["body"].lower() or "vegetarian" in it["body"].lower()]
    assert diet, "a vegan must get the lodge-notice item"


def test_vegetarian_also_triggers_diet_item():
    items = checklist(make_profile(diet=["vegetarian"]), stop_zones=["windhoek"])
    assert any("set-menu" in it["body"].lower() for it in items)


def test_no_diet_means_no_diet_item():
    items = checklist(make_profile(diet=[]), stop_zones=["windhoek"])
    assert not any("set-menu" in it["body"].lower() for it in items)


# --- The know_namibia veteran filter ------------------------------------

def test_know_namibia_strips_the_primer():
    full = checklist(
        make_profile(travel_mode="self-drive", africa_before="first_time"),
        stop_zones=["Windhoek", "Zambezi"],
    )
    veteran = checklist(
        make_profile(travel_mode="self-drive", africa_before="know_namibia"),
        stop_zones=["Windhoek", "Zambezi"],
    )
    assert len(veteran) < len(full), "the veteran's list must be shorter"
    text = joined_text(veteran)
    # kept: visa (changed recently), booking, route-specific malaria
    assert "visa" in text
    assert "malaria" in text
    # stripped primer items
    assert "kudu" not in text          # night-driving primer gone
    assert "cites" not in text         # souvenir primer gone
    assert "taxi" not in text          # arrival primer gone


def test_know_namibia_south_route_keeps_no_malaria_primer():
    # On a south-only route, the single malaria line is a primer, so the veteran drops it.
    veteran = checklist(
        make_profile(africa_before="know_namibia"),
        stop_zones=["Windhoek", "Sossusvlei"],
    )
    assert not any("malaria" in it["title"].lower() for it in veteran)
    # but the recently-changed visa item stays
    assert any("visa" in it["title"].lower() for it in veteran)
