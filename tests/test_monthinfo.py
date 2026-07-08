"""
Tests for the month panel (report §12 item 9, "Your month, on one panel").

Three pure-computation pieces, zero LLM, zero network, no datetime.now():
  - climate(): a static per-zone Namibia table (indicative, conservative)
  - sun_times(): NOAA simplified sunrise/sunset for the 15th, UTC+2, no DST
  - moon_phases(): synodic approximation from the 2000-01-06 new-moon epoch

Anchors verified independently before these were written:
  Windhoek August sunrise ~07:17 / sunset ~18:36; January sunset ~19:41;
  August 2026 new moon ~13th, full moon ~28th.
"""

import re

import fyn.monthinfo as mi

_HHMM = re.compile(r"^\d{2}:\d{2}$")
_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")

WINDHOEK = (-22.57, 17.08)


# --- MONTHS ---------------------------------------------------------------

def test_months_are_the_twelve_in_order():
    assert mi.MONTHS[0] == "January"
    assert mi.MONTHS[-1] == "December"
    assert len(mi.MONTHS) == 12


# --- climate() ------------------------------------------------------------

def test_climate_returns_expected_shape():
    row = mi.climate("central", "August")
    assert set(row) == {"day_c", "night_c", "rain"}
    assert isinstance(row["day_c"], int)
    assert isinstance(row["night_c"], int)
    assert row["rain"] in {"none", "low", "some", "likely"}


def test_climate_south_july_is_cold_at_night():
    # Interior winter nights in the south can sit at or below freezing.
    assert mi.climate("south", "July")["night_c"] <= 5


def test_climate_coast_is_mild_and_dry_every_month():
    # The Benguela coast stays cool and foggy, not rainy, year round.
    for month in mi.MONTHS:
        assert mi.climate("coast", month)["rain"] in {"none", "low"}


def test_climate_caprivi_and_east_both_resolve():
    # Both keys must work even if they share one row internally.
    assert mi.climate("east", "February") is not None
    assert mi.climate("caprivi", "February") is not None


def test_climate_unknown_zone_or_month_is_none():
    assert mi.climate("atlantis", "August") is None
    assert mi.climate("central", "Smarch") is None


def test_climate_north_rains_in_summer_not_winter():
    # Sanity on the wet/dry flip the report leans on.
    assert mi.climate("north", "July")["rain"] in {"none", "low"}
    assert mi.climate("north", "February")["rain"] in {"some", "likely"}


# --- sun_times() ----------------------------------------------------------

def test_sun_times_shape():
    s = mi.sun_times("August", *WINDHOEK)
    assert _HHMM.match(s["sunrise"])
    assert _HHMM.match(s["sunset"])


def test_august_windhoek_is_a_winter_morning_and_evening():
    s = mi.sun_times("August", *WINDHOEK, year=2026)
    assert "06:30" <= s["sunrise"] <= "08:00"
    assert "17:30" <= s["sunset"] <= "19:00"


def test_january_windhoek_sunset_is_after_seven():
    s = mi.sun_times("January", *WINDHOEK, year=2026)
    assert s["sunset"] > "19:00"


def test_summer_days_are_longer_than_winter_days():
    def length(month):
        s = mi.sun_times(month, *WINDHOEK)
        def mins(t):
            h, m = t.split(":")
            return int(h) * 60 + int(m)
        return mins(s["sunset"]) - mins(s["sunrise"])
    assert length("December") > length("June")


# --- moon_phases() --------------------------------------------------------

def test_moon_phases_shape():
    m = mi.moon_phases("August", 2026)
    assert set(m) == {"new", "full"}
    for d in m["new"] + m["full"]:
        assert _ISO.match(d)


def test_august_2026_has_a_new_and_a_full_inside_the_month():
    m = mi.moon_phases("August", 2026)
    assert len(m["new"]) >= 1
    assert len(m["full"]) >= 1
    for d in m["new"] + m["full"]:
        assert d.startswith("2026-08")


def test_august_2026_full_moon_anchor_is_the_28th():
    # Independently cross-checked: full moon late August 2026 is the 28th.
    fulls = mi.moon_phases("August", 2026)["full"]
    days = [int(d.split("-")[2]) for d in fulls]
    assert any(abs(d - 28) <= 1 for d in days), days


def test_moon_phase_count_per_month_is_plausible():
    # A calendar month holds 0, 1, or 2 of each phase, never more.
    for month in mi.MONTHS:
        m = mi.moon_phases(month, 2026)
        assert 0 <= len(m["new"]) <= 2
        assert 0 <= len(m["full"]) <= 2


# --- month_panel() --------------------------------------------------------

def test_month_panel_has_all_keys_and_skips_unknown_zones():
    panel = mi.month_panel("August", ["south", "atlantis", "coast"], year=2026)
    assert panel["month"] == "August"
    assert set(panel) >= {"month", "zones", "sun", "moon", "stargazing_note"}
    zones = panel["zones"]
    assert [z["zone"] for z in zones] == ["south", "coast"]  # unknown dropped, order kept
    for z in zones:
        assert {"zone", "day_c", "night_c", "rain"} <= set(z)
    assert _HHMM.match(panel["sun"]["sunrise"])
    assert set(panel["moon"]) == {"new", "full"}
    assert isinstance(panel["stargazing_note"], str) and panel["stargazing_note"]


def test_stargazing_note_names_a_date_and_avoids_marketing_voice():
    note = mi.month_panel("August", ["central"], year=2026)["stargazing_note"]
    # Names the dark week around the new moon (13 Aug 2026).
    assert "13" in note
    # Dry voice: no em dashes, no marketing adjectives.
    assert "—" not in note
    low = note.lower()
    for banned in ("stunning", "incredible", "majestic", "breathtaking", "magical"):
        assert banned not in low
