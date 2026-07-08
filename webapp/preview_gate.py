"""
Shared private-preview gate for Olli's Wildlife FastAPI tools.

One shared password protects the whole ecosystem. The password is checked once,
on the MAIN SITE (Vercel /api/login), which sets a signed `ow_preview` cookie
scoped to the parent domain. This middleware does NOT check the password — it
only verifies that signed cookie and, if it's missing/invalid, bounces the
visitor to the central login page, remembering where they were headed.

Cookie contract — IDENTICAL across this file, the site's middleware.js, and
api/login.js. Changing it here means changing it there too:

    cookie name : ow_preview
    cookie value: v1.<exp>.<sig>
    exp         : Unix expiry in SECONDS (base-10 ASCII)
    signed msg  : "ow_preview.v1.<exp>"   (UTF-8, no trailing newline)
    sig         : lowercase hex HMAC-SHA256(GATE_SECRET, msg)
    verify      : split into 3 parts, recompute sig, constant-time compare,
                  reject if now > exp

Config (env vars, all overridable via constructor for tests):
    GATE_SECRET   shared signing secret — MUST match the site + every tool host
    LOGIN_URL     absolute URL of the central login (e.g. https://example.com/login)
    GATE_DISABLED "1" disables the gate — ONLY honoured outside production
                  (APP_ENV must not be "production"); for local dev only
    APP_ENV       "production" in prod; anything else (default) is treated as dev

NOTE: this is a hand-kept twin of the Garden Planner's copy at
02-Products/bird-garden/06-Garden-Planner-Tool/app/webapp/preview_gate.py —
keep the two byte-for-byte identical.
"""

import hashlib
import hmac
import logging
import os
import time
from urllib.parse import quote

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import RedirectResponse

COOKIE_NAME = "ow_preview"

log = logging.getLogger("preview_gate")


def _sign(secret: str, exp: int) -> str:
    """Lowercase-hex HMAC-SHA256 over the canonical message."""
    msg = f"{COOKIE_NAME}.v1.{exp}".encode("utf-8")
    return hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def make_cookie_value(secret: str, exp: int) -> str:
    """Build a signed cookie value. Used by the site to issue, by tests to forge."""
    return f"v1.{exp}.{_sign(secret, exp)}"


def verify_cookie(value, secret: str, now: int) -> bool:
    """True iff `value` is a well-formed, correctly-signed, unexpired cookie."""
    if not value or not secret:
        return False
    parts = value.split(".")
    if len(parts) != 3:
        return False
    ver, exp, sig = parts
    if ver != "v1" or not exp.isdigit():
        return False
    expected = _sign(secret, int(exp))
    if not hmac.compare_digest(sig, expected):
        return False
    return now <= int(exp)


class PreviewGateMiddleware(BaseHTTPMiddleware):
    def __init__(
        self,
        app,
        *,
        secret=None,
        login_url=None,
        disabled=None,
        exempt_paths=("/healthz",),
    ):
        super().__init__(app)
        self.secret = secret if secret is not None else os.environ.get("GATE_SECRET")
        # strip(): a trailing newline pasted into a dashboard would break HMAC parity.
        if self.secret:
            self.secret = self.secret.strip()
        self.login_url = login_url or os.environ.get("LOGIN_URL", "/login")
        self.exempt_paths = set(exempt_paths)

        if disabled is None:
            in_prod = os.environ.get("APP_ENV", "development").lower() == "production"
            disabled = (os.environ.get("GATE_DISABLED") == "1") and not in_prod
        self.disabled = disabled

        if self.disabled:
            log.warning("PREVIEW GATE DISABLED — every request is allowed through. "
                        "This must never be set in production.")
        elif not self.secret:
            log.warning("PREVIEW GATE has no GATE_SECRET — failing CLOSED, all "
                        "requests will be bounced to login until it is set.")

    async def dispatch(self, request, call_next):
        if self.disabled or request.url.path in self.exempt_paths:
            return await call_next(request)

        cookie = request.cookies.get(COOKIE_NAME)
        if self.secret and verify_cookie(cookie, self.secret, int(time.time())):
            return await call_next(request)

        target = str(request.url)
        sep = "&" if "?" in self.login_url else "?"
        return RedirectResponse(
            f"{self.login_url}{sep}next={quote(target, safe='')}",
            status_code=302,
        )
