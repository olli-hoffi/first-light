"""
make_basemap.py — one-off dev tool. Build the light, textured "field-guide"
Namibia basemap that First Light's report draws its journey pins onto.

It is NOT used at request time. Run it once; commit the two outputs:

    webapp/static/img/namibia-basemap.jpg    the tinted relief + map furniture
    webapp/static/img/namibia-basemap.json   the bounding box (projection source of truth)

Everything drawn here is STATIC (it never changes per traveller), so we bake it
into the image: shaded-relief terrain, neighbour dimming + international borders,
major roads, towns, a few headline game parks, the Tropic of Capricorn, a scale
bar and a north arrow. The per-trip layer (route + stop pins + callouts) is drawn
live as an SVG/HTML overlay in the report, not here.

Source data — all PUBLIC DOMAIN, Natural Earth (https://www.naturalearthdata.com):
    10m raster GRAY_HR_SR_W ............ grey shaded relief (the terrain)
    10m admin_0_countries .............. Namibia outline (for the neighbour mask)
    10m admin_0_boundary_lines_land .... international borders
    10m roads .......................... major roads
    10m populated_places_simple ........ towns
Retrieved 2026-06. Download the zips into scripts/_ne_download/ (git-ignored).

Usage:
    ~/.venvs/find-your-namibia/bin/pip install Pillow pyshp
    ~/.venvs/find-your-namibia/bin/python scripts/make_basemap.py \
        scripts/_ne_download/GRAY_HR_SR_W.tif
"""

import json
import sys
from pathlib import Path

import shapefile  # pyshp
from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps

# --- Namibia bounding box: the single source of truth for pin projection. ---
BBOX = {"west": 11.5, "south": -29.0, "east": 25.3, "north": -16.9}

# Parchment tint for the relief.
SHADOW = (168, 142, 101)
HIGHLIGHT = (246, 238, 219)

# Map-furniture colours (warm, muted — they must sit under bright ochre pins).
C_BORDER = (120, 92, 58)
C_ROAD = (150, 120, 84)
C_ROAD_MAJOR = (176, 122, 70)
C_TOWN = (60, 46, 30)
C_PARK = (92, 104, 70)
C_NEIGHBOUR_LABEL = (122, 104, 78)
C_FURNITURE = (74, 58, 40)
C_TROPIC = (140, 112, 78)

SS = 3  # supersample factor for crisp vector lines + text

_HERE = Path(__file__).resolve().parent
_DL = _HERE / "_ne_download"
_OUT_DIR = _HERE.parent / "webapp" / "static" / "img"

# A few headline game parks (label only; coordinates are centroids).
PARKS = [
    ("Etosha N.P.", 16.45, -18.85),
    ("Namib-Naukluft", 15.55, -24.30),
    ("Skeleton Coast", 12.60, -19.90),
    ("Bwabwata N.P.", 22.90, -18.20),
    ("Waterberg", 17.85, -20.62),
    ("|Ai-|Ais / Fish R.", 17.70, -27.55),
]
# Neighbour-country labels, placed in their own territory near the frame.
NEIGHBOURS = [
    ("ANGOLA", 13.6, -17.15),
    ("ZAMBIA", 23.6, -17.15),
    ("BOTSWANA", 23.4, -21.6),
    ("SOUTH AFRICA", 18.3, -28.65),
    ("ATLANTIC", 12.75, -23.4),
]
TROPIC_LAT = -23.4365


def _font(size, bold=False):
    candidates = (
        ["/System/Library/Fonts/Supplemental/Arial Bold.ttf",
         "/System/Library/Fonts/Helvetica.ttc"] if bold else
        ["/System/Library/Fonts/Supplemental/Arial.ttf",
         "/System/Library/Fonts/Helvetica.ttc", "/Library/Fonts/Arial.ttf"]
    )
    for p in candidates:
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except OSError:
                continue
    return ImageFont.load_default()


def _lerp(a, b, t):
    return round(a + (b - a) * t)


def _relief(src_path, W, H):
    """Crop the global relief to the bbox and tint it to parchment."""
    Image.MAX_IMAGE_PIXELS = None
    img = Image.open(src_path).convert("L")
    gW, gH = img.size

    def lon_px(lon):
        return round((lon + 180) / 360 * gW)

    def lat_px(lat):
        return round((90 - lat) / 180 * gH)

    crop = img.crop((lon_px(BBOX["west"]), lat_px(BBOX["north"]),
                     lon_px(BBOX["east"]), lat_px(BBOX["south"])))
    crop = ImageOps.autocontrast(crop, cutoff=0.5)
    crop = ImageEnhance.Contrast(crop).enhance(1.35)
    crop = crop.resize((W, H), Image.LANCZOS)
    lut = []
    for ch in range(3):
        lut.extend(_lerp(SHADOW[ch], HIGHLIGHT[ch], i / 255) for i in range(256))
    return crop.convert("RGB").point(lut)


def main():
    if len(sys.argv) < 2:
        sys.exit("usage: make_basemap.py <path-to-GRAY_HR_SR_W.tif>")
    src_path = Path(sys.argv[1])
    if not src_path.exists():
        sys.exit(f"source raster not found: {src_path}")

    # Output resolution: a touch larger than the relief crop for crisper labels.
    W, H = 1100, round(1100 * (BBOX["north"] - BBOX["south"]) / (BBOX["east"] - BBOX["west"]))
    base = _relief(src_path, W, H).convert("RGBA")

    def proj(lon, lat, s=SS):
        x = (lon - BBOX["west"]) / (BBOX["east"] - BBOX["west"]) * W * s
        y = (BBOX["north"] - lat) / (BBOX["north"] - BBOX["south"]) * H * s
        return x, y

    def in_bbox(lon, lat):
        return BBOX["west"] <= lon <= BBOX["east"] and BBOX["south"] <= lat <= BBOX["north"]

    # --- neighbour dimming: darken everything OUTSIDE Namibia so the country pops ---
    nam_poly_px = []
    try:
        r = shapefile.Reader(str(_DL / "ne_10m_admin_0_countries" / "ne_10m_admin_0_countries"))
        fields = [f[0] for f in r.fields[1:]]
        ni = fields.index("NAME") if "NAME" in fields else fields.index("ADMIN")
        for sr in r.shapeRecords():
            if str(sr.record[ni]).strip() != "Namibia":
                continue
            parts = list(sr.shape.parts) + [len(sr.shape.points)]
            for a, b in zip(parts, parts[1:]):
                ring = [proj(x, y) for x, y in sr.shape.points[a:b]]
                if len(ring) >= 3:
                    nam_poly_px.append(ring)
    except Exception as exc:  # noqa: BLE001 — a missing layer must not abort the render
        print(f"  (no countries layer: {exc})")

    if nam_poly_px:
        mask = Image.new("L", (W * SS, H * SS), 0)
        md = ImageDraw.Draw(mask)
        for ring in nam_poly_px:
            md.polygon(ring, fill=255)
        dim = Image.new("RGBA", (W * SS, H * SS), (26, 21, 14, 70))
        dim.putalpha(Image.composite(Image.new("L", mask.size, 0),
                                     Image.new("L", mask.size, 70), mask))
        dim = dim.resize((W, H), Image.LANCZOS)
        base = Image.alpha_composite(base, dim)

    # --- everything else on a supersampled transparent overlay, then downscaled ---
    ov = Image.new("RGBA", (W * SS, H * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    def draw_polylines(reader_path, color, width, want=None):
        try:
            r = shapefile.Reader(reader_path)
        except Exception:
            return 0
        fields = [f[0] for f in r.fields[1:]]
        n = 0
        for sr in r.shapeRecords():
            bb = sr.shape.bbox
            if bb[2] < BBOX["west"] or bb[0] > BBOX["east"] or bb[3] < BBOX["south"] or bb[1] > BBOX["north"]:
                continue
            if want and not want(dict(zip(fields, sr.record))):
                continue
            parts = list(sr.shape.parts) + [len(sr.shape.points)]
            for a, b in zip(parts, parts[1:]):
                pts = [proj(x, y) for x, y in sr.shape.points[a:b]]
                if len(pts) >= 2:
                    d.line(pts, fill=color, width=width, joint="curve")
                    n += 1
        return n

    # roads (minor first, then trunk roads a touch bolder/warmer)
    roads_path = str(_DL / "ne_10m_roads" / "ne_10m_roads")
    draw_polylines(roads_path, C_ROAD + (120,), 1 * SS)
    draw_polylines(roads_path, C_ROAD_MAJOR + (170,), 2 * SS,
                   want=lambda rec: str(rec.get("type", "")).lower() in ("major highway", "secondary highway"))
    # international borders
    draw_polylines(str(_DL / "ne_10m_admin_0_boundary_lines_land" / "ne_10m_admin_0_boundary_lines_land"),
                   C_BORDER + (200,), 2 * SS)

    # Tropic of Capricorn — a dashed horizontal line with a label
    ty = proj(BBOX["west"], TROPIC_LAT)[1]
    x = 0
    while x < W * SS:
        d.line([(x, ty), (min(x + 14 * SS, W * SS), ty)], fill=C_TROPIC + (150,), width=1 * SS)
        x += 26 * SS
    d.text((10 * SS, ty - 16 * SS), "TROPIC OF CAPRICORN", font=_font(11 * SS),
           fill=C_TROPIC + (210,))

    # towns
    try:
        r = shapefile.Reader(str(_DL / "ne_10m_populated_places_simple" / "ne_10m_populated_places_simple"))
        fields = [f[0] for f in r.fields[1:]]
        for sr in r.shapeRecords():
            rec = dict(zip(fields, sr.record))
            if str(rec.get("adm0name", "")).strip() != "Namibia":
                continue
            lon, lat = sr.shape.points[0]
            if not in_bbox(lon, lat):
                continue
            if (rec.get("scalerank", 99) or 99) > 7 and str(rec.get("name")) != "Windhoek":
                continue
            x, y = proj(lon, lat)
            rr = 3 * SS
            d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=C_TOWN + (255,),
                      outline=(246, 238, 219, 255), width=1 * SS)
            d.text((x + 5 * SS, y - 7 * SS), str(rec.get("name")), font=_font(11 * SS),
                   fill=C_TOWN + (255,))
    except Exception as exc:  # noqa: BLE001
        print(f"  (no towns layer: {exc})")

    # headline game parks (muted green labels)
    for name, lon, lat in PARKS:
        if not in_bbox(lon, lat):
            continue
        x, y = proj(lon, lat)
        d.text((x, y), name, font=_font(11 * SS), fill=C_PARK + (235,), anchor="mm")

    # neighbour-country labels
    for name, lon, lat in NEIGHBOURS:
        if not in_bbox(lon, lat):
            continue
        x, y = proj(lon, lat)
        d.text((x, y), " ".join(name), font=_font(12 * SS, bold=True),
               fill=C_NEIGHBOUR_LABEL + (220,), anchor="mm")

    # scale bar (100 km) — km-per-pixel at the map's mid-latitude
    import math
    midlat = (BBOX["north"] + BBOX["south"]) / 2
    km_per_deg_lon = 111.32 * math.cos(math.radians(midlat))
    px_per_km = (W * SS) / ((BBOX["east"] - BBOX["west"]) * km_per_deg_lon)
    bar = 100 * px_per_km
    bx, by = 16 * SS, H * SS - 22 * SS
    d.line([(bx, by), (bx + bar, by)], fill=C_FURNITURE + (255,), width=2 * SS)
    for ex in (bx, bx + bar):
        d.line([(ex, by - 4 * SS), (ex, by + 4 * SS)], fill=C_FURNITURE + (255,), width=2 * SS)
    d.text((bx, by - 16 * SS), "100 km", font=_font(10 * SS), fill=C_FURNITURE + (255,))

    # north arrow (top-right)
    nx, ny = W * SS - 26 * SS, 30 * SS
    d.polygon([(nx, ny - 12 * SS), (nx - 6 * SS, ny + 6 * SS), (nx + 6 * SS, ny + 6 * SS)],
              fill=C_FURNITURE + (255,))
    d.text((nx, ny + 9 * SS), "N", font=_font(11 * SS, bold=True), fill=C_FURNITURE + (255,), anchor="ma")

    ov = ov.resize((W, H), Image.LANCZOS)
    out = Image.alpha_composite(base, ov).convert("RGB")

    _OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_img = _OUT_DIR / "namibia-basemap.jpg"
    out_json = _OUT_DIR / "namibia-basemap.json"
    out.save(out_img, quality=86, optimize=True, progressive=True)
    out_json.write_text(json.dumps(BBOX, indent=2) + "\n")
    print(f"wrote {out_img}  ({out.size[0]}x{out.size[1]}, {out_img.stat().st_size // 1024} KB)")
    print(f"wrote {out_json}  {BBOX}")


if __name__ == "__main__":
    main()
