"""
monthinfo — "Your month, on one panel" (report §12 item 9).

For the traveller's chosen month this produces, per zone on the route, the
climate they should pack for, the sunrise/sunset window that shapes the driving
day, and the month's moon phases — because a stargazing or photography trip
should aim its dark nights at the new moon, and the panel says which week.

Everything here is pure computation: stdlib `math` + `datetime` only, no
network, no LLM, and no `datetime.now()` — the year is always passed in, so a
given month always renders identically and the tests are deterministic.

Three pieces:
  * climate()      — a static, hand-authored Namibia table (indicative values).
  * sun_times()    — the NOAA simplified sunrise equation for the 15th of the
                     month, Namibia's fixed UTC+2 (the country ignores DST).
  * moon_phases()  — a synodic approximation from a known new-moon epoch.

month_panel() stitches the three together and adds one dry stargazing line.
"""

import datetime
import math

MONTHS = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]

# Month name -> 1..12, for the date math below.
_MONTH_INDEX = {name: i + 1 for i, name in enumerate(MONTHS)}


# --------------------------------------------------------------------------
# climate — static per-zone table
# --------------------------------------------------------------------------
#
# indicative values, [verify] before launch. Hand-authored conservatively for
# Namibia, by month (day high / night low in Celsius, and a coarse rain odds
# bucket in {none, low, some, likely}). The shape the report leans on:
#   - interior winter (Jun-Aug): hot-ish days, cold nights; the south can sit
#     at or below freezing at night.
#   - Oct-Mar: hot, peaking around the central/northern interior.
#   - rains roughly Dec-Mar, heavier and earlier in the north, barely present
#     in the arid south.
#   - the Benguela coast stays cool and foggy, not rainy, all year.
# "east" and "caprivi" share one row (the wetter, hotter Zambezi/Kavango belt);
# both keys resolve to it.
#
# Each row is keyed by month name -> (day_c, night_c, rain).
_CLIMATE: dict[str, dict[str, tuple[int, int, str]]] = {
    # The arid south (Keetmanshoop / Fish River / Aus): hot summers, the
    # coldest interior winter nights in the country, almost no rain.
    "south": {
        "January":   (36,  18, "low"),
        "February":  (34,  17, "low"),
        "March":     (32,  15, "low"),
        "April":     (28,  10, "none"),
        "May":       (24,   6, "none"),
        "June":      (20,   2, "none"),
        "July":      (20,   1, "none"),
        "August":    (23,   3, "none"),
        "September":  (28,   8, "none"),
        "October":   (31,  12, "none"),
        "November":  (33,  15, "low"),
        "December":  (35,  17, "low"),
    },
    # The central highland (Windhoek / Khomas): altitude takes the edge off the
    # heat; cold winter nights; a short, modest summer rainy season.
    "central": {
        "January":   (30,  17, "some"),
        "February":  (29,  16, "some"),
        "March":     (28,  14, "some"),
        "April":     (26,  11, "low"),
        "May":       (23,   7, "none"),
        "June":      (20,   4, "none"),
        "July":      (20,   4, "none"),
        "August":    (23,   6, "none"),
        "September":  (27,  10, "none"),
        "October":   (29,  13, "low"),
        "November":  (29,  15, "some"),
        "December":  (30,  16, "some"),
    },
    # The coast (Swakopmund / Walvis Bay / Lüderitz): the Benguela current
    # keeps it cool and foggy year round; rain is negligible.
    "coast": {
        "January":   (22,  15, "none"),
        "February":  (23,  16, "none"),
        "March":     (23,  15, "none"),
        "April":     (22,  14, "none"),
        "May":       (21,  12, "none"),
        "June":      (19,  10, "none"),
        "July":      (18,   9, "none"),
        "August":    (18,   9, "none"),
        "September":  (18,  10, "low"),
        "October":   (19,  11, "none"),
        "November":  (20,  12, "none"),
        "December":  (21,  14, "none"),
    },
    # The north-central (Etosha / Owambo): hot, with a real summer rainy
    # season that arrives earlier than in the south.
    "north": {
        "January":   (34,  19, "likely"),
        "February":  (33,  19, "likely"),
        "March":     (33,  18, "some"),
        "April":     (32,  15, "low"),
        "May":       (29,  10, "none"),
        "June":      (25,   7, "none"),
        "July":      (26,   6, "none"),
        "August":    (29,   9, "none"),
        "September":  (33,  14, "none"),
        "October":   (35,  18, "low"),
        "November":  (35,  19, "some"),
        "December":  (34,  19, "likely"),
    },
    # The wet north-east (Kavango + Zambezi/Caprivi strip): the hottest, most
    # humid corner; perennial rivers; the heaviest, longest rains.
    "east": {
        "January":   (33,  20, "likely"),
        "February":  (32,  20, "likely"),
        "March":     (32,  19, "likely"),
        "April":     (31,  16, "some"),
        "May":       (29,  11, "low"),
        "June":      (26,   8, "none"),
        "July":      (26,   7, "none"),
        "August":    (29,  10, "none"),
        "September":  (33,  14, "low"),
        "October":   (35,  18, "some"),
        "November":  (34,  20, "likely"),
        "December":  (33,  20, "likely"),
    },
}
# caprivi is the same belt as east; alias it so both survey keys resolve.
_CLIMATE["caprivi"] = _CLIMATE["east"]


def climate(zone: str, month: str) -> dict | None:
    """Indicative day/night temps and rain odds for a zone in a month.

    Returns {"day_c": int, "night_c": int, "rain": str} with rain in
    {"none", "low", "some", "likely"}, or None for an unknown zone or month.
    """
    rows = _CLIMATE.get(zone)
    if rows is None:
        return None
    cell = rows.get(month)
    if cell is None:
        return None
    day_c, night_c, rain = cell
    return {"day_c": day_c, "night_c": night_c, "rain": rain}


# --------------------------------------------------------------------------
# sun_times — NOAA simplified sunrise equation, UTC+2, the 15th of the month
# --------------------------------------------------------------------------

# Namibia abolished daylight saving in 2017; the whole country is UTC+2.
_TZ_OFFSET_HOURS = 2.0

# Standard zenith for sunrise/sunset: 90.833° accounts for atmospheric
# refraction and the sun's apparent radius.
_ZENITH = math.radians(90.833)


def _day_of_year(year: int, month_idx: int, day: int) -> int:
    return (datetime.date(year, month_idx, day) - datetime.date(year, 1, 1)).days + 1


def sun_times(month: str, lat: float, lon: float, year: int = 2026) -> dict:
    """Sunrise and sunset for the 15th of `month` at (lat, lon), local UTC+2.

    NOAA's simplified algorithm; good to a few minutes, which is all the report
    needs. Returns {"sunrise": "HH:MM", "sunset": "HH:MM"}.
    """
    n = _day_of_year(year, _MONTH_INDEX[month], 15)

    # Fractional year, radians.
    gamma = 2 * math.pi / 365.0 * (n - 1)

    # Solar declination, radians (NOAA Fourier approximation).
    decl = (0.006918
            - 0.399912 * math.cos(gamma) + 0.070257 * math.sin(gamma)
            - 0.006758 * math.cos(2 * gamma) + 0.000907 * math.sin(2 * gamma)
            - 0.002697 * math.cos(3 * gamma) + 0.001480 * math.sin(3 * gamma))

    # Equation of time, minutes.
    eqtime = 229.18 * (0.000075
                       + 0.001868 * math.cos(gamma) - 0.032077 * math.sin(gamma)
                       - 0.014615 * math.cos(2 * gamma) - 0.040849 * math.sin(2 * gamma))

    lat_r = math.radians(lat)
    cos_ha = ((math.cos(_ZENITH) - math.sin(lat_r) * math.sin(decl))
              / (math.cos(lat_r) * math.cos(decl)))
    # Clamp for the polar edge cases; Namibia never reaches them, but keep it safe.
    cos_ha = max(-1.0, min(1.0, cos_ha))
    ha = math.degrees(math.acos(cos_ha))  # half-day arc, degrees

    # Minutes from local midnight, UTC, then shift to the fixed Namibian offset.
    offset = _TZ_OFFSET_HOURS * 60.0
    sunrise = 720.0 - 4.0 * (lon + ha) - eqtime + offset
    sunset = 720.0 - 4.0 * (lon - ha) - eqtime + offset

    return {"sunrise": _fmt_minutes(sunrise), "sunset": _fmt_minutes(sunset)}


def _fmt_minutes(total: float) -> str:
    m = round(total) % (24 * 60)
    return f"{m // 60:02d}:{m % 60:02d}"


# --------------------------------------------------------------------------
# moon_phases — synodic approximation
# --------------------------------------------------------------------------

# A known new moon, and the mean length of a lunation. Carrying the phase
# forward by whole + half synodic months lands new and full moons to within
# about a day, which is the resolution a "aim for the dark week" panel needs.
_NEW_MOON_EPOCH = datetime.datetime(2000, 1, 6, 18, 14, tzinfo=datetime.timezone.utc)
_SYNODIC = 29.530588853  # days


def _phases_in_month(month_idx: int, year: int, phase_offset: float) -> list[str]:
    """ISO dates of every moon at `phase_offset` (0.0 new, 0.5 full) in the month."""
    start = datetime.datetime(year, month_idx, 1, tzinfo=datetime.timezone.utc)
    if month_idx == 12:
        end = datetime.datetime(year + 1, 1, 1, tzinfo=datetime.timezone.utc)
    else:
        end = datetime.datetime(year, month_idx + 1, 1, tzinfo=datetime.timezone.utc)

    days_since_epoch = (start - _NEW_MOON_EPOCH).total_seconds() / 86400.0
    k0 = math.floor(days_since_epoch / _SYNODIC) - 2  # back up to be safe

    dates: list[str] = []
    # A month spans at most ~1.05 lunations, so a small window of k covers it.
    for k in range(k0, k0 + 4):
        t = _NEW_MOON_EPOCH + datetime.timedelta(days=(k + phase_offset) * _SYNODIC)
        if start <= t < end:
            dates.append(t.date().isoformat())
    return dates


def moon_phases(month: str, year: int) -> dict:
    """New and full moons falling within `month`/`year`.

    Returns {"new": [iso...], "full": [iso...]}; each list holds 0, 1, or 2
    dates as "YYYY-MM-DD".
    """
    idx = _MONTH_INDEX[month]
    return {"new": _phases_in_month(idx, year, 0.0),
            "full": _phases_in_month(idx, year, 0.5)}


# --------------------------------------------------------------------------
# month_panel — the aggregator the report renders
# --------------------------------------------------------------------------

# Windhoek, the country's centre and the default sun reference for the panel.
_WINDHOEK_LAT = -22.57
_WINDHOEK_LON = 17.08


def month_panel(month: str, zones: list[str], year: int = 2026) -> dict:
    """Assemble the per-month panel for the route's zones.

    {
      "month": month,
      "zones": [{"zone": z, "day_c":..., "night_c":..., "rain":...}, ...],  # known only
      "sun":   {"sunrise": "HH:MM", "sunset": "HH:MM"},   # Windhoek reference
      "moon":  {"new": [...], "full": [...]},
      "stargazing_note": str,
    }
    Unknown zones are skipped; the input order is preserved.
    """
    zone_rows = []
    for z in zones:
        c = climate(z, month)
        if c is not None:
            zone_rows.append({"zone": z, **c})

    moon = moon_phases(month, year)
    return {
        "month": month,
        "zones": zone_rows,
        "sun": sun_times(month, _WINDHOEK_LAT, _WINDHOEK_LON, year),
        "moon": moon,
        "stargazing_note": _stargazing_note(month, year, moon),
    }


def _stargazing_note(month: str, year: int, moon: dict) -> str:
    """One dry sentence naming the darkest week (the days around the new moon)."""
    new = moon["new"]
    if not new:
        # No new moon lands inside the month; point at the darkest available cue.
        return (f"No new moon falls in {month} {year}; the darkest skies sit in "
                f"the week furthest from the full moon.")
    # Use the first new moon of the month for the window.
    d = datetime.date.fromisoformat(new[0])
    window_start = d - datetime.timedelta(days=3)
    window_end = d + datetime.timedelta(days=3)
    return (f"The new moon is {_pretty(d)}; for the darkest skies aim the nights of "
            f"{window_start.day} to {window_end.day} {month}.")


def _pretty(d: datetime.date) -> str:
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"
