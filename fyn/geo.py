"""
geo — turn the vault's hand-entered `coordinates` strings into decimal lat/lon,
and project those onto the Namibia basemap image.

The vault coordinate field is entered by hand and comes in five shapes that all
coexist in the data today:

    24°44′23″S 15°17′16″E      full DMS (degrees, minutes, seconds)
    18°51′S 16°19′E            DMS without seconds
    17.317°S, 13.867°E         decimal + degree symbol + hemisphere
    -22.5666, 17.0893          signed decimal pair
    -18.8175°S, 16.9580°E      redundant sign AND hemisphere (do not double-negate)

`parse_coordinates` reads all of them and returns None for anything empty or
unreadable, so a missing coordinate simply drops that pin off the map rather
than breaking the whole itinerary.
"""

import json
import re
from pathlib import Path
from typing import NamedTuple


class BBox(NamedTuple):
    """The geographic rectangle covered by the basemap image, in decimal degrees."""

    west: float
    south: float
    east: float
    north: float


# Degree / minute / second marks (and their ascii lookalikes) -> spaces, so we
# can read the numbers uniformly regardless of which glyphs were typed.
_MARKS = re.compile(r"[°º'′\"″`]")
_NUM = re.compile(r"-?\d+(?:\.\d+)?")
_HEMI = re.compile(r"[NSEW]")


def _parse_half(part: str) -> tuple[float, str | None] | None:
    """One side of a coordinate ('24 44 23 S') -> (decimal_value, 'lat'|'lon'|None)."""
    part = part.strip()
    nums = _NUM.findall(part)
    if not nums:
        return None
    deg = float(nums[0])
    minutes = float(nums[1]) if len(nums) > 1 else 0.0
    seconds = float(nums[2]) if len(nums) > 2 else 0.0
    magnitude = abs(deg) + minutes / 60 + seconds / 3600

    hemi_match = _HEMI.search(part)
    hemi = hemi_match.group(0) if hemi_match else None
    negative = deg < 0 or hemi in ("S", "W")
    value = -magnitude if negative else magnitude

    axis = None
    if hemi in ("N", "S"):
        axis = "lat"
    elif hemi in ("E", "W"):
        axis = "lon"
    return value, axis


def parse_coordinates(raw: str | None) -> tuple[float, float] | None:
    """Parse any of the vault coordinate formats to (lat, lon) decimal degrees.

    Returns None for empty / placeholder / unparseable input. Never raises.
    """
    if raw is None:
        return None
    s = str(raw).split("#", 1)[0].strip().strip('"').strip("'").strip()
    if not s or not any(c.isdigit() for c in s):
        return None

    s = _MARKS.sub(" ", s).upper()

    # Split into two halves. Prefer a comma; otherwise split on the lat
    # hemisphere letter (N/S); otherwise fall back to two whitespace tokens.
    if "," in s:
        halves = s.split(",", 1)
    else:
        m = re.search(r"[NS]", s)
        if m:
            halves = [s[: m.end()], s[m.end():]]
        else:
            toks = _NUM.findall(s)
            if len(toks) < 2:
                return None
            halves = [toks[0], toks[1]]

    parsed = [_parse_half(h) for h in halves]
    if len(parsed) != 2 or any(p is None for p in parsed):
        return None

    lat = lon = None
    leftover = []
    for value, axis in parsed:  # type: ignore[misc]
        if axis == "lat":
            lat = value
        elif axis == "lon":
            lon = value
        else:
            leftover.append(value)
    # Fill any unlabelled values in order: lat first, then lon.
    if lat is None and leftover:
        lat = leftover.pop(0)
    if lon is None and leftover:
        lon = leftover.pop(0)
    if lat is None or lon is None:
        return None
    return lat, lon


def _as_float(value) -> float | None:
    """Coerce a frontmatter value to float, ignoring trailing '# comment' notes.
    Returns None for empty / non-numeric input. Never raises."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).split("#", 1)[0].strip().strip('"').strip("'").strip()
    m = _NUM.search(s)
    return float(m.group(0)) if m else None


def coords_from_metadata(metadata: dict) -> tuple[float, float] | None:
    """Best (lat, lon) for an entry's frontmatter.

    Prefers the canonical decimal `latitude`/`longitude` fields (added 2026-06 so
    every entry can carry a reliable, machine-written coordinate). Falls back to
    parsing the older hand-entered DMS `coordinates:` string. Returns None when
    neither yields a usable pair — the caller drops that pin off the map.
    """
    lat = _as_float(metadata.get("latitude"))
    lon = _as_float(metadata.get("longitude"))
    if lat is not None and lon is not None:
        return lat, lon
    return parse_coordinates(metadata.get("coordinates"))


def latlon_to_xy(lat: float, lon: float, bbox: BBox) -> tuple[float, float]:
    """Project (lat, lon) to (x%, y%) in [0, 100] within the basemap.

    Linear equirectangular mapping — exact for a plate-carrée crop. y is
    inverted so north is at the top of the image.
    """
    x = (lon - bbox.west) / (bbox.east - bbox.west) * 100
    y = (bbox.north - lat) / (bbox.north - bbox.south) * 100
    return x, y


def load_bbox(path: str | Path) -> BBox:
    """Read the committed basemap bounding box JSON into a BBox."""
    data = json.loads(Path(path).read_text())
    return BBox(
        west=float(data["west"]),
        south=float(data["south"]),
        east=float(data["east"]),
        north=float(data["north"]),
    )
