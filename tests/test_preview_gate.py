"""
Tests for the shared private-preview gate (webapp/preview_gate.py).

Two layers:
  1. verify_cookie() — the pure HMAC contract. Includes a KNOWN-ANSWER VECTOR
     that pins the exact bytes, so this file is the canonical fixture the
     JS side (middleware.js / api/login.js) must also satisfy.
  2. PreviewGateMiddleware — the bounce-to-login behaviour, via TestClient.

This file is the twin of the Garden Planner's copy — keep them identical.
"""

import time

import pytest
from fastapi import FastAPI
from fastapi.responses import PlainTextResponse
from fastapi.testclient import TestClient

from webapp.preview_gate import (
    COOKIE_NAME,
    PreviewGateMiddleware,
    make_cookie_value,
    verify_cookie,
)

SECRET = "testsecret"
FAR_FUTURE = 2_000_000_000  # year 2033
NOW = 1_700_000_000          # a fixed "now" well before FAR_FUTURE

# Known-answer vector — independently computed; do NOT regenerate from the code
# under test. If this breaks, the wire format changed and the JS side will
# disagree. msg signed = "ow_preview.v1.2000000000", HMAC-SHA256, key "testsecret".
KNOWN_GOOD = (
    "v1.2000000000."
    "656559091b4a46045b8e4ae1b275d34c79dce41f90503454623eb66f009fec15"
)


# ---- verify_cookie: the pure contract --------------------------------------

def test_known_answer_vector_verifies():
    assert verify_cookie(KNOWN_GOOD, SECRET, NOW) is True


def test_roundtrip_make_then_verify():
    value = make_cookie_value(SECRET, FAR_FUTURE)
    assert value == KNOWN_GOOD          # make_cookie_value matches the vector
    assert verify_cookie(value, SECRET, NOW) is True


def test_expired_cookie_rejected():
    value = make_cookie_value(SECRET, exp=NOW - 1)
    assert verify_cookie(value, SECRET, NOW) is False


def test_exactly_at_expiry_still_valid():
    # now <= exp is valid; the boundary second is accepted.
    value = make_cookie_value(SECRET, exp=NOW)
    assert verify_cookie(value, SECRET, NOW) is True


def test_tampered_signature_rejected():
    bad = KNOWN_GOOD[:-1] + ("0" if KNOWN_GOOD[-1] != "0" else "1")
    assert verify_cookie(bad, SECRET, NOW) is False


def test_wrong_secret_rejected():
    assert verify_cookie(KNOWN_GOOD, "not-the-secret", NOW) is False


def test_wrong_version_rejected():
    value = make_cookie_value(SECRET, FAR_FUTURE).replace("v1.", "v2.", 1)
    assert verify_cookie(value, SECRET, NOW) is False


@pytest.mark.parametrize("value", ["", None, "garbage", "v1.onlytwo", "v1.x.y.z", "v1.notanumber.abcd"])
def test_malformed_values_rejected(value):
    assert verify_cookie(value, SECRET, NOW) is False


# ---- PreviewGateMiddleware: bounce behaviour -------------------------------

def _client(**kwargs):
    # Explicit disabled=False so these tests never inherit GATE_DISABLED from env.
    kwargs.setdefault("disabled", False)
    app = FastAPI()
    app.add_middleware(PreviewGateMiddleware, secret=SECRET, login_url="https://site.test/login", **kwargs)

    @app.get("/")
    def home():
        return PlainTextResponse("secret content")

    @app.get("/healthz")
    def health():
        return PlainTextResponse("ok")

    # follow_redirects off so we can inspect the 302 to the external login.
    return TestClient(app, follow_redirects=False)


def test_no_cookie_bounces_to_login_with_next():
    r = _client().get("/")
    assert r.status_code == 302
    loc = r.headers["location"]
    assert loc.startswith("https://site.test/login?next=")
    assert "secret content" not in r.text


def test_valid_cookie_passes_through():
    c = _client()
    c.cookies.set(COOKIE_NAME, KNOWN_GOOD)
    r = c.get("/")
    assert r.status_code == 200
    assert "secret content" in r.text


def test_expired_cookie_bounces():
    c = _client()
    c.cookies.set(COOKIE_NAME, make_cookie_value(SECRET, exp=int(time.time()) - 10))
    assert c.get("/").status_code == 302


def test_healthz_is_exempt():
    assert _client().get("/healthz").status_code == 200


def test_disabled_gate_lets_everything_through():
    c = _client(disabled=True)
    assert c.get("/").status_code == 200


def test_missing_secret_fails_closed():
    # No secret, not disabled → cannot validate → everyone bounces.
    app = FastAPI()
    app.add_middleware(PreviewGateMiddleware, secret=None, login_url="https://site.test/login", disabled=False)

    @app.get("/")
    def home():
        return PlainTextResponse("secret content")

    r = TestClient(app, follow_redirects=False).get("/")
    assert r.status_code == 302
