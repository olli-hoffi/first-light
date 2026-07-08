"""
test_geo — the coordinate parser and map projection.

The vault `coordinates:` field is hand-entered and arrives in five different
shapes (see the table below). The parser must read all of them, never raise,
and return None for anything empty or unparseable so a missing coordinate
just drops that pin off the map instead of breaking a whole plan.
"""

import pytest

from fyn.geo import BBox, coords_from_metadata, latlon_to_xy, parse_coordinates

# The Namibia basemap bounding box (matches scripts/make_basemap.py and the
# committed namibia-basemap.json).
NAMIBIA = BBox(west=11.5, south=-29.0, east=25.3, north=-16.9)


@pytest.mark.parametrize(
    "raw, lat, lon",
    [
        # full DMS with seconds
        ("24°44′23″S 15°17′16″E", -24.739722, 15.287778),
        # DMS without seconds
        ("18°51′S 16°19′E", -18.85, 16.316667),
        # decimal with degree symbol + hemisphere + comma
        ("17.317°S, 13.867°E", -17.317, 13.867),
        # signed decimal pair
        ("-22.5666, 17.0893", -22.5666, 17.0893),
        # redundant sign AND hemisphere — must NOT double-negate
        ("-18.8175°S, 16.9580°E", -18.8175, 16.958),
        # ascii fallbacks for the unicode prime/quote marks
        ("22 57 22 S 14 30 29 E", -22.956111, 14.508056),
    ],
)
def test_parse_coordinates_formats(raw, lat, lon):
    result = parse_coordinates(raw)
    assert result is not None
    assert result[0] == pytest.approx(lat, abs=1e-4)
    assert result[1] == pytest.approx(lon, abs=1e-4)


@pytest.mark.parametrize(
    "raw",
    [
        None,
        "",
        "   ",
        '""',  # literal empty-quotes leftover
        "tbd",  # no digits
        "verify",
    ],
)
def test_parse_coordinates_empty_or_unparseable(raw):
    assert parse_coordinates(raw) is None


def test_parse_coordinates_strips_trailing_comment():
    assert parse_coordinates("-22.5666, 17.0893   # [HF] verify in field") == pytest.approx(
        (-22.5666, 17.0893)
    )


def test_coords_from_metadata_prefers_decimal():
    # Decimal latitude/longitude win, even when a (wrong) DMS string is present.
    md = {"latitude": -22.5666, "longitude": 17.0893, "coordinates": "0°0′S 0°0′E"}
    assert coords_from_metadata(md) == pytest.approx((-22.5666, 17.0893))


def test_coords_from_metadata_decimal_as_strings_with_comment():
    # Frontmatter often stores numbers as strings, sometimes with a trailing note.
    md = {"latitude": "-24.7397", "longitude": "15.2878  # field-checked"}
    assert coords_from_metadata(md) == pytest.approx((-24.7397, 15.2878))


def test_coords_from_metadata_falls_back_to_dms():
    # No decimal fields -> parse the legacy hand-entered coordinates string.
    md = {"coordinates": "24°44′23″S 15°17′16″E"}
    assert coords_from_metadata(md) == pytest.approx((-24.739722, 15.287778), abs=1e-4)


def test_coords_from_metadata_none_when_empty():
    assert coords_from_metadata({}) is None
    assert coords_from_metadata({"latitude": "", "longitude": "", "coordinates": ""}) is None
    # A lone latitude without longitude is not a usable pair.
    assert coords_from_metadata({"latitude": -22.5}) is None


def test_latlon_to_xy_corners():
    # NW corner of the bbox -> top-left
    assert latlon_to_xy(NAMIBIA.north, NAMIBIA.west, NAMIBIA) == pytest.approx((0.0, 0.0))
    # SE corner -> bottom-right
    assert latlon_to_xy(NAMIBIA.south, NAMIBIA.east, NAMIBIA) == pytest.approx((100.0, 100.0))


def test_latlon_to_xy_known_places():
    # Windhoek sits roughly centre, slightly upper-left
    x, y = latlon_to_xy(-22.57, 17.09, NAMIBIA)
    assert 38 < x < 43
    assert 44 < y < 49
    # Etosha is north (small y) and west of centre
    ex, ey = latlon_to_xy(-18.85, 16.32, NAMIBIA)
    assert 32 < ex < 38
    assert 13 < ey < 19
