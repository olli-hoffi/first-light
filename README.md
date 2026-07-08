# First Light

Ein KI-gestützter Reiseplaner für Namibia. Ein adaptiver Fragebogen erfasst das Reiseprofil, und die
Engine baut daraus eine ehrliche, personalisierte Namibia-Route, ausschließlich aus einer kuratierten
Wissensbasis zusammengesetzt, nie erfunden.

First Light turns a traveler profile into an honest, personalised Namibia itinerary, assembled only
from a curated database and never invented. An adaptive questionnaire builds the profile, filters
shortlist the database, a local LLM matches and sequences the stops, OSRM draws the real driving
route on a relief map of Namibia, and the whole plan exports to PDF.

## Screens

<p align="center">
  <img src="docs/screenshots/01-questionnaire.png" width="85%" alt="The adaptive questionnaire, one question at a time">
</p>
<p align="center">
  <img src="docs/screenshots/02-plan-top.png" width="46%" alt="The generated itinerary: headline, the model's rationale, and the circuit">
  <img src="docs/screenshots/03-route-map.png" width="46%" alt="The route drawn on a relief map of Namibia, with real road distances">
</p>

*(The itinerary above was generated end to end from the bundled sample vault by the local model.)*

## What it does

- An adaptive questionnaire that captures interests, pace, budget, month, and traveler type
- A curated knowledge base of areas, lodges, and experiences, read as markdown with YAML frontmatter
- Filters that shortlist the database, then a local LLM that matches and sequences stops into a route
- OSRM routing along the real roads, drawn on a textured relief map with brand pins and a scale bar
- PDF export of the finished plan (WeasyPrint)

## The data

The real product reads Olli's Wildlife's private, curated Knowledge-Vault in place. **This public repo
ships a small sample vault** (`sample-vault/`) with a handful of well-known public places (Etosha,
Sossusvlei, Fish River Canyon, Swakopmund) so the tool runs standalone. Point it at another vault
with the `FYN_VAULT` environment variable, or drop the repo inside the full vault.

## Run it

Python 3.12+. The engine, filters, routing, and rendering run offline; only the final matching step
needs a local LLM.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
GATE_DISABLED=1 .venv/bin/python webapp/app.py     # serves http://localhost:8000 on the sample vault
```

`GATE_DISABLED=1` skips the private-preview login gate for local use. For a **full itinerary**, run
[Ollama](https://ollama.com) locally: it is the default LLM backend (`qwen3`), free and on-device. A
Claude-API backend is prepared behind the same interface but not wired. PDF export needs the system
libraries pango/cairo (`brew install pango` on macOS); without them `/plan/pdf` returns a clear 501
and the rest of the app keeps working.

## Tests

```bash
.venv/bin/python -m pytest tests/ -q      # 218 passed
```

The suite injects a fake LLM backend and uses fixtures, so it runs fully offline.

## Layout

- `fyn/` — the engine: `schema`, `data_loader`, `filters`, `matching`, `geo`, `legs`/`routing`,
  `prompt_builder`, `renderer`, and a swappable `llm` backend
- `webapp/` — the FastAPI app: questionnaire, report, route map, and PDF
- `sample-vault/` — the small demo dataset this repo ships with
- `tests/` — 218 tests with fictional fixtures

## How it was built

I did the concept, the product decisions, the itinerary logic, and the sign-off myself; the
implementation was written together with AI coding agents (Claude Code and Codex).
