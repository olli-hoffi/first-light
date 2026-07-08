"""
Tests for the driving-leg helper: cache keys are direction-independent, the
offline estimate is sane, and build_route chains legs without hitting the network.
"""

import fyn.legs as legs


def test_key_is_direction_independent():
    a, b = (-22.57, 17.09), (-18.85, 16.32)
    assert legs._key(a, b) == legs._key(b, a)


def test_haversine_windhoek_to_swakopmund():
    # straight-line Windhoek -> Swakopmund is ~250 km (road is ~360)
    d = legs._haversine_km((-22.57, 17.09), (-22.68, 14.53))
    assert 240 < d < 270


def test_build_route_chains_legs_without_network(monkeypatch):
    # Stub the per-leg lookup so no HTTP happens.
    monkeypatch.setattr(legs, "get_leg",
                        lambda a, b: {"km": 100.0, "geometry": [list(a), list(b)], "source": "cache"})
    pts = [(-22.57, 17.09), (-18.85, 16.32), (-24.74, 15.29), (-22.57, 17.09)]
    route = legs.build_route(pts)
    assert len(route["legs"]) == 3
    assert route["total_km"] == 300
    assert route["estimated"] is False
    # geometry is joined end to end without duplicating shared vertices
    assert route["geometry"][0] == list(pts[0])
    assert len(route["geometry"]) == 4


def test_build_route_marks_estimate(monkeypatch):
    monkeypatch.setattr(legs, "get_leg",
                        lambda a, b: {"km": 50.0, "geometry": [list(a), list(b)], "source": "estimate"})
    route = legs.build_route([(-22.5, 17.0), (-23.0, 17.5)])
    assert route["estimated"] is True
