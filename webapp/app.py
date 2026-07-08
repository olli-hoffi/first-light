"""
First Light — web front-end (FastAPI).

A thin, STANDALONE web layer over the proven engine. It serves a brand-styled questionnaire, runs the
SAME engine the CLI uses (filter -> prompt -> model -> validate -> eval), and renders the itinerary as a
"Modern Field Guide" spec sheet. It does not touch the design-system files — it reuses a COPY of
variables.css in static/. The main website will later link to this tool (opening it in a new tab), so it
is deliberately self-contained.

Run it (local dev — gate off; the DYLD path lets WeasyPrint find Homebrew's
pango/cairo so the PDF export works on macOS):
    GATE_DISABLED=1 DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib \
        ~/.venvs/find-your-namibia/bin/python webapp/app.py    # → http://localhost:8000
"""

import datetime
import json
import sys
import uuid
from collections import OrderedDict
from pathlib import Path

# Make the engine package importable no matter where the server is launched from.
_ENGINE = Path(__file__).resolve().parent.parent
if str(_ENGINE) not in sys.path:
    sys.path.insert(0, str(_ENGINE))

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from fyn.schema import TravelerProfile
from fyn.data_loader import load_database
from fyn.runner import run_profile
from fyn.renderer import _index, _lookup, _spec_line, _flags, _fallback_activities, stop_activities
from fyn.routing import route_line
from fyn.geo import coords_from_metadata, latlon_to_xy, load_bbox
from fyn.legs import build_route
from fyn.lexicon import SPECIES, wizard_payload
from fyn.prep import checklist
from fyn.monthinfo import month_panel
from fyn.rental import rental_section
from fyn.costs import budget_table
from webapp.forms import profile_from_form
from webapp.survey_config import EXPLAINERS, COST_FLOORS, ONE_OFFS, MONTH_NOTES

_HERE = Path(__file__).resolve().parent
_FIXTURES = _ENGINE / "tests" / "fixtures"

# Basemap bounding box (the projection source of truth, written by scripts/make_basemap.py).
BBOX = load_bbox(_HERE / "static" / "img" / "namibia-basemap.json")
# Windhoek is the practical hub the self-drive loop starts and ends at.
_WINDHOEK = (-22.5694, 17.0836)

# Short-lived store of rendered itineraries, so the "Download PDF" button can
# re-render the SAME plan without re-running the model. Bounded to cap memory;
# this is a single-process prototype cache, not durable storage.
_PLAN_CACHE: "OrderedDict[str, dict]" = OrderedDict()
_PLAN_CACHE_MAX = 200


def _cache_plan(ctx: dict) -> str:
    token = uuid.uuid4().hex
    _PLAN_CACHE[token] = ctx
    while len(_PLAN_CACHE) > _PLAN_CACHE_MAX:
        _PLAN_CACHE.popitem(last=False)
    return token

app = FastAPI(title="First Light")
app.mount("/static", StaticFiles(directory=_HERE / "static"), name="static")
templates = Jinja2Templates(directory=str(_HERE / "templates"))

# --- Private-preview gate ----------------------------------------------------
# The whole tool sits behind the shared preview cookie set by the main site's
# login. Unauthenticated visitors are bounced to LOGIN_URL. Config comes from
# env (GATE_SECRET, LOGIN_URL); see webapp/preview_gate.py. /healthz stays open
# for host health checks. Added last so it is the OUTERMOST layer (runs first).
from webapp.preview_gate import PreviewGateMiddleware

app.add_middleware(PreviewGateMiddleware)


@app.get("/healthz", include_in_schema=False)
def healthz():
    return PlainTextResponse("ok")

# --- Abuse / cost protection -------------------------------------------------
# /plan is the expensive endpoint: every call ships the vault to a model. Without
# a limit, a script (or a bored visitor) can hammer it and, on the Claude backend,
# run up a real bill. Limit per client IP. NOTE: behind a proxy (Vercel, nginx,
# Cloudflare) request.client.host is the PROXY's IP, so all users would share one
# bucket — when you deploy behind a proxy, switch key_func to read a trusted
# X-Forwarded-For header (and make sure the proxy strips client-supplied ones).
limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter


@app.exception_handler(RateLimitExceeded)
def _rate_limited(request: Request, exc: RateLimitExceeded):
    return HTMLResponse(
        "<h1>One moment.</h1><p>That's a lot of plans in a short time. "
        "Give it a minute and try again.</p>",
        status_code=429,
    )


# Free-text fields flow into the LLM prompt. Cap them so a huge paste can't bloat
# the prompt (cost) or pad an injection attempt. Generous, not stingy.
def _cap(s: str, n: int) -> str:
    return (s or "").strip()[:n]

# Menu options surfaced in the form (value, label) — mirror the Enums in schema.py.
# Survey v4: six interest chips (geology/water folded into images+species+activities,
# culture+history merged into People & past — see Survey-v4-Redesign.md, open calls 1+2).
PARTIES = [("solo", "Solo"), ("couple", "Couple"), ("family", "Family (with children)"), ("group", "Group")]
MODES = [("self-drive", "Self-drive"), ("guided", "Guided"), ("mix", "A mix of both"), ("fly-in", "Fly-in")]
INTERESTS = [
    ("wildlife", "Wildlife & safari"), ("landscape", "Big landscapes"),
    ("culture", "People & past"), ("adventure", "Adventure & active"),
    ("stargazing", "Stargazing"), ("birdwatching", "Birdwatching"),
]
ACCOMMODATION = [
    ("camping", "Camping / rooftop tent"), ("self-catering", "Self-catering"),
    ("lodge", "Lodges (catered comfort)"), ("fly-in", "Fly-in camps"),
]
CHARACTER = [
    ("disconnect", "Disconnect & slow down (off-grid, quiet)"),
    ("comfort", "Comfort & the little extras"),
    ("occasion", "Special occasion (honeymoon, anniversary)"),
]
PACES = [("keep-moving", "Keep moving"), ("mix", "A mix"), ("base-and-explore", "Base & explore (3+ nights)")]
DISCOVERY = [("classics", "The famous places, done properly"), ("mix", "A mix"),
             ("off-the-beaten-path", "Trade some famous stops for quiet ones")]
MONTHS = ["January", "February", "March", "April", "May", "June",
          "July", "August", "September", "October", "November", "December"]

# The wizard's client-side datasets: the species type-ahead lexicon and the survey
# config (hover explainers + the R3b budget guardrail's floors and one-off prices).
_LEXICON_JSON = json.dumps(wizard_payload(), ensure_ascii=False)
_SURVEY_JSON = json.dumps(
    {"explainers": EXPLAINERS, "cost_floors": COST_FLOORS, "one_offs": ONE_OFFS,
     "month_notes": MONTH_NOTES},
    ensure_ascii=False,
)


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    """Serve the questionnaire."""
    return templates.TemplateResponse(request, "index.html", {
        "parties": PARTIES, "modes": MODES, "interests": INTERESTS,
        "accommodation": ACCOMMODATION, "character": CHARACTER,
        "paces": PACES, "discovery": DISCOVERY, "months": MONTHS,
        "lexicon_json": _LEXICON_JSON, "survey_json": _SURVEY_JSON,
    })


def _xy(lat: float, lon: float) -> tuple[float, float]:
    x, y = latlon_to_xy(lat, lon, BBOX)
    return round(x, 2), round(y, 2)


# Map aspect (height/width). The basemap is an equirectangular crop, so this is
# just the bbox's degree ratio — used to compare horizontal & vertical gaps in
# the same unit (percent-of-width) when de-overlapping callouts.
_MAP_AY = (BBOX.north - BBOX.south) / (BBOX.east - BBOX.west)


def _place_callouts(labels: list[dict]) -> list[dict]:
    """Position each pin's callout so none overlap and all stay on the map.

    Greedy placement in percent-of-width units: try beside the pin, then step the
    callout down/up, then flip to the other side. A leader line (ax, ay) connects
    a displaced callout back to its pin. Computed server-side so the web view and
    the PDF place labels identically. Tuned for the report's ~720px map width.
    """
    CHAR, BASE, H, GAP = 1.0, 5.0, 3.6, 2.6          # callout size + spacing, % of width
    dy_steps = [0]
    for k in range(1, 7):
        dy_steps += [k * (H + 0.8), -k * (H + 0.8)]
    placed: list[tuple] = []

    def overlaps(b):
        return any(not (b[2] <= q[0] or b[0] >= q[2] or b[3] <= q[1] or b[1] >= q[3])
                   for q in placed)

    out = []
    for lab in sorted(labels, key=lambda l: l["y"]):     # top-to-bottom is stable & tidy
        w = BASE + len(lab["text"]) * CHAR
        px, py = lab["x"], lab["y"] * _MAP_AY
        chosen = anchor = None
        for side in (1, -1):
            for dy in dy_steps:
                cy = py + dy
                x0 = px + GAP if side == 1 else px - GAP - w
                box = (x0, cy - H / 2, x0 + w, cy + H / 2)
                if box[0] < 0 or box[2] > 100 or box[1] < 0 or box[3] > 100 * _MAP_AY:
                    continue
                if not overlaps(box):
                    chosen = box
                    anchor = (x0 if side == 1 else x0 + w, cy)
                    break
            if chosen:
                break
        if not chosen:                                    # give up gracefully: beside the pin
            x0 = px + GAP
            chosen = (x0, py - H / 2, x0 + w, py + H / 2)
            anchor = (x0, py)
        placed.append(chosen)
        out.append({**lab,
                    "cx": round((chosen[0] + chosen[2]) / 2, 2),
                    "cy": round((chosen[1] + chosen[3]) / 2 / _MAP_AY, 2),
                    "ax": round(anchor[0], 2), "ay": round(anchor[1] / _MAP_AY, 2)})
    return out


def _map_data(itinerary, area_idx, arrival_city: str) -> dict:
    """Project each circuit stop onto the basemap and snap the route to real roads.
    Stops without a usable coordinate are left off the map (still shown elsewhere)."""
    start_name = (arrival_city or "Windhoek").strip() or "Windhoek"
    pins = []
    waypoints = [(_WINDHOEK, start_name)]   # (latlon, name); hub at both ends
    for i, stop in enumerate(itinerary.circuit, start=1):
        entry = _lookup(area_idx, stop.area)
        coords = coords_from_metadata(entry.metadata) if entry else None
        if coords:
            x, y = _xy(*coords)
            pins.append({"n": i, "area": stop.area, "nights": stop.nights, "x": x, "y": y})
            waypoints.append((coords, stop.area))
    if not pins:
        return {"map_pins": [], "map_start": None, "map_route": "", "callouts": [],
                "legs": [], "total_km": 0, "estimated": False}
    waypoints.append((_WINDHOEK, start_name))
    sx, sy = _xy(*_WINDHOEK)
    start = {"x": sx, "y": sy, "name": start_name}

    # Real driving geometry + distances (cached; falls back to straight lines offline).
    route = build_route([w[0] for w in waypoints])
    route_pts = " ".join(f"{x},{y}" for x, y in (_xy(lat, lon) for lat, lon in route["geometry"]))
    legs = [{"from": waypoints[l["from_i"]][1], "to": waypoints[l["to_i"]][1], "km": l["km"]}
            for l in route["legs"]]

    # Non-overlapping callout positions (+ leader lines) for the pins and the hub.
    labels = [{"key": p["n"], "text": f'{p["area"]} · {p["nights"]}n', "x": p["x"], "y": p["y"]}
              for p in pins]
    labels.append({"key": "start", "text": start_name, "x": sx, "y": sy})
    callouts = _place_callouts(labels)

    return {"map_pins": pins, "map_start": start, "map_route": route_pts, "callouts": callouts,
            "legs": legs, "total_km": route["total_km"], "estimated": route["estimated"]}


# The vault is read-mostly and parsing 100+ markdown files per request is the single
# biggest cost on /plan, so load it once and reuse. Restart the server after editing
# vault records (same convention as the Garden Planner).
_DB = None


def _get_db():
    global _DB
    if _DB is None:
        _DB = load_database()
    return _DB


def _lead_weeks(travel_month: str) -> int | None:
    """Whole weeks from today to the 15th of the traveller's month (next occurrence)."""
    months = {m: i + 1 for i, m in enumerate(MONTHS)}
    target = months.get((travel_month or "").strip().capitalize())
    if not target:
        return None
    today = datetime.date.today()
    year = today.year + (1 if (target, 15) < (today.month, today.day) else 0)
    return max(0, (datetime.date(year, target, 15) - today).days // 7)


def _species_label(key: str) -> str:
    names = SPECIES.get(key, {}).get("names") or [key.replace("_", " ")]
    return names[0].capitalize()


def _brief(profile: TravelerProfile) -> dict:
    """The report's opening mirror: what the traveller told us, played back."""
    return {
        "party": profile.travel_party.value,
        "days": profile.trip_duration_days,
        "month": profile.travel_month,
        "interests": [i.value for i in profile.primary_interest],
        "species": [_species_label(k) for k in profile.wildlife_species],
        "freetext_wishes": profile.wildlife_freetext,
        "pull": profile.namibia_pull,
        "must_have": profile.must_have_text,
        "first_time": (profile.namibia_before or "") != "returning",
    }


def build_plan_context(profile: TravelerProfile, budget_total_eur: int | None = None) -> dict:
    """Run the engine and assemble everything the report template needs.
    Shared by the HTML view and the PDF export so the two never drift."""
    # Real Knowledge-Vault data; max_areas caps the prompt so it fits the local model's context.
    db = _get_db()
    result = run_profile(f"{profile.travel_month} trip", profile, db, max_areas=25)
    total_nights = sum(stop.nights for stop in result.itinerary.circuit) if result.itinerary else 0

    # Build polished per-stop content: the area's own description (vault prose), the model's
    # "why here", a discreet spec line and honest flags. Presented professionally, not as a dump.
    stops = []
    stop_zones: list[str] = []
    cost_stops: list[dict] = []
    map_block = {"map_pins": [], "map_start": None, "map_route": "", "legs": [], "total_km": 0}
    lodge_idx = _index(db.lodges)
    area_idx = _index(db.areas)
    if result.itinerary:
        for stop in result.itinerary.circuit:
            entry = _lookup(area_idx, stop.area)
            stops.append({
                "area": stop.area,
                "nights": stop.nights,
                "description": str(entry.metadata.get("unique_character") or "").strip() if entry else "",
                "why": stop.summary or "",
                "spec": _spec_line(entry) if entry else "",
                "flags": _flags(entry, profile) if entry else [],
                "activities": stop_activities(entry, profile),
                "website": (entry.metadata.get("website") if entry else None) or None,
            })
            zone = str(entry.metadata.get("zone") or "").strip().lower() if entry else ""
            if zone and zone not in stop_zones:
                stop_zones.append(zone)
            rng = entry.metadata.get("budget_range_per_night_usd") if entry else None
            cost_stops.append({"area": stop.area, "nights": stop.nights,
                               "range": rng if isinstance(rng, dict) else None})
        map_block = _map_data(result.itinerary, area_idx, profile.arrival_city)

    # Day activity options: use the model's mood-labelled options, else fall back to the area's
    # real activities so a day is never empty.
    days = []
    if result.itinerary:
        for day in result.itinerary.days:
            opts = [(o.mood, o.activity) for o in day.activity_options]
            if not opts:
                opts = _fallback_activities(_lookup(area_idx, day.area))
            lentry = _lookup(lodge_idx, day.lodge) if day.lodge else None
            days.append({
                "day": day.day, "area": day.area,
                "lodge": day.lodge, "lodge_reason": day.lodge_reason, "options": opts,
                "lodge_website": (lentry.metadata.get("website") if lentry else None) or None,
            })

    route = route_line(result.itinerary, profile.arrival_city) if result.itinerary else ""

    # The gateway card: nearly every trip starts and ends in Windhoek (or Walvis Bay),
    # so the report opens the road with the gateway's own vault note when we have one.
    gateway = None
    gw_entry = _lookup(area_idx, profile.arrival_city or "Windhoek")
    if gw_entry is not None:
        gateway = {
            "name": gw_entry.name,
            "description": str(gw_entry.metadata.get("unique_character") or "").strip(),
            "activities": stop_activities(gw_entry, profile, limit=5),
            "spec": _spec_line(gw_entry),
            "website": gw_entry.metadata.get("website") or None,
        }

    # Survey v4 — the premium layer (spec §12). All deterministic: rule-based checklist,
    # curated rental data, computed month panel, real-route budget table, profile mirror.
    has_plan = bool(result.itinerary)
    return {
        "result": result, "error": result.error, "total_nights": total_nights,
        "stops": stops, "days": days, "route": route, **map_block,
        "brief": _brief(profile),
        "gateway": gateway if has_plan else None,
        "rental": rental_section(profile) if has_plan else None,
        "prep": checklist(profile, stop_zones, lead_weeks=_lead_weeks(profile.travel_month)) if has_plan else [],
        "month_panel": month_panel(profile.travel_month, stop_zones) if (has_plan and stop_zones) else None,
        "budget": budget_table(cost_stops, float(map_block.get("total_km") or 0), profile,
                               budget_total_eur) if has_plan else None,
    }


@app.post("/plan", response_class=HTMLResponse)
@limiter.limit("8/minute;60/day")   # per-IP: a real visitor never hits this; a script does
def plan(
    request: Request,
    trip_duration_days: int = Form(...),
    travel_month: str = Form(...),
    travel_party: str = Form(...),
    children_ages: str = Form(default=""),
    group_size: int | None = Form(default=None),
    arrival_city: str = Form(default="Windhoek"),
    namibia_before: str = Form(default=""),
    previous_experience: str = Form(default=""),
    budget_total_eur: int = Form(...),          # total trip budget per person, in EUR
    travel_mode: str = Form(...),
    primary_interest: list[str] = Form(default=[]),
    interest_priority: str = Form(default=""),  # chosen interests, comma-sep, highest priority first
    # Trip-shape block
    accommodation_style: list[str] = Form(default=[]),
    pace_preference: str = Form(default=""),
    trip_character: list[str] = Form(default=[]),
    discovery_appetite: str = Form(default=""),
    # v4 — getting around
    road_comfort: str = Form(default=""),
    max_drive_hours: str = Form(default=""),
    tour_style: str = Form(default=""),
    # v4 — animal wish list + wildlife branch
    wildlife_wishlist: str = Form(default=""),   # CSV of typed/tapped terms
    sighting_style: str = Form(default=""),
    tracking_on_foot: str = Form(default=""),
    carnivore_centres: str = Form(default=""),
    # v4 — landscape branch
    landscape_images: list[str] = Form(default=[]),
    light_priority: str = Form(default=""),
    # v4 — people & past
    people_encounters: list[str] = Form(default=[]),
    engagement_style: str = Form(default=""),
    # v4 — adventure
    adventure_activities: list[str] = Form(default=[]),
    canyon_commitment: str = Form(default=""),
    comfort_floor: str = Form(default=""),
    # v4 — stargazing + birding
    astro_level: str = Form(default=""),
    star_bed: str = Form(default=""),
    birding_focus: list[str] = Form(default=[]),
    # v4 — everyone
    conservation_depth: str = Form(default=""),
    structure_level: str = Form(default=""),
    couple_dynamic: str = Form(default=""),
    solo_style: str = Form(default=""),
    party_notes: list[str] = Form(default=[]),
    africa_before: str = Form(default=""),
    namibia_pull: str = Form(default=""),
    diet: list[str] = Form(default=[]),
    food_interest: str = Form(default=""),
    drone: str = Form(default=""),
    region_focus: str = Form(default=""),
    budget_acknowledged: str = Form(default=""),
    vehicle_budgeted: str = Form(default=""),
    # Special occasion follow-up
    occasion_type: str = Form(default=""),
    occasion_note: str = Form(default=""),
    # Follow-up free text
    must_have_text: str = Form(default=""),
    avoid_text: str = Form(default=""),
):
    """Build a profile from the form (webapp/forms.py), run the engine, render the report."""
    try:
        profile = profile_from_form(
            trip_duration_days=trip_duration_days, travel_month=travel_month,
            travel_party=travel_party, children_ages=children_ages, group_size=group_size,
            arrival_city=arrival_city, namibia_before=namibia_before,
            previous_experience=previous_experience, budget_total_eur=budget_total_eur,
            travel_mode=travel_mode, primary_interest=primary_interest,
            interest_priority=interest_priority, accommodation_style=accommodation_style,
            pace_preference=pace_preference, trip_character=trip_character,
            discovery_appetite=discovery_appetite, road_comfort=road_comfort,
            max_drive_hours=max_drive_hours, tour_style=tour_style,
            wildlife_wishlist=wildlife_wishlist, sighting_style=sighting_style,
            tracking_on_foot=tracking_on_foot, carnivore_centres=carnivore_centres,
            landscape_images=landscape_images, light_priority=light_priority,
            people_encounters=people_encounters, engagement_style=engagement_style,
            adventure_activities=adventure_activities, canyon_commitment=canyon_commitment,
            comfort_floor=comfort_floor, astro_level=astro_level, star_bed=star_bed,
            birding_focus=birding_focus, conservation_depth=conservation_depth,
            structure_level=structure_level, couple_dynamic=couple_dynamic,
            solo_style=solo_style, party_notes=party_notes, africa_before=africa_before,
            namibia_pull=namibia_pull, diet=diet, food_interest=food_interest, drone=drone,
            region_focus=region_focus, budget_acknowledged=budget_acknowledged,
            vehicle_budgeted=vehicle_budgeted, occasion_type=occasion_type,
            occasion_note=occasion_note, must_have_text=must_have_text, avoid_text=avoid_text,
        )
    except ValidationError as exc:
        return templates.TemplateResponse(request, "result.html", {"result": None, "error": str(exc)})

    ctx = build_plan_context(profile, budget_total_eur=budget_total_eur)
    # Stash the rendered plan so "Download PDF" can re-use it without re-running the model.
    token = _cache_plan(ctx) if ctx.get("result") and ctx["result"].itinerary else None
    return templates.TemplateResponse(request, "result.html", {**ctx, "pdf_token": token})


@app.get("/plan/pdf", include_in_schema=False)
def plan_pdf(request: Request, token: str = ""):
    """Render a previously-generated plan (by token) to a downloadable PDF."""
    ctx = _PLAN_CACHE.get(token)
    if not ctx:
        return HTMLResponse(
            "<h1>This itinerary has expired.</h1><p>Go back and generate it again, "
            "then download straight away.</p>",
            status_code=410,
        )
    try:
        # ImportError if the package is absent; OSError if its native libraries
        # (pango/cairo/gdk-pixbuf) can't be loaded — handle both as "unavailable".
        from weasyprint import HTML
    except Exception:
        return HTMLResponse(
            "<h1>PDF export isn't available.</h1><p>The server is missing WeasyPrint "
            "or its pango/cairo libraries.</p>",
            status_code=501,
        )
    # Render the SAME template to a string, in print mode (white page, no JS),
    # with a file:// static base so WeasyPrint resolves the CSS, fonts and basemap.
    static_uri = (_HERE / "static").as_uri()
    html = templates.env.get_template("result.html").render(
        {**ctx, "request": request, "pdf": True, "static": static_uri, "pdf_token": None}
    )
    pdf_bytes = HTML(string=html, base_url=str(_HERE)).write_pdf()
    return Response(
        pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="namibia-itinerary.pdf"'},
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
