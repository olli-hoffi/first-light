"""
A fast smoke test for the web front-end: the home page renders the questionnaire.

We use FastAPI's TestClient, which exercises the app WITHOUT starting a real server and WITHOUT
calling the model (GET / does no model work). The POST /plan route is intentionally NOT tested here,
because it runs the live local model (slow, non-deterministic) — that path is covered by the engine's
own tests plus the manual acceptance run.
"""

from types import SimpleNamespace

from fastapi.testclient import TestClient

from webapp.app import _PLAN_CACHE, _map_data, _place_callouts, app, templates

client = TestClient(app)

# Actually try to import it — find_spec isn't enough, because WeasyPrint imports
# fine as a module but fails at runtime if its native libs (pango/cairo) are
# missing, which is exactly the case the endpoint guards against.
try:
    import weasyprint  # noqa: F401
    _HAS_WEASYPRINT = True
except Exception:
    _HAS_WEASYPRINT = False


def test_home_renders_the_questionnaire():
    response = client.get("/")
    assert response.status_code == 200
    assert "First Light" in response.text                # the headline
    assert 'name="trip_duration_days"' in response.text   # the form is present
    assert "/static/variables.css" in response.text       # the brand stylesheet is linked
    # Survey v4: the animal wish list (type-ahead) and its lexicon are on the page
    assert 'id="wish-input"' in response.text
    assert "window.LEXICON" in response.text
    assert 'name="road_comfort"' in response.text         # the gravel/4x4 question exists
    assert 'name="conservation_depth"' in response.text   # the brand axis exists


# --- Survey v4: the plan context carries the premium-report blocks -----------
# (no model, no vault: run_profile and the DB loader are monkeypatched)

def test_plan_context_carries_v4_report_blocks(monkeypatch):
    from fyn.schema import TravelerProfile, Itinerary, CircuitStop, ItineraryDay
    from fyn.data_loader import Database, Entry
    import webapp.app as appmod

    area = Entry(name="Etosha National Park", kind="area",
                 metadata={"zone": "north", "unique_character": "The pan.",
                           "budget_range_per_night_usd": {"from": 40, "to": 200}},
                 body="", source="t")
    db = Database(areas=[area], lodges=[], experiences=[])
    itin = Itinerary(title="t", why_this_circuit="x",
                     circuit=[CircuitStop(area="Etosha National Park", nights=3)],
                     days=[ItineraryDay(day=1, area="Etosha National Park")],
                     honest_caveats=["dry"])
    fake = SimpleNamespace(itinerary=itin, error=None, report=None)
    monkeypatch.setattr(appmod, "_get_db", lambda: db)
    monkeypatch.setattr(appmod, "run_profile", lambda *a, **k: fake)

    profile = TravelerProfile(
        trip_duration_days=8, travel_month="August", travel_party="couple",
        budget_per_person_per_day_usd=250, travel_mode="self-drive",
        primary_interest=["wildlife"], wildlife_species=["cheetah"], drone=True,
    )
    ctx = appmod.build_plan_context(profile, budget_total_eur=2500)
    assert ctx["brief"]["species"] == ["Cheetah"]
    assert ctx["rental"] and ctx["rental"]["primary"]["key"] in ("2wd", "4x4", "4x4_camp")
    assert any("driving permit" in i["title"].lower() or "licence" in i["title"].lower()
               or "permit" in i["title"].lower() for i in ctx["prep"])   # IDP / drone items
    assert ctx["month_panel"] and ctx["month_panel"]["zones"][0]["zone"] == "north"
    assert ctx["budget"]["verdict"] in ("within", "tight", "over", "unknown")


# --- Map projection over a fake itinerary (no model) -------------------------

def _entry(name, coordinates):
    return SimpleNamespace(name=name, metadata={"coordinates": coordinates})


def _fake_itinerary():
    circuit = [
        SimpleNamespace(area="Etosha National Park", nights=3, summary="why etosha"),
        SimpleNamespace(area="Sossusvlei", nights=2, summary="why sossus"),
        SimpleNamespace(area="Nowhere", nights=1, summary="no coords"),  # dropped from map
    ]
    return SimpleNamespace(
        title="A Test Loop", why_this_circuit="because.", circuit=circuit,
        experiences_to_prebook=[], honest_caveats=["It is dry."],
    )


def _stub_route(monkeypatch):
    """Stop _map_data from calling the live routing service during tests."""
    def fake(points):
        return {
            "legs": [{"from_i": i, "to_i": i + 1, "km": 100.0, "source": "cache"}
                     for i in range(len(points) - 1)],
            "geometry": [list(p) for p in points],
            "total_km": 100 * (len(points) - 1), "estimated": False,
        }
    monkeypatch.setattr("webapp.app.build_route", fake)


def test_map_data_projects_stops_and_drops_uncoordinated(monkeypatch):
    _stub_route(monkeypatch)
    itin = _fake_itinerary()
    idx = {
        "etosha national park": _entry("Etosha National Park", "18°51′S 16°19′E"),
        "sossusvlei": _entry("Sossusvlei", "24°44′23″S 15°17′16″E"),
        "nowhere": _entry("Nowhere", ""),  # no usable coordinate
    }
    data = _map_data(itin, idx, "Windhoek")
    pins = data["map_pins"]
    assert [p["area"] for p in pins] == ["Etosha National Park", "Sossusvlei"]  # Nowhere dropped
    assert pins[0]["n"] == 1 and pins[1]["n"] == 2                              # keep circuit order
    for p in pins:
        assert 0 <= p["x"] <= 100 and 0 <= p["y"] <= 100
    assert data["map_start"]["name"] == "Windhoek"
    assert data["map_route"]                          # a polyline points string was built
    # legs run hub -> Etosha -> Sossusvlei -> hub (3 legs), with a total distance
    assert len(data["legs"]) == 3 and data["total_km"] == 300
    # a callout per stop + the hub, each with a placed position
    assert len(data["callouts"]) == 3
    assert all("cx" in c and "cy" in c for c in data["callouts"])


def test_callouts_never_overlap():
    # Two pins almost on top of each other must still get readable, separate callouts.
    labels = [
        {"key": 1, "text": "Swakopmund · 2n", "x": 22.0, "y": 48.0},
        {"key": 2, "text": "Walvis Bay · 1n", "x": 22.2, "y": 48.4},
        {"key": 3, "text": "Sossusvlei · 2n", "x": 27.0, "y": 65.0},
    ]
    placed = _place_callouts(labels)
    # estimate each callout's box and assert no two overlap
    AY = (_map_data.__globals__["BBOX"].north - _map_data.__globals__["BBOX"].south) / \
         (_map_data.__globals__["BBOX"].east - _map_data.__globals__["BBOX"].west)
    boxes = []
    for c in placed:
        w = 5.0 + len(c["text"]) * 1.0
        cx, cyw = c["cx"], c["cy"] * AY
        boxes.append((cx - w / 2, cyw - 1.8, cx + w / 2, cyw + 1.8))
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            a, b = boxes[i], boxes[j]
            overlap = not (a[2] <= b[0] or a[0] >= b[2] or a[3] <= b[1] or a[1] >= b[3])
            assert not overlap, f"callouts {i} and {j} overlap"


def test_map_data_empty_when_no_coordinates(monkeypatch):
    _stub_route(monkeypatch)
    itin = SimpleNamespace(circuit=[SimpleNamespace(area="Nowhere", nights=1, summary="")])
    data = _map_data(itin, {"nowhere": _entry("Nowhere", "")}, "Windhoek")
    assert data["map_pins"] == [] and data["map_start"] is None and data["legs"] == []


# --- Template renders the map section without the model -----------------------

def _fake_ctx():
    itin = _fake_itinerary()
    result = SimpleNamespace(itinerary=itin, report=None, error=None)
    return {
        "result": result, "error": None, "total_nights": 6,
        "stops": [{"area": s.area, "nights": s.nights, "description": "", "why": s.summary,
                   "spec": "", "flags": [], "activities": [],
                   "website": "https://example.com" if s.area == "Etosha National Park" else None}
                  for s in itin.circuit],
        "days": [],
        "route": "Windhoek → Etosha → Sossusvlei → Windhoek",
        "map_pins": [{"n": 1, "area": "Etosha National Park", "nights": 3, "x": 35.0, "y": 16.0},
                     {"n": 2, "area": "Sossusvlei", "nights": 2, "x": 27.0, "y": 65.0}],
        "map_start": {"x": 40.5, "y": 46.9, "name": "Windhoek"},
        "map_route": "40.5,46.9 35.0,16.0 27.0,65.0 40.5,46.9",
        "callouts": [{"key": 1, "text": "Etosha National Park · 3n", "x": 35.0, "y": 16.0,
                      "cx": 50.0, "cy": 16.0, "ax": 40.0, "ay": 16.0},
                     {"key": 2, "text": "Sossusvlei · 2n", "x": 27.0, "y": 65.0,
                      "cx": 42.0, "cy": 65.0, "ax": 32.0, "ay": 65.0},
                     {"key": "start", "text": "Windhoek", "x": 40.5, "y": 46.9,
                      "cx": 55.0, "cy": 46.9, "ax": 45.0, "ay": 46.9}],
        "legs": [{"from": "Windhoek", "to": "Etosha National Park", "km": 487.0},
                 {"from": "Etosha National Park", "to": "Sossusvlei", "km": 900.0}],
        "total_km": 1387, "estimated": False,
    }


def test_result_template_renders_map():
    html = templates.env.get_template("result.html").render(
        {**_fake_ctx(), "request": None, "pdf": False, "static": "/static", "pdf_token": "abc"}
    )
    assert 'class="map-figure"' in html
    assert "namibia-basemap.jpg" in html
    assert 'data-stop="1"' in html and 'data-stop="2"' in html
    assert "Windhoek" in html
    assert "/plan/pdf?token=abc" in html        # the download button is wired
    assert "map.js" in html                      # interactivity is loaded on the web view
    assert "km driving" in html                  # the distance summary is shown
    assert "1,387" in html                       # total distance, thousands-formatted
    assert 'class="map-callout' in html          # de-overlapped callouts render
    assert "https://example.com" in html         # the destination weblink is shown
    assert "website ↗" in html


# --- PDF endpoint ------------------------------------------------------------

def test_plan_pdf_expired_token():
    resp = client.get("/plan/pdf?token=does-not-exist")
    assert resp.status_code == 410


def test_plan_pdf_renders_or_reports_missing_dep():
    token = "test-token-pdf"
    _PLAN_CACHE[token] = _fake_ctx()
    try:
        resp = client.get(f"/plan/pdf?token={token}")
        if _HAS_WEASYPRINT:
            assert resp.status_code == 200
            assert resp.headers["content-type"] == "application/pdf"
            assert resp.content[:4] == b"%PDF"
        else:
            assert resp.status_code == 501
    finally:
        _PLAN_CACHE.pop(token, None)
