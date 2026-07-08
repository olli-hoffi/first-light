"""
Test setup shared by the whole suite.

The web app (webapp/app.py) now sits behind the private-preview gate, which
reads its config from env at import time. For tests we disable the gate so the
existing webapp smoke tests exercise the real routes without a login cookie.
The gate's OWN behaviour is covered explicitly in test_preview_gate.py, which
constructs its middleware with explicit config and never relies on this.
"""

import os

# Must be set before webapp.app is imported (conftest loads before test modules).
os.environ.setdefault("GATE_DISABLED", "1")
