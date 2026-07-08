# First Light — Engine Build: Learning Log

A detailed, plain-English companion to the engine we're building — written for you to learn from
and refer back to, assuming no prior experience. Each increment has three parts:

- **Concepts** — every technical term used in that step: what it is **and why we need it**.
- **What we did** — exactly what we built and ran, in order, with the reasoning behind each choice.
- **Resources** — free / open-source first, then DataCamp, for that increment's topics.

Read a section next to the file it describes. Nothing here needs memorising.

---

## What we're building (the big picture)

The **recommendation engine** behind *First Light*: a small program that takes a traveler's
answers (a "profile") and returns a personalised, honest Namibia itinerary, built **only** from your
curated database — never inventing lodges or facts.

We build it **engine first**: a standalone Python program now, with no website. The Next.js website
will wrap this engine later. The design is **Approach A** — our own code applies a few hard, factual
filters (budget, season, travel mode), then sends the traveler profile plus the database to Claude
in a single request, and Claude writes the itinerary. The one-line philosophy: **code handles the
facts, Claude handles the judgment.**

Build order — each step produces something you can run:

1. Project setup + data models — **done**
2. data_loader — read the real data — **done**
3. dev fixtures so the engine has data to run on — **done**
4. filters — the hard filters, with tests — **done**
5. prompt_builder + engine — the LLM call, built local-first with Ollama (Claude swappable later) — **done**
6. renderer + evals — readable output + automated quality checks — **done**
7. run real test profiles end-to-end

---

## Increment 1 — Project setup + the data models

### Concepts

**Virtual environment (venv).**
A self-contained folder that holds a private copy of Python plus only the libraries this one project
uses. *Why we need it:* if every project shared one global pile of libraries, upgrading a library for
project A could silently break project B (they might need different versions). A venv walls this
project off so its tools can't clash with anything else on your machine, and so the exact set is
reproducible later.

**Library (a.k.a. package / dependency).**
Code other people wrote that we install and reuse instead of writing ourselves — e.g. *Pydantic*
(data validation), the *Anthropic SDK* (talking to Claude), *pytest* (testing). A "dependency" just
means "something our code depends on to work."

**`requirements.txt`.**
A plain text file where each line names a library (and a minimum version) the project needs. *Why we
need it:* running `pip install -r requirements.txt` makes the installer read this file and fetch
exactly those libraries into the venv — so you, or a future you on another computer, get the identical
toolset with one command instead of remembering and installing each by hand.

**PATH separator / the colon problem.**
On macOS and Linux, the colon `:` is the character that separates entries in a list of folders (the
"PATH"). Your project sits under a folder literally named `PROJECTS: CLUBS`, which contains a colon.
Python's venv tool **refuses** to build a venv inside a colon-containing path because it would corrupt
those folder lists. *Consequence:* we put the venv somewhere without a colon (your home folder).

**Module vs package, and `__init__.py`.**
A **module** is one `.py` file (e.g. `schema.py`). A **package** is a *folder* of modules, marked as
a package by containing a file called `__init__.py` (ours is empty — its mere presence is the signal).
*Why we need it:* the `__init__.py` is what lets us write `from fyn.schema import ...` — i.e. treat the
`fyn/` folder as one importable unit called `fyn`.

**Import.**
Borrowing code from one file into another. `from fyn.schema import TravelerProfile` means: "from the
`schema` module inside the `fyn` package, bring in the thing called `TravelerProfile` so I can use it
here." *Why:* it keeps code split into small files that reuse each other, instead of one giant file.

**Class vs instance.**
A **class** is a blueprint that defines what some kind of thing looks like; an **instance** is one
concrete, filled-in copy made from that blueprint. `TravelerProfile` is the blueprint ("a traveler's
answers have these fields"); one specific traveler's answers are an instance of it.

**Pydantic and `BaseModel`.**
Pydantic is a library for defining **data models**. When you write a class that inherits from
`BaseModel`, two things happen: (1) you *describe* the fields and their types, and (2) Pydantic
*checks* any real data you feed it against that description, the moment you create the object. We call
such a model a **data contract** because it's a promise about the shape of the data. *Why we need it:*
it catches bad or missing data instantly and loudly, instead of letting it slip downstream and cause a
confusing bug three steps later.

**Type hint.**
A short note saying what kind of value a field holds, written after a colon: `trip_duration_days: int`
means "a whole number." The ones we use:
- `int` — a whole number (days, budget).
- `str` — text (a month name).
- `list[int]` — a list of whole numbers (e.g. children's ages).
- `str | None` — "a string **or** nothing." The `| None` makes it *optional*; we pair it with `= None`
  so that, if the traveler skips that question, the field simply holds "nothing."
*Why we need them:* Pydantic uses these hints to validate and, where sensible, convert incoming data.

**Enum (enumeration).**
A fixed, named menu of allowed values — like a drop-down with a locked list of options. We have three:
`TravelParty` (solo / couple / family / group), `TravelMode` (self-drive / guided / mix / fly-in), and
`Interest` (wildlife_safari / landscapes_photography). *Why we need it:* `travel_party` could in theory
be any text, but only four answers are meaningful. If it were a plain string, a typo like `"coupl"` or
`"Couple "` (with a stray space) would sail through and quietly break logic later. Declaring it as a
`TravelParty` enum means Python/Pydantic accept **only** one of the exact allowed values and reject
anything else immediately — and the rest of our code can safely compare against `TravelParty.couple`
without worrying about spelling or capitalisation.

**`Field(...)` constraints.**
Extra rules attached to a field. We use: `ge` (greater-than-or-equal), `le` (less-than-or-equal), `gt`
(strictly greater than), `min_length` / `max_length` (for lists). Example: `Field(ge=1, le=30)` means
"between 1 and 30." *Why:* a trip of 0 days or -5 days is nonsense; the constraint makes the data model
refuse it.

**`ValidationError`.**
The specific error Pydantic raises when incoming data breaks a rule. We deliberately triggered one
(a 0-day trip) to see it: `trip_duration_days — Input should be greater than or equal to 1`. *Why it's
good:* the failure is immediate and the message tells you exactly which field and which rule.

**JSON.**
A universal, text-based format for structured data that virtually every program and language can read
and write. *Why we need it:* the future website (JavaScript) and the engine (Python) will exchange data,
and Claude will return its itinerary, in JSON — it's the lingua franca between programs.

**Serialize vs parse.**
*Serialize* = turn an in-memory object into text (we used `model_dump_json()` to print a profile as
JSON). *Parse* = the reverse, read text back into an object. We'll do both later.

**`.gitignore` and secrets.**
`.gitignore` is a list of files that version control (Git) should ignore and never save. *Why we need
it:* we'll keep your secret Anthropic API key in a file called `.env`; listing `.env` in `.gitignore`
guarantees that private key is never committed or shared by accident. We also ignore the venv folder
and temporary caches, which don't belong in version history.

### What we did

**1. Created the project folder** at `02-Products/first-light/01-Assessment-Tool/engine/`. Decision: the
engine lives *next to its data* for now (no copying or syncing); we'll extract it into its own
repository later, at the deploy step.

**2. Created the supporting files** — here's what each one actually is and does:

- **`README.md`** — the project's "front page." A Markdown document that explains, in human words, what
  this project is, how to set it up, and how to run it. *Why:* so anyone opening the folder (including
  future you) immediately understands it. It does nothing when the program runs; it's pure documentation.
- **`requirements.txt`** — the list of libraries to install (Pydantic, Anthropic SDK, python-frontmatter,
  python-dotenv, pytest). *Why:* one command installs the exact toolset (see Concepts above).
- **`.gitignore`** — tells Git which files to ignore: the venv, caches, and crucially `.env` (secrets).
  *Why:* keeps junk and secret keys out of version history.
- **`.env.example`** — a tiny *template* showing which secret values the project expects, with a fake
  placeholder (`ANTHROPIC_API_KEY=...`). *Why:* you copy it to a real `.env` and paste your key in; the
  example is safe to share because it contains no real secret. (We're not using the key yet — that's
  Increment 5.)
- **`fyn/__init__.py`** — an (essentially empty) file whose presence marks the `fyn/` folder as a Python
  *package*. *Why:* it lets the rest of the code say `from fyn.schema import ...`. `fyn` is just the short
  name we gave our package ("First Light").
- **`fyn/schema.py`** — the data models (the heart of this increment; detailed next).
- **`demo.py`** — a small throwaway script that exercises the models so we can *see* them work. Not part
  of the final engine; just a sandbox.

**3. Wrote `fyn/schema.py`** — this file defines the *shapes* of the two most important pieces of data:
what goes **in** (a traveler's answers) and what comes **out** (an itinerary).

- **The three Enums** (`TravelParty`, `TravelMode`, `Interest`) — the locked menus of allowed answers,
  as explained in Concepts. They exist so those particular fields can never hold a typo or an
  unexpected value.
- **`TravelerProfile`** — the model for the engine's **input**: everything the survey collects. Its
  *core* fields, and what each is for:
  - `trip_duration_days: int` (1–30) — how long the trip is; later drives how many nights the itinerary
    spreads across areas.
  - `travel_month: str` — e.g. `"August"`; feeds the **season** logic (some lodges close in the wet season).
  - `travel_party: TravelParty` — solo / couple / family / group; affects suitability (e.g. minimum
    child age at a lodge).
  - `children_ages: list[int] = []` — empty by default; only filled for a family. (`= []` means "if not
    provided, it's an empty list.")
  - `budget_per_person_per_day_usd: int` (must be > 0) — drives the **budget** filter.
  - `travel_mode: TravelMode` — self-drive / guided / mix / fly-in; drives the **access** filter.
  - `primary_interest: list[Interest]` (1–2 of them) — what they came for; in the full tool this decides
    which follow-up questions appear.
  Then a set of **optional** branch fields (`wildlife_priority`, `photography_level`, etc.), all typed
  `str | None = None` because they're only answered if relevant — if skipped, they hold "nothing."
- **The output models** — these describe the itinerary Claude must produce, broken into tidy pieces:
  - **`CircuitStop`** — one stop on the route: a single `area` plus the number of `nights` there (at
    least 1). A trip's "circuit" is just a list of these in order, e.g. *Etosha (3 nights) → Damaraland
    (2 nights) → Sossusvlei (2 nights)*. We model a stop as its own small class so each one is a
    validated object (area must be text; nights must be ≥ 1) rather than a loose, error-prone pair of values.
  - **`ItineraryDay`** — one day of the day-by-day plan: the `day` number, the `area` you're in, and
    optionally the `lodge`, the `lodge_reason` (why that lodge), and the `key_activity`. Those three are
    `str | None` because some days (an arrival/transit day) won't have all of them.
  - **`Itinerary`** — the whole recommendation, tying it together: a `title`, the `circuit` (a list of
    `CircuitStop`s), a plain-language `why_this_circuit`, the `days` (a list of `ItineraryDay`s),
    `experiences_to_prebook`, and `honest_caveats`. The caveats field is declared `Field(min_length=1)`,
    meaning an itinerary is *invalid* unless it carries at least one honest caveat — your brand rule,
    enforced by the data model itself.

**4. Wrote `demo.py`** to prove the models behave. It (a) builds a valid `TravelerProfile` and prints it
as JSON, (b) deliberately builds an *invalid* one (`trip_duration_days=0`) inside a `try/except` to show
the rejection, and (c) hand-builds a sample `Itinerary` to show the output shape.

**5. Set up the environment.** Python 3.14.4 is installed. Trying to create the venv inside the project
**failed** because of the colon in `PROJECTS: CLUBS`; so we created it in your home folder at
`~/.venvs/find-your-namibia` and installed the dependencies there. The code stays in the project; only
the library box lives elsewhere.

**6. Ran `demo.py`** (using the venv's Python). We saw: the valid profile printed as clean JSON; the
0-day profile **rejected** with `Input should be greater than or equal to 1`; and the sample itinerary
printed as JSON.

**Why this increment matters:** the `Itinerary` model becomes the **leash on Claude** — in Increment 5,
Claude's reply must fit this exact shape or Pydantic rejects it and we retry. Defining the data shapes
*first*, with their rules, means the rest of the engine can trust its data.

### Resources

- **Pydantic** — [official docs: *Models*](https://docs.pydantic.dev/latest/concepts/models/) — defining `BaseModel` classes, fields, and validation (exactly what `schema.py` does).
- **DeepLearning.AI** — [*Pydantic for LLM Workflows*](https://www.deeplearning.ai/courses/pydantic-for-llm-workflows) (free, ~1h) — Pydantic models and validation, taught in the LLM context we're heading toward.
- **Real Python** — [*Python Type Checking*](https://realpython.com/python-type-checking/) — type hints like `int` and `str | None`.
- **Real Python** — [*Object-Oriented Programming in Python 3*](https://realpython.com/python3-object-oriented-programming/), or **Corey Schafer's** [*Python OOP* playlist](https://www.youtube.com/playlist?list=PL7jjiUDyK7cpCFOeA0sLz0474vwxBGTun) (free) — classes vs. instances.
- **Real Python** — [*Python Virtual Environments: A Primer*](https://realpython.com/python-virtual-environments-a-primer/) — what a venv is and why.
- **DataCamp** — [*Software Engineering for Data Scientists in Python*](https://www.datacamp.com/courses/software-engineering-principles-in-python) (modules, classes, packaging); fundamentals top-ups: [*Intermediate Python*](https://www.datacamp.com/courses/intermediate-python), [*Writing Functions in Python*](https://www.datacamp.com/courses/writing-functions-in-python).

---

## Increment 2 — The data_loader (reading your real Namibia data)

### Concepts

**`pathlib` and the `Path` object.**
`pathlib` is Python's modern toolkit for working with file and folder locations. A `Path` is a smart
object representing a location that you can inspect and combine. *Why we need it:* the engine has to
find your Area/Lodge/Experience files on disk, and `Path` does this cleanly and works the same on Mac,
Windows, or Linux.

**`__file__`, `.resolve()`, `.parent`, and the `/` operator.**
- `__file__` is a built-in variable holding the path of the *current* code file.
- `.resolve()` turns it into a complete, absolute path.
- `.parent` steps up one folder; `.parent.parent` steps up two.
- `folder / "Areas"` joins a subfolder onto a path.
*Why we need them together:* starting from "this file," we walk up to the project and then point at the
data folders — so the code finds the data *relative to itself*, with no hard-coded absolute paths that
would break on another computer.

**`.glob("*.md")`.**
Lists every file in a folder matching a pattern. The `*` means "anything," so `*.md` means "every file
ending in `.md`." *Why:* we want to load *all* the area files without naming them one by one.

**YAML, frontmatter, and body.**
Each of your entry files has two parts, separated by `---` fences. The top part is **YAML
frontmatter** — structured fields like `price_tier: budget` in a simple, human-friendly format. Below
the fences is the **body** — the free-form Markdown prose. *Why the split matters:* the frontmatter is
for the *code* to read and filter on; the body is the rich text we'll later feed to *Claude*.

**`python-frontmatter`.**
The library that does the splitting for us: `frontmatter.load(file)` returns an object with `.metadata`
(the frontmatter as a Python dictionary) and `.content` (the body text). *Why:* writing a correct YAML
parser ourselves would be wasteful and error-prone.

**`dict` (dictionary).**
A collection of key→value pairs, e.g. `{"price_tier": "budget", "access": "2WD"}`. *Why we use it here:*
different entries have different frontmatter fields, so a flexible key→value bag fits better than a
rigid fixed model.

**`Entry` (a model used as a container).**
We made a small Pydantic model, `Entry`, just to hold each loaded record neatly: `name`, `kind`
("area"/"lodge"/"experience"), `metadata` (the dict of frontmatter), `body` (the prose), and `source`
(the file path, kept so we can always trace a record back to its file). *Why:* it turns five loose
pieces into one tidy, typed object.

**`try` / `except`.**
A way to run code that *might* fail and handle the failure gracefully. *Why we need it:* if one entry
file has a typo in its YAML, we'd rather print a warning and skip that one file than have the entire
load crash. So the parse happens inside `try`, and a parse error is caught in `except`.

**`sorted()` and list comprehension.**
`sorted(...)` returns items in a predictable order (we sort the file list so loads are repeatable). A
*list comprehension*, `[x for x in things if condition]`, is a compact way to build a new list — read it
as "x, for each thing, where the condition holds."

**`@property`.**
A method that you access as if it were a plain value. We wrote `db.counts` so it *looks* like data but
is actually computed on the spot (it counts the areas/lodges/experiences each time). *Why:* convenient,
always up to date, no risk of a stale stored number.

**Separation of concerns.**
A core design principle: each part of the code should have one clear job. *Why it matters:* this module's
single job is *loading data*. It doesn't filter, doesn't talk to Claude — so it stays small, easy to
understand, and easy to test, and we can change how loading works without touching anything else.

### What we did

1. **Wrote `fyn/data_loader.py`**, whose job is to read your curated database into Python objects.
2. **Located the data relative to the code** with `pathlib`: from `fyn/data_loader.py` we step up to
   `engine/`, then up to `02-Products/first-light/`, then point at `02. Destinations/Namibia/Areas/`,
   `03. Operators Database/`, and `02. Destinations/Namibia/Experiences/`. We also set a skip-list of
   filename words — `TEMPLATE`, `INDEX`, `README` — so template and index files aren't mistaken for real
   entries.
3. **Defined `Entry`** (the container model described in Concepts).
4. **Wrote the core loader** `_load_dir(folder, kind)`: it `glob`s every `.md` file, skips template/index
   files, parses each with `frontmatter.load(...)` inside `try/except` (warning and skipping a file whose
   YAML won't parse), reads the entry's `name` from the frontmatter (falling back to the filename), and
   builds an `Entry`. The leading underscore in `_load_dir` is a convention meaning "internal helper —
   not the public way to use this module."
5. **Added the public functions** `load_areas()`, `load_lodges()`, `load_experiences()`, plus a `Database`
   model that holds all three lists and a `counts` `@property`, and `load_database()` that loads all three
   at once.
6. **Added a quick self-test** (`if __name__ == "__main__":`, which means "only run this part if the file
   is run directly") that prints a summary, and ran it. We saw `{'areas': 5, 'lodges': 0, 'experiences':
   0}`, the five real areas listed with their `primary_draw` and `best_season` (Etosha = wildlife,
   Sossusvlei/Damaraland = landscape, Swakopmund = adventure), and 0 lodges/experiences because none are
   written yet.

**Why this increment matters:** from here the engine reasons over your **real** curated knowledge. Each
entry's `body` will become the context handed to Claude; each entry's `metadata` becomes what the filters
read.

### Resources

- **Real Python** — [*Python's pathlib Module*](https://realpython.com/python-pathlib/) — exactly the `Path`, `.parent`, and `/`-join handling we used.
- **python-frontmatter** — [official docs](https://python-frontmatter.readthedocs.io/) — splitting YAML frontmatter from the Markdown body.
- **DataCamp** — [*Introduction to Importing Data in Python*](https://www.datacamp.com/courses/introduction-to-importing-data-in-python) — reading files into Python.
- **ArjanCodes** — [*Composition over Inheritance*](https://arjancodes.com/blog/composition-over-inheritance-in-software-development/) plus the [coupling examples repo](https://github.com/ArjanCodes/2022-coupling) (free) — separation of concerns and keeping modules loosely coupled.
- **Real Python** — [*Python's property()*](https://realpython.com/python-property/) — the `@property` we used for `db.counts`.

---

## Increment 3 — Dev data fixtures + a swappable loader

### Concepts

**Test fixture.**
A small, controlled, deliberately *fake* piece of data used only for development and testing. *Why we
need it:* the engine needs lodges to run, but real lodge data doesn't exist yet, and inventing "real"
recommendations or editing your actual vault would be wrong. Fixtures give the engine something to chew
on while staying clearly fake and safely separate.

**Test isolation.**
Keeping that fake data completely apart from your real database. Our fixtures live under `tests/` and
never touch the vault. *Why:* so a development experiment can never corrupt or get confused with real,
trusted data.

**Default argument.**
A function parameter that has a fallback value, e.g. `def load_lodges(folder = LODGES_DIR)`. Call it with
nothing and it uses the real folder; pass a different folder and it uses that instead. *Why we need it:*
the very same function can serve normal use (real vault) and testing (fixtures) with no duplicated code.

**Configurable I/O.**
"I/O" means input/output — reading and writing data. "Configurable" means *where* the data comes from is
something you can pass in rather than something hard-wired. *Why:* flexibility and testability.

**Dependency injection.**
A slightly grand name for that same idea: instead of a function reaching out and grabbing its data source
itself, you *hand it* the source. *Why it's valuable:* code written this way is easy to test (you inject
fixtures), easy to reuse, and not secretly tied to one location. The principle in a phrase: **keep the
logic, swap the data source.**

### What we did

1. **Created 3 fictional lodge fixtures** under `tests/fixtures/lodges/` — Acacia Rest Camp (budget,
   Etosha, 2WD), Twyfel Ridge Camp (mid, Damaraland, 4WD-recommended, community-owned), and Dune Mirage
   Lodge (luxury, Sossusvlei, 2WD, eco-certified) — and **2 experience fixtures** under
   `tests/fixtures/experiences/` (Okaukuejo Night Waterhole; Deadvlei Sunrise Shoot). Each carries
   `_fixture: true` in its frontmatter and a bold **FICTIONAL TEST DATA** banner in its body, and they
   deliberately cover the circuit and all three price tiers so the filters have variety to work with.
2. **Made the loader swappable.** We gave `load_areas`, `load_lodges`, `load_experiences`, and
   `load_database()` optional **default arguments** for their folders. Out of the box they read your real
   vault; pass `lodges_dir=...` and they read the fixtures instead — identical logic, different source.
3. **Created `show_dev_db.py`** at the engine root, which points the loader at `tests/fixtures/` for
   lodges and experiences (and at the real vault for areas) and prints what loaded.
4. **Ran it.** We saw `{'areas': 5, 'lodges': 3, 'experiences': 2}`, listing each fixture lodge with its
   `price_tier`, `area`, and `access` — exactly the fields the filters use in Increment 4.

**Why this increment matters / the honesty boundary:** this unblocks building the engine *now* without
two bad options — we neither fabricate "real" recommendations nor touch your vault. Your real lodge data
will come later from your own knowledge and your operator rates; the Project 02 scraper, when we build it,
can gather factual scaffolding (which lodges exist, their attributes) to speed data entry, but it can't
supply confidential trade prices or your personal notes and ratings — those are your judgment.

### Resources

- **Real Python** — [*Effective Python Testing With pytest*](https://realpython.com/pytest-python-testing/) — fixtures and how to structure tests.
- **freeCodeCamp** — [*Pytest Tutorial* (YouTube, ~1h)](https://www.youtube.com/watch?v=cHYq1MRoyI0) — fixtures in the pytest sense, hands-on.
- **ArjanCodes** — [*Best Practices for Python Dependency Injection*](https://arjancodes.com/blog/python-dependency-injection-best-practices/) (free) — exactly the "hand the function its data source" idea behind the swappable loader.
- **DataCamp** — [*Unit Testing for Data Science in Python*](https://www.datacamp.com/courses/unit-testing-for-data-science-in-python) — fixtures and organising test data.

---

## Increment 4 — The hard filters (and your first TDD)

### Concepts

**Hard filter.**
An exact, factual rule applied in our own code — budget, season, access — that removes options that are
simply *impossible* for this traveler. "Hard" because it's yes/no, with no judgment involved. *Why in
code:* a hard fact ("this lodge is closed in February") should be *guaranteed*, and code guarantees it.

**Deterministic pre-filtering vs LLM judgment.**
"Deterministic" means the same input always gives the same output. We let deterministic **code** handle
clear-cut facts, and leave fuzzy **judgment** ("which of these best fits the mood they described") to
Claude. *Why split it this way:* three concrete payoffs — *reliability* (a rule is guaranteed, not merely
"usually" followed by a model), *no hallucination* (an impossible option that never reaches Claude can't
be wrongly recommended), and *cost/speed* (a smaller, pre-trimmed prompt is cheaper and faster).

**Test-Driven Development (TDD).**
A way of working where you write the **test first**, then the code that makes it pass. *Why:* it forces
you to define exactly what "correct" means before you build, and it leaves a safety net so later changes
can't silently break things.

**Red → Green → Refactor.**
The TDD rhythm: **Red** = write a test and run it; it fails because the code doesn't exist yet. **Green**
= write the smallest code that makes it pass. **Refactor** = tidy the code, re-running the tests to prove
you didn't break anything. We saw Red→Green happen twice in this increment.

**pytest, and `assert`.**
*pytest* is the tool that finds and runs tests. A **test** is just a function whose name starts with
`test_` and contains an **`assert`** — a statement that *must* be true (e.g. `assert "Acacia" in names`);
if it isn't, the test fails. You run `pytest` and it reports how many passed. The little `pytest.ini` file
we added sets `pythonpath = .` so the tests can find and import the `fyn` package.

**Unit test.**
A test of one small piece in isolation. *Why ours build their own inputs:* instead of loading real files,
each test constructs tiny `Entry` objects with a `make_lodge(...)` helper. That keeps every test fast,
predictable, and focused on exactly one rule.

**Pure function.**
A function whose result depends only on its inputs and that changes nothing outside itself (no "side
effects"). All four filters are pure. *Why it matters:* pure functions are the easiest possible code to
test — give inputs, check the output, done — which is the whole reason this is the increment where we
practise testing.

**List comprehension as a filter; set and set membership.**
`[lodge for lodge in lodges if condition]` keeps only the lodges passing a condition — that *is* a filter
in one line. A **set** like `{"budget", "mid"}` is an unordered collection, and `tier in allowed` is a
fast "is it one of these?" check, which we use for the budget tiers.

### What we did

1. **Created `pytest.ini`** (`pythonpath = .`, `testpaths = tests`) so pytest can import `fyn` and knows
   where the tests live.
2. **Worked test-first**, and watched Red→Green twice for real:
   - **(a)** Wrote the first test — *a self-driver can't use a `fly-in-only` lodge* — in
     `tests/test_filters.py`; ran pytest → **Red**: `No module named 'fyn.filters'` (the file didn't
     exist). Wrote `fyn/filters.py` with `accessible_lodges()`; re-ran → **Green** (2 passed).
   - **(b)** Expanded the tests (budget, season, combined); ran pytest → **Red**: `cannot import name
     'allowed_tiers'`. Implemented the rest; re-ran → **Green** (10 passed).
3. **The filters in `fyn/filters.py`** — each a pure function:
   - **`accessible_lodges(lodges, travel_mode)`** — for a self-driver or a mix, removes any lodge whose
     `access` is `"fly-in-only"` (you can't drive to a fly-in-only camp). We deliberately do *not* exclude
     4WD lodges, because the survey doesn't ask whether they'll rent a 4WD — that softer call is left to
     Claude.
   - **`allowed_tiers(budget)`** — turns the daily per-person budget into a **set** of affordable price
     tiers: under \$150 → `{budget}`; under \$350 → `{budget, mid}`; otherwise all three. It removes lodges
     *above* budget and keeps cheaper ones (preferring a pricier lodge is a preference, i.e. Claude's call,
     not a hard rule).
   - **`affordable_lodges(lodges, budget)`** — keeps lodges whose `price_tier` is in that set.
   - **`is_open_in_month(operational_months, month)`** — `"year-round"` is always open; a range like
     `"April–November"` is checked inclusively and **wraps across the new year** (so `"November–March"`
     correctly includes January). If the value can't be parsed, it defaults to *open*, so incomplete data
     never wrongly drops a real lodge.
   - **`open_lodges(lodges, month)`** — keeps the lodges open in the travel month.
   - **`apply_hard_filters(db, profile)`** — runs accessible → affordable → open over the lodges and
     returns a new `Database`.
4. **The tests in `tests/test_filters.py`** (10 of them) cover each rule plus a combined case, and the
   final run was **`10 passed`**. The combined test proves the whole chain at once: a **\$120/day,
   self-drive, August** traveler gets back only **Acacia** — the mid and luxury lodges priced out, the
   fly-in-only camp ruled unreachable.

**Why this increment matters:** the hard rules are now *guaranteed* by code rather than "probably
respected" by a model; the prompt we'll send Claude is smaller, cheaper, and cleaner; and Claude cannot
recommend an impossible option because it never sees one.

### Resources

- **freeCodeCamp** — [*Pytest Tutorial* (YouTube)](https://www.youtube.com/watch?v=cHYq1MRoyI0) plus its [companion article](https://www.freecodecamp.org/news/testing-in-python-with-pytest/) — the most direct match for what we did.
- **DataCamp** — [*Unit Testing for Data Science in Python*](https://www.datacamp.com/courses/unit-testing-for-data-science-in-python) (includes a TDD chapter) and [*Introduction to Testing in Python*](https://www.datacamp.com/courses/introduction-to-testing-in-python).
- **DataCamp** (free tutorials) — [*Test-Driven Development in Python*](https://www.datacamp.com/tutorial/test-driven-development-in-python) and [*pytest: a hands-on guide*](https://www.datacamp.com/tutorial/pytest-tutorial-a-hands-on-guide-to-unit-testing).
- **Real Python** — [*Effective Python Testing With pytest*](https://realpython.com/pytest-python-testing/) — deeper on assertions and test design.

---

## Increment 5 — The prompt builder + the engine (local LLM via Ollama)

This is where the engine first *thinks*: it sends the filtered data to a language model and gets
an itinerary back. We did it with a **local** model (free) and built the call to be **swappable**,
so a paid, more capable model (Claude) can replace it later without touching the rest of the engine.

### Concepts

**Local LLM, and Ollama.**
A *large language model* (LLM) is the kind of AI that reads a prompt and writes text. *Ollama* is a
tool that downloads such models and runs them **directly on your own computer**. Because the model
lives on your machine and runs on your hardware, calls are **free** and **private** — no data leaves
your laptop and there's no per-use charge. The contrast is a *cloud API* like Claude, which runs on
the provider's servers: far more capable, but it costs money per call and sends your text to them.
*Why local now:* for a prototype you want to iterate freely, and free local runs are perfect for that.

**Generation (instruct) model vs embeddings model — the distinction you asked about.**
- A **generation / instruct / chat model** (your `llama3.1:8b`) takes a prompt and *writes text*. This
  is what produces the itinerary, so it's the model this increment uses.
- An **embeddings model** (your `bge-m3`) does something completely different: it turns a piece of text
  into a long list of numbers (a "vector") that captures its meaning, so you can measure how *similar*
  two texts are. That powers *search* — the engine of RAG and the future "Ask Olli" / vault search — but
  it cannot write prose. So `bge-m3` isn't used here; it's the right tool for a *later* step.

**System prompt vs user prompt.**
Chat models receive a list of messages, each with a *role*. The **system** message sets the model's
role and rules (here: "you are an honest field guide; recommend only from the database; always give a
caveat"). The **user** message carries the actual request and data (the traveler profile + the
database). Splitting them keeps the rules stable while the data changes from one traveler to the next.

**Token, context window (`num_ctx`).**
Models read and write in **tokens** — chunks of text roughly ¾ of a word each. The **context window**
is the maximum number of tokens a model can hold in view at once (prompt *plus* its answer). Ollama
defaults to a fairly small window, so we raised it (`num_ctx=8192`) to be sure our database + profile
fit. *Why it matters:* if a prompt overflows the window, the model silently forgets the earliest text —
which is also why we deliberately kept each database entry compact in the prompt builder.

**Temperature.**
A dial (≈0 to 1) controlling randomness. **Low** (we used `0.4`) = focused, consistent, rule-following
— right for producing valid, structured output. **High** = more varied and creative, but riskier for a
task that must come back in an exact shape.

**Structured output (JSON-schema-constrained generation).**
Rather than *hoping* the model returns clean JSON, we hand Ollama our `Itinerary` schema as the
`format`, and it constrains the model so its output matches that shape. *Why:* it hugely raises the
odds of getting back parseable, correctly-shaped data. It's not a hard guarantee on a small model,
which is why we still validate and retry (below).

**`model_json_schema()` and `model_validate_json()`.**
Two Pydantic methods that bookend the call. `Itinerary.model_json_schema()` turns our `Itinerary`
class *into* a JSON schema — a machine-readable description of the required shape — which we give the
model as the target. `Itinerary.model_validate_json(text)` does the reverse on the way back: it parses
the model's JSON text and validates it into a real `Itinerary` object, raising an error if a field is
missing or malformed.

**Interface / `Protocol` (structural typing).**
A `Protocol` describes the *shape* a class must have, without demanding inheritance. We declared
`LLMBackend` as "anything with a `generate(system, user, json_schema)` method." *Why:* it lets us
define the contract once and have several interchangeable implementations — Ollama now, Claude later, a
fake one in tests — all accepted wherever an `LLMBackend` is expected.

**Swappable backend / dependency injection (deeper).**
The engine never builds its own model client; it is *handed* a backend (`recommend(..., backend=...)`),
defaulting to Ollama. Swap the backend → swap the provider → change nothing else. This is what makes the
engine both **testable** (inject a fake backend) and **provider-agnostic** (a real portfolio talking point).

**Lazy import.**
We wrote `import ollama` *inside* the method that uses it, not at the top of `llm.py`. *Why:* importing
the engine (e.g. in tests that use the fake backend) then doesn't require the ollama package or a running
server — you only need ollama when you actually make a local call.

**Orchestration (the "conductor").**
`engine.py` does little work itself; it calls the other modules in order (filter → build prompt →
generate → validate). A thin conductor over separate, single-purpose steps is separation of concerns again.

**Validate-and-retry loop.**
A robustness pattern: try to parse the reply into an `Itinerary`; if it doesn't fit, nudge the model
("return ONLY valid JSON") and try once more; if it still fails, raise a clear error instead of handing
back garbage.

### What we did

1. **Chose local-first.** We confirmed you already have a generation model (`llama3.1:8b`) and an
   embeddings model (`bge-m3`); used the generation one, and left the embeddings one for the later RAG
   work. No API key, no cost.
2. **Wrote `fyn/prompt_builder.py`.** A `SYSTEM_PROMPT` constant holds the rules and voice. `build_prompt`
   assembles the user message: the traveler profile (as JSON) followed by compact blocks for each area,
   the **available** lodges (only those that survived the filters), and the experiences. A helper
   `_entry_block` prints each entry's key fields plus a trimmed prose snippet, kept short so the small
   model isn't overwhelmed and the call stays fast.
3. **Wrote `fyn/llm.py`.** Defined the `LLMBackend` `Protocol` (the contract) and `OllamaBackend` (the
   local implementation): it calls `ollama.chat(...)` with our system+user messages, passes the
   `Itinerary` schema as `format`, sets `num_ctx` and `temperature`, imports `ollama` lazily, and reads
   the reply text in a way that works across ollama-python versions.
4. **Wrote `fyn/engine.py`.** The `recommend(profile, db, backend=None)` conductor: default to
   `OllamaBackend`, apply the hard filters, build the prompt, ask the backend to generate, then
   `model_validate_json` the reply into an `Itinerary` — retrying once with a nudge before giving up.
5. **Wrote `tests/test_engine.py`** with a `FakeBackend` that replays canned replies. Three tests prove
   the orchestration deterministically (no real model needed): the prompt contains the profile and the
   available lodge; a valid reply becomes an `Itinerary`; and a bad-then-good reply triggers exactly one
   retry. Added `ollama` to `requirements.txt` and installed it. **All 13 tests pass** (10 filters + 3 here).
6. **Ran it live** (`recommend_demo.py`) against `llama3.1:8b`, for a 9-day, August, self-drive,
   \$600/day, wildlife + photography couple, using the fixtures. It returned a **valid** itinerary that
   used **only** database lodges and included honest caveats — the pipeline works end to end, locally and free.

**What we saw — honest assessment.** The pipeline is sound, but the 8B local model's *reasoning* showed
its limits: the circuit nights (Damaraland 3 + Etosha 4 = 7) did **not** add up to the 9-day trip (it
then wrote 9 days, 6 of them in Etosha); it **skipped Sossusvlei** despite the photography interest and
even wrongly claimed the Deadvlei experience "wasn't available" when it was in the database; and the last
days were empty filler. This is the model's limitation, not the code's — and it's exactly why (a) the
**swappable backend** exists (flip to Claude later, same plumbing, much better reasoning), and (b) the
next increment adds **automated evals** to *catch* slips like the nights-don't-sum-to-trip-length error.

### Resources

- **Ollama** — [ollama.com](https://ollama.com/) and the [ollama-python library](https://github.com/ollama/ollama-python) — running local models and calling them from Python.
- **Ollama** — [*Structured outputs* blog post](https://ollama.com/blog/structured-outputs) — the exact `format=schema` technique we used.
- **DeepLearning.AI** — [*Getting Structured LLM Output*](https://www.deeplearning.ai/short-courses/getting-structured-llm-output/) and [*Function-Calling and Data Extraction with LLMs*](https://www.deeplearning.ai/short-courses/function-calling-and-data-extraction-with-llms/) (free, ~1h each) — producing JSON/structured output and validating it with Pydantic.
- **Anthropic Academy** — [free courses on Skilljar](https://anthropic.skilljar.com/) (*Anthropic API Fundamentals*, *Tool Use*, the *Prompt Engineering Interactive Tutorial*) and the open-source [anthropics/courses notebooks](https://github.com/anthropics/courses) — for when we add the Claude backend, and for the system prompt.
- **Real Python** — [*Python Type Checking*](https://realpython.com/python-type-checking/) (Protocols section) and the [`typing.Protocol` docs](https://docs.python.org/3/library/typing.html#typing.Protocol) — the interface idea behind the swappable backend.

---

## Increment 6 — The renderer + automated evals

Increment 5 made the engine *think*; this increment makes it **check itself** and **show itself**.
We added two things: a **renderer** that turns the structured `Itinerary` into readable text a traveler
would actually see, and **evals** — automated quality checks that catch the kind of slips our small
local model made (the 7-nights-for-a-9-day-trip error), so a human no longer has to spot them by eye.

### Concepts

**Well-formed vs well-founded (the schema is not enough).**
Pydantic's `Itinerary` schema (Increment 1) proves an itinerary is *well-formed*: the right fields exist,
with the right types — a `title` string, a non-empty `circuit`, at least one caveat. But "well-formed"
says nothing about whether the content is *right*. An itinerary can be perfectly well-formed and still be
nonsense: 7 nights spread across a 9-day trip, a lodge that doesn't exist, a camp that's closed in the
travel month. Catching *that* needs a second layer of checks on the **meaning** of the data, not its
shape. That second layer is what "well-founded" means here, and it's what the evals provide.

**What an "eval" is.**
In AI engineering, an *eval* (evaluation) is an automated check that judges a model's output against an
expectation and reports pass/fail (or a score). There are two broad families:
- **Rule-based evals** — plain, deterministic code that checks a concrete rule ("do the nights add up?",
  "is every lodge in the database?"). No AI involved; same input → same verdict. *These are what we built.*
- **Model-graded evals** — you ask *another* LLM to judge a fuzzy quality ("is this written in a dry,
  honest voice?"). Useful for things code can't measure, but slower, costs money, and is itself
  non-deterministic.
*Why evals matter:* the biggest predictor of a good AI product is how fast you can iterate, and you can
only iterate fast if you can *measure* quality automatically. Without evals you change a prompt, eyeball
one output, and hope; with evals you change a prompt and instantly see which rules still hold. They are
the test suite of the AI half of the system.

**Pure functions (deeper this time).**
A *pure function* is one whose result depends only on its inputs and which changes nothing outside itself
(no printing, no files, no network, no global state). Given the same inputs it always returns the same
output. Both the renderer (`render(itinerary) -> str`) and every check (`check_…(itinerary, …) ->
EvalResult`) are pure. *Why insist on this:* a pure function is the easiest possible thing to test — you
hand it a value and assert on what comes back, with no setup, no mocks, no running server. It's also
freely reusable: the renderer can feed a terminal today and a web page tomorrow precisely because it
doesn't *do* anything but return a string.

**Separating data from presentation (what the renderer is for).**
The engine returns an `Itinerary` *object* — pure structured data. It deliberately does **not** decide how
that data looks. The renderer is a separate *presentation layer* that turns the object into one specific
view (markdown text). *Why split them:* the same itinerary might later be shown as a web page, a PDF, an
email, or a CLI printout — each is just a different renderer over the *same* data, and none of them
require touching the engine. It also keeps each piece testable: the engine on the data it produces, the
renderer on the text it produces. (Our renderer also quietly skips any optional field that's empty — a day
with no lodge yet simply omits the lodge line, so the output never shows a bare "None".)

**A structured verdict instead of a bare `True`/`False`.**
Each check returns a small `EvalResult` object — `check` (its name), `passed` (the verdict), and `detail`
(a human sentence explaining it) — rather than just `True`/`False`. *Why:* when something fails you want to
know *what* and *why*, immediately. `[FAIL] nights_sum_to_trip: circuit nights add up to 7; trip is 9 days`
tells you the whole story; a bare `False` would send you debugging. The structured result is equally usable
in a test, a console report, or a future web UI that highlights the problem.

**Derived views with `@property` (`passed`, `failures`).**
`EvalReport` stores only the list of results; `passed` and `failures` are computed *from* that list on
demand via `@property`, not stored separately. `passed` is `all(r.passed for r in self.results)` (true only
if every check passed); `failures` is a list comprehension keeping just the failed ones. *Why compute
rather than store:* there's one source of truth (the results list), so the summary can never fall out of
sync with the details.

**One definition of each rule (reusing the filters — DRY).**
The budget check calls the *same* `allowed_tiers()` the hard filter used in Increment 4, and the season
check calls the *same* `is_open_in_month()`. *Why this matters a lot:* if "affordable" were defined once in
the filter and again, slightly differently, in the eval, the two would eventually drift — and the eval
would start passing things the filter rejected (or vice-versa). Defining each rule in exactly one place,
and having both the filter and the eval call it, means they can never disagree. This is "Don't Repeat
Yourself" applied to *business rules*, not just code.

**Aligning the eval with the instruction (an eval must test what you actually asked for).**
Our nights check enforces `sum(circuit nights) == trip_duration_days` because that is *verbatim* the rule
the system prompt gives the model ("make the nights across all stops add up to the traveler's total trip
length"). An eval that quietly tested a *different* rule than the one you instructed would be worse than no
eval — it would fail correct outputs or pass wrong ones. For the same reason we deliberately did **not** add
a "one day-entry per calendar day" check this increment: we never told the model to do that, so testing it
would be unfair. It's a good candidate for a *future* increment — but only once we add the matching
instruction to the prompt, so rule and check change together.

**Defense in depth (the caveat check).**
The schema already forces `honest_caveats` to be a non-empty list. The `caveat_present` eval looks
redundant — but it goes one step further: it rejects a list whose only entry is blank or whitespace
(`["   "]`), which satisfies the schema yet breaks the brand promise of a *real* honest caveat. Layering a
stricter check on top of a looser guarantee is a deliberate "belt and suspenders" pattern: each layer
catches what the other can't.

**Testing a non-deterministic system, deterministically.**
We still can't unit-test what the live model *says* (it varies run to run). But the renderer and the checks
are pure and deterministic, so we test *them* exhaustively with hand-built itineraries — some crafted to
pass, some crafted to fail — and the demo feeds the evals two *canned* itineraries rather than a live
model. This is the same trick as the `FakeBackend` in Increment 5: isolate the deterministic parts, test
those hard, and the only thing left varying is the model itself.

### What we did

1. **Wrote the tests first (TDD).** `tests/test_renderer.py` (4 tests) and `tests/test_evals.py` (11 tests)
   were written *before* the code and run **red** — they failed to import, because `fyn/renderer.py` and
   `fyn/evals.py` didn't exist yet. That red run is the honest starting point: the tests describe behaviour
   that isn't there.
2. **Wrote `fyn/renderer.py`.** A single pure function `render(itinerary) -> str` that builds readable
   markdown: the title and rationale, the circuit with a running **total nights** line, a day-by-day section
   (printing the lodge and activity *only when present*), an optional "Book ahead" list, and the honest
   caveats. No printing, no I/O — it just returns the string.
3. **Wrote `fyn/evals.py`.** The `EvalResult` and `EvalReport` models (with the computed `passed`/`failures`
   properties), a small `_recommended_lodges` helper, and the **five checks**, each a pure function
   returning an `EvalResult`:
   - `check_nights_sum_to_trip` — `sum(circuit nights) == trip_duration_days` (the exact prompt rule; the
     slip we saw).
   - `check_lodges_in_database` — every recommended lodge name exists in the DB (the no-hallucination
     honesty check).
   - `check_budget_respected` — every recommended lodge's tier is in `allowed_tiers(budget)` (**reuses the
     Increment 4 filter rule**).
   - `check_season_respected` — every recommended lodge is open in the travel month via `is_open_in_month()`
     (**reuses the filter rule**).
   - `check_caveat_present` — at least one *substantive* (non-blank) caveat.
   Plus `evaluate()` which runs all five into one `EvalReport`, and `format_report()` which prints a
   plain-text `[PASS]/[FAIL]` summary (plain text, no emoji — the brand's no-emoji rule applies even in dev
   tooling).
4. **Green.** All **28 tests pass** (10 filters + 3 engine + 4 renderer + 11 evals) in ~0.1s.
5. **Wrote `eval_demo.py` — a deterministic, offline demo.** No Ollama, no API key, no randomness. It hands
   the evals two itineraries we build by hand: a **flawed** one that reproduces the real local-model slips
   (Etosha 3 + Damaraland 4 = 7 nights for a 9-day trip, plus an invented "Imaginary Bush Camp"), and a
   **clean** one. The flawed itinerary lights up exactly two failures — `nights_sum_to_trip` and
   `lodges_in_database` — while budget, season and caveat pass; the clean itinerary passes all five and is
   then printed through the renderer. So the very error a human caught last increment is now caught
   automatically.
6. **Stayed in scope, on purpose.** We did not touch the system prompt or add new rules this increment —
   only the renderer and the five checks we agreed. The day-by-day-coverage idea is noted as a *future*
   check, to be added together with a matching prompt instruction.

### Resources

- **DeepLearning.AI** — [*Automated Testing for LLMOps*](https://www.deeplearning.ai/short-courses/automated-testing-llmops) (free, ~1h, with CircleCI's Rob Zuber) — the single most on-point resource: it teaches exactly the **rule-based** vs **model-graded** eval split, and our five checks are the rule-based kind. Watch this one.
- **Hamel Husain** — [*Your AI Product Needs Evals*](https://hamel.dev/blog/posts/evals/) (free essay) — the widely-cited argument for *why* evals are the highest-leverage thing you can build into an AI product, and how they unlock fast iteration. Read before the course, for the motivation.
- **Real Python** — [*Functional Programming in Python: When and How to Use It*](https://realpython.com/python-functional-programming/) — defines a **pure function** ("output follows solely from its input values without any observable side effects"), which is exactly the property that makes our renderer and checks so easy to test.
- **pytest docs** — [*How to parametrize fixtures and test functions*](https://docs.pytest.org/en/stable/how-to/parametrize.html) — our many small, near-identical check tests are the textbook case for `@pytest.mark.parametrize`: one test body, a table of (input, expected) rows. A clean next refactor when the test count grows.
- **DataCamp** (you have full access) — [*Introduction to Testing in Python*](https://www.datacamp.com/courses/introduction-to-testing-in-python) — pytest, fixtures, the `assert` statement, and unit vs integration tests, end to end. The structured course companion to the hands-on TDD we've done since Increment 4.

---

## Increment 7 — The acceptance run (end-to-end, and the "definition of done")

Every increment so far tested one piece in isolation. This one runs the **whole machine** on real,
varied travelers — load → filter → prompt → live model → validate → eval → render — and reports an
honest scorecard. It's the moment we find out whether the parts that each work alone also work
*together*, on the real model, at the real data sizes.

### Concepts

**Unit vs integration vs acceptance (end-to-end) tests — the test pyramid.**
Three layers, each catching a different class of bug:
- **Unit tests** check one function in isolation (our `filters`, `evals`, `renderer` tests). Fast,
  many, precise.
- **Integration tests** check several pieces wired together (does the engine correctly call the
  filter, then the prompt builder, then validate?). Our `test_engine` / `test_runner` with a
  `FakeBackend` sit here.
- **Acceptance / end-to-end tests** run the *entire* system doing a real user-shaped job and ask "is
  the result acceptable?". That's `acceptance_run.py`.
The "pyramid" (Martin Fowler) is the guidance to keep *many* fast unit tests at the base and only a
*few* slow end-to-end runs at the top — because end-to-end runs are slow and non-deterministic, they
should confirm the whole thing breathes, not be your main safety net. *Why all three:* a pipeline can
have every unit green and still break when wired together — the wrong database passed in, a prompt
that overflows the context window, a name mismatch between two modules. Only the end-to-end run
exercises all of that at once.

**Non-determinism: *score*, don't *assert*.**
A live LLM returns different text every run, so the deterministic-code habit of `assert output ==
expected` is both impossible and wrong-headed here. Instead we **score** the output with the evals
from Increment 6 and read the scorecard. This is the central shift in testing AI systems: you don't
pin the exact answer, you measure whether the answer obeys your rules. (It's also why the evals had to
come *before* this increment.)

**Regression baseline / "golden" scorecard.**
Today's scorecard — with these exact failures — is a **baseline**. The instant we swap the backend to
Claude, we re-run the *identical* profiles and compare: did the nights-don't-sum failures disappear?
Did the hallucination stop? That comparison is how you *prove* an upgrade actually helped, instead of
eyeballing one nicer-looking example. **The harness is the regression test for the Claude migration** —
the concrete reason the swappable backend was worth building.

**Robustness in a harness (record failures, don't crash).**
`run_profile` wraps the whole pipeline in a `try/except`: if the model returns junk twice and
`recommend` gives up, that profile's result stores an `error` string and the batch keeps going. *Why:*
a harness that dies on the first bad input can never produce a full scorecard — and bad inputs are
exactly what you're trying to measure.

**Which database the harness passes (a subtle but important choice).**
We hand the **full** database to both `recommend()` (which filters it internally before prompting)
*and* `evaluate()`. The evals need the full set so they can look up a lodge's true tier and season.
This keeps the verdicts honest: a *made-up* name fails `lodges_in_database`, while a *real lodge that
was filtered out* (too expensive for this budget) correctly fails `budget_respected` instead of being
mislabelled "not in the database".

**Definition of done — for a *prototype*.**
"Done" here does **not** mean "produces brochure-ready itineraries". It means: the full pipeline runs
end-to-end on varied real inputs, and we have an *automated, honest measure* of quality plus a
*baseline* to improve against. The prototype's job was to prove the **architecture** — and it has.
Output *quality* is the next phase's job (a stronger model + real data), and we can now pursue it with
evidence instead of vibes.

**Evals are not write-once — they need iterating too.**
The very first live run taught us something about our *own* check: `lodges_in_database` uses exact
string matching, so when the model wrote `Acacia Rest Camp (budget)` instead of the canonical
`Acacia Rest Camp (TEST)`, the eval flagged a *real* lodge as a hallucination — a false positive. The
lesson is general: the first time you run evals on real output you discover where they're too strict or
too loose. The fix (normalise names before comparing, and/or instruct the model to copy names verbatim)
is a deliberate decision, noted for the next phase — *not* something we quietly change to make the
scorecard look greener (that would be gaming our own test).

### What we did

1. **Wrote `fyn/runner.py`** — the acceptance harness. `ProfileResult` (a Pydantic record holding the
   profile and either an itinerary + eval report or an `error`), `run_profile` (one profile, never
   raises), `run_profiles` (a batch), and `format_scorecard` (a compact pass/fail summary that spells
   out every failed check). The backend is injectable, exactly like the engine.
2. **Wrote `tests/test_runner.py`** (4 tests, deterministic, `FakeBackend`): it scores each profile,
   flags a deliberately nights-broken itinerary, **captures a pipeline error without crashing the
   batch**, and summarises a scorecard. **All 32 tests pass** (10 filters + 3 engine + 4 renderer + 11
   evals + 4 runner).
3. **Wrote `acceptance_run.py`** — three deliberately different travelers chosen to hit different filter
   paths: a **$130/day budget self-driver** (only the budget lodge survives), a **$300/day mid-budget
   mix** (budget + mid survive, luxury filtered out), and an **$850/day luxury fly-in couple** (all
   tiers survive).
4. **Ran it live against `llama3.1:8b`.** Honest scorecard: **0 / 3 profiles passed every check** — and
   every flagged failure was real:
   - **Nights arithmetic is the dominant problem:** 2 of 3 itineraries had circuit nights that didn't
     equal the trip length (5 for a 6-day trip; 9 for a 7-day trip). The exact Increment-5 slip, now
     caught automatically and repeatably.
   - **A true hallucination:** on the $130 profile only one lodge survived the filter, so the model
     invented "Onduli Haven" to fill the gap — caught by `lodges_in_database`.
   - **The mid-budget run was the strongest:** nights summed correctly and it stayed within budget (no
     luxury lodge); its only flaw was writing `None (self-drive)` for two nights where no affordable
     lodge existed.
   - **A false positive that taught us something:** `Acacia Rest Camp (budget)` was flagged because the
     model reformatted the canonical name — see the eval-iteration concept above.
5. **Drew the honest conclusion.** The **architecture is proven end-to-end**; the **8B model's reasoning
   is the limiting factor** (it cannot reliably keep nights consistent and invents data when the options
   are thin). We now hold a **baseline scorecard** to beat — which makes "swap in Claude" an
   evidence-driven next step, not a guess.

That closes the seven-increment prototype: a typed, tested, provider-agnostic recommendation engine
with deterministic guardrails, automated evals, a renderer, and an end-to-end acceptance harness — all
running locally and free.

### Resources

- **Martin Fowler / Ham Vocke** — [*The Practical Test Pyramid*](https://martinfowler.com/articles/practical-test-pyramid.html) — the canonical explanation of unit vs integration vs end-to-end tests and why you want many of the first and few of the last. Exactly the layering we now have.
- **Hamel Husain** — [*Your AI Product Needs Evals*](https://hamel.dev/blog/posts/evals/) (revisit) — read again through the lens of *regression*: the scorecard as the thing you protect and improve over time, and the "score, don't assert" mindset.
- **DeepLearning.AI** — [*Automated Testing for LLMOps*](https://www.deeplearning.ai/short-courses/automated-testing-llmops) (revisit) — its CI angle is precisely "re-run the evals on every change and compare," which is what this harness enables for the Claude swap.
- **DataCamp** (you have full access) — [*Introduction to Testing in Python*](https://www.datacamp.com/courses/introduction-to-testing-in-python) — its later chapters cover **integration** vs unit tests and testing data pipelines, the layer this increment added.

---

## Increment 8 — Sharpening the evals (and the prompt)

The acceptance run in Increment 7 did its job twice over: it scored the model honestly, and it exposed
a flaw in one of our *own* checks. `lodges_in_database` used exact string matching, so when the model
wrote `Acacia Rest Camp (budget)` for the real `Acacia Rest Camp (TEST)`, it was wrongly flagged as a
hallucination — a *false positive*. This increment fixes that at both ends: the eval tolerates harmless
reformatting, and the prompt asks the model to copy names verbatim. The goal is a scorecard you can
trust — where every red flag is a real problem.

### Concepts

**Text normalization (canonicalization).**
Comparing model text with `==` is brittle, because the same thing gets written many ways:
`Acacia Rest Camp (TEST)`, `acacia rest camp`, `Acacia Rest Camp (budget)`. *Normalization* means
reducing each string to one **canonical form** before comparing — here: remove any parenthetical
annotation, collapse runs of whitespace, lowercase. The comparison is then between canonical forms, so
harmless differences disappear while real ones remain. It's the same idea behind case-insensitive
search or "ignore the trailing slash" URL matching.

**Just enough regex.**
We used one regular expression: `re.sub(r"\([^)]*\)", "", name)`. A *regex* is a tiny pattern language
for text. Reading this one: `\(` = a literal "(", `[^)]*` = "any run of characters that are NOT ')'",
`\)` = a literal ")". `re.sub(pattern, "", name)` replaces every match with an empty string — so it
deletes `(TEST)`, `(budget)`, and the like. Regex is the right tool the moment you match *shapes* of
text rather than fixed strings.

**False positives vs false negatives (precision vs recall) — the key lesson.**
Any check that judges "good vs bad" can be wrong two ways:
- a **false positive** — it flags something that was actually fine (our exact-match flagging a real
  lodge), which erodes trust and trains you to ignore the check;
- a **false negative** — it passes something that was actually bad (a real hallucination slipping
  through), which is the failure the check exists to prevent.
Loosening a check reduces false positives but risks *adding* false negatives. So the craft is to loosen
*only* in the harmless direction: normalization makes `Acacia Rest Camp (budget)` match, but
`Onduli Ridge Lodge` still does not — we proved both with tests. Deciding which error is costlier for
*your* product (here a missed hallucination is far worse than a nagging false flag, so we guard the
false-negative side hardest) is exactly the judgment these terms name.

**Fix at both ends (defense in depth, again).**
We didn't only patch the eval. We also added a rule to the system prompt — "use each name exactly as
written, copy it verbatim." The prompt *reduces* the reformatting at the source; the eval *tolerates*
whatever still slips through. Two cheap, independent fixes beat one clever one.

**Plausible hallucination — why DB-membership, not plausibility, is the check.**
The re-run invented `Little Kulala Lodge` — a *real* lodge in Namibia that the model learned during
training, but **not in our curated database**. This is the most dangerous kind of hallucination: it
can't be caught by "does this sound real?", because it *is* real — just not ours, not vetted by Olli,
not bookable through us. The only thing that catches it is a hard check against the actual database,
which is exactly what `lodges_in_database` does. It is the clearest possible justification for the
whole "code handles the facts" half of the architecture.

**Iterating an eval (closing the loop).**
Increment 7 opened a loop: run on real output → discover a flaw in the check → tighten → re-run →
confirm. This increment closes it. Evals are software too: they have bugs, you test them, you improve
them. The difference from *gaming* a test is direction and honesty — we made the check **more correct**
(reject fakes, accept real lodges, proven by tests), not more lenient to flatter the score.

### What we did

1. **Added name normalization to `fyn/evals.py`.** A `_normalize_name()` helper (regex-strip
   parentheticals, collapse whitespace, lowercase) and a `_lodge_index()` mapping each lodge's
   normalized name to its entry. Routed all three name-based checks — `lodges_in_database`,
   `budget_respected`, `season_respected` — through the normalized lookup, so reformatting no longer
   causes a false hallucination flag *and* a real budget/season violation is still found even when the
   name was reformatted.
2. **Wrote the tests first (TDD).** Three new checks: a reformatted real name passes; a true
   hallucination still fails; a real over-budget lodge is still caught despite reformatting. Two went
   red under the old exact-match, then green after the fix. **35 tests pass.**
3. **Fixed the source too.** Added a verbatim-name rule to `SYSTEM_PROMPT` in `prompt_builder.py`.
4. **Re-ran the live acceptance.** The improvement is real and measurable: the **false positives are
   gone** — every lodge flag now points to a genuine hallucination. The remaining failures are the
   model's true limits: nights arithmetic (2 of 3 this run) and inventing lodges when the curated DB is
   too thin for the trip it wants to build — including `Little Kulala Lodge`, a real-world lodge not in
   our database. Still 0/3 all-pass, but **the scorecard is now trustworthy.**
5. **Noted a future refinement** (did not act): when very few lodges survive the filter (e.g. the $130
   budget leaves one), the model keeps inventing lodges for areas it can't afford. A later tweak could
   constrain the trip to the areas that actually have an available lodge.

### Resources

- **Python docs** — [`re` — Regular expression operations](https://docs.python.org/3/library/re.html) — the reference for the one pattern we used (`re.sub`, character classes like `[^)]`).
- **Real Python** — [*Regular Expressions: Regexes in Python (Part 1)*](https://realpython.com/regex-python/) — a gentle, example-led introduction if that pattern looked cryptic.
- **Google ML Crash Course** — [*Classification: Precision and Recall*](https://developers.google.com/machine-learning/crash-course/classification/precision-and-recall) — the false-positive / false-negative trade-off, named and explained; exactly the judgment we made about loosening the check.
- **DataCamp** (you have full access) — [*Regular Expressions in Python*](https://www.datacamp.com/courses/regular-expressions-in-python) — string manipulation through to grouping with parentheses; the structured course if you want regex properly rather than copy-pasted.
- **Hamel Husain** — [*Your AI Product Needs Evals*](https://hamel.dev/blog/posts/evals/) (revisit) — the "evals are living software you iterate" mindset this increment embodies.

---

## Increment 9 — The interactive CLI (the first usable front-end)

Until now the engine could only be driven by hard-coded profiles inside scripts. This increment adds
the first way for a *person* to use it: an interactive command-line questionnaire that asks the survey
questions, runs the engine against the local model, and prints the itinerary plus the engine's honest
self-assessment. It is the simplest possible front-end — text in a terminal — and a deliberate
stepping-stone before the styled web UI.

### Concepts

**A command-line interface (CLI) and `input()`.**
A CLI is a program you talk to by typing in a terminal. Python's built-in `input(prompt)` prints the
prompt, waits for the user to type a line and press Enter, and returns what they typed as a string.
Stringing several `input()` calls together makes a questionnaire. (When input is *piped* in — as in our
smoke test — each `input()` simply reads the next line, which is how we ran it non-interactively.)

**Input validation loops (never trust raw input).**
`input()` always returns a *string*, and the user can type anything. So each answer is validated at the
boundary: `ask_int` tries to parse a whole number in range and **re-prompts** until it gets one;
`ask_choice` only accepts a listed menu number. *Why:* validate once, at the edge, so every layer
behind it receives clean values. Pydantic then validates a second time when the `TravelerProfile` is
built — defense in depth again.

**Closed menus vs open text.**
The party, travel-mode and interest questions are numbered **menus** whose options map directly to our
`Enum` values. A menu literally cannot produce an invalid enum — the same "closed set" idea from the
schema (Increment 1), now at the input layer. Only genuinely free fields (month, photography level) are
typed freely.

**Separating I/O from logic (the thin shell).**
This file does *only* input and output. Every piece of real work — filtering, prompting, calling the
model, validating, evaluating, rendering — is the already-tested engine, reached through
`run_profile`, `render`, and `format_report`. *Why this matters:* console I/O is the most awkward thing
to unit-test, so we keep it thin and dumb and keep all the value in tested, pure modules. That is
exactly why this increment needed **no new tests**: it introduces no new logic, only wiring.

**Honesty surfaced to the user.**
We print the eval scorecard *to the traveler*, not just to ourselves — so the tool openly states where
its own answer is weak (here, the nights mismatch). The brand's "honest guide, not a salesperson"
principle, made literally visible in the output.

### What we did

1. **Wrote `find_your_namibia.py`.** Three small input helpers (`ask_int`, `ask_choice`,
   `ask_multi_choice` — each validates and re-prompts), `collect_profile()` which assembles a
   `TravelerProfile` from the answers, and `main()` which loads the database, calls `run_profile`, and
   prints `render()` + `format_report()`.
2. **Verified it end-to-end against the live model** by piping in answers (8-day, July, couple, $500,
   fly-in, both interests). It produced a clean itinerary using only real database lodges; the scorecard
   correctly flagged `nights_sum_to_trip` (7≠8) and passed lodges/budget/season/caveat — **no
   hallucination**, the Increment-8 verbatim-name fix holding.
3. **Added no new tests, on purpose.** The CLI is pure I/O over the tested engine; its only logic (input
   parsing) is exercised by the end-to-end run. If we harden it later, the helpers can take an injectable
   reader so the prompts become testable too.
4. **Made it runnable:** `~/.venvs/find-your-namibia/bin/python find_your_namibia.py`. The prototype is
   now usable by a person, locally and free.

### Resources

- **Python docs** — [`input()`](https://docs.python.org/3/library/functions.html#input) and the [*Input and Output* tutorial](https://docs.python.org/3/tutorial/inputoutput.html) — the built-ins this increment is built on.
- **Real Python** — [*Basic Input and Output in Python*](https://realpython.com/python-input-output/) — `input()`, `print()`, and formatting, gently explained.
- **Real Python** — [*Build Command-Line Interfaces With Python's `argparse`*](https://realpython.com/command-line-interfaces-python-argparse/) — the next step when we want flags / non-interactive runs (e.g. `--profile`).
- **Typer** — [typer.tiangolo.com](https://typer.tiangolo.com/) (by the FastAPI author) — for a polished CLI later, with autocompletion and types; the same author's FastAPI is the likely bridge to the web front-end.

---

## Increment 10 — The styled web front-end (FastAPI + the Olli's Wildlife design system)

Increment 9 made the engine usable in a terminal. This one makes it usable in a **browser**, wearing the
brand: a small web server serves a styled questionnaire, runs the same engine on your answers, and renders
the itinerary as a "Modern Field Guide" spec sheet. It is standalone by design — the main website will
later link out to it in a new tab.

### Concepts

**A web server, and FastAPI.**
A web server listens for HTTP requests (a browser asking for a page, or submitting a form) and returns
responses (HTML). **FastAPI** is the Python framework we used to write one: you declare *routes* (a URL
path + the function that handles it) and it wires the HTTP plumbing. We chose it for three reasons — it's
built on **Pydantic** (the same models we've used since Increment 1), it's the modern Python standard
(good for your portfolio), and it's the natural API layer beneath a future Next.js site. Under the hood it
runs on **uvicorn**, an ASGI server (ASGI = the async standard for Python web apps); `python webapp/app.py`
starts uvicorn for you.

**Routes and handlers (GET vs POST).**
Two routes. `GET /` returns the questionnaire page — *GET* is the verb browsers use to *fetch* a page.
`POST /plan` receives the submitted answers — *POST* is the verb for *sending data*. The handler functions
(`home`, `plan`) are ordinary Python; FastAPI calls them when a matching request arrives and turns what
they return into an HTTP response.

**HTML forms and form parsing.**
The questionnaire is an HTML `<form method="post" action="/plan">`. Each field has a `name`; on submit the
browser bundles those names+values and POSTs them. FastAPI hands each to the handler via `Form(...)`
parameters (`trip_duration_days: int = Form(...)` even coerces the text to an `int`); checkboxes sharing a
name (`primary_interest`) arrive as a `list[str]`. This is the web equivalent of the CLI's `input()` — the
boundary where outside data enters, which is why we still build a `TravelerProfile` (Pydantic validates it
a second time).

**Server-side templating with Jinja2 (and inheritance).**
A *template* is an HTML file with placeholders. **Jinja2** fills them on the server: `{{ value }}` inserts
a value, `{% for %}`/`{% if %}` loop and branch. We render the itinerary's real fields into the spec-sheet
markup — the page is built from *data*, not pasted strings. We also used **template inheritance**:
`base.html` holds the shared shell (fonts, nav, footer, CSS links) and declares `{% block content %}`;
`index.html` and `result.html` `{% extends %}` it and fill that block. One source of truth for the chrome —
the same separation-of-concerns idea as the engine.

**Static files.**
CSS/images/JS are *static* — served as-is. We `mount` a `/static` folder and link `/static/variables.css`
and `/static/app.css` from the templates.

**Reusing a design system without duplicating it.**
We **copied** the brand `variables.css` into the tool's `static/` and built `app.css` from its tokens and
component patterns — we did **not** edit the original design files. The tool inherits the exact look
(colors, type, glass, glow, motion) yet stays self-contained and safe to deploy alone. Reusing tokens, not
re-inventing the design, is what a design system is *for*.

**Client- vs server-rendered (what we chose, and why).**
We render the result HTML **on the server** (Jinja) and send a finished page — the simplest robust
approach, no JS framework. The only JavaScript is a five-line loading overlay, because the local model
takes ~a minute and a frozen page is poor UX. A future Next.js version would render on the **client** and
call this engine as an API — the seam is already the same.

**Testing a web app without a server (`TestClient`).**
FastAPI's `TestClient` calls routes in-process — no real server, no network. Our smoke test does `GET /`
and asserts the form and stylesheet are present; fast and deterministic because GET does no model work. We
deliberately left the live POST out of the suite (it would call Ollama — slow, non-deterministic) and
verified that path manually instead.

### What we did

1. **Scaffolded a standalone `webapp/`** beside the engine and **copied** the brand `variables.css` into
   `webapp/static/` (originals untouched).
2. **Wrote `webapp/app.py`** — FastAPI with `GET /` (serve the questionnaire) and `POST /plan` (build a
   `TravelerProfile` from the form, run the **same** `run_profile`, render the result). A `sys.path` line
   makes the engine import cleanly however it's launched, and a `python webapp/app.py` entry-point starts
   uvicorn on `127.0.0.1:8000`.
3. **Wrote three Jinja templates** — `base.html` (shared shell), `index.html` (the glass-card questionnaire
   on the dark canvas with the ochre-glow headline + loading overlay), and `result.html` (the itinerary as
   a spec sheet: `[NN]` circuit chips, glass day-cards, a "book ahead" list, an honest-caveats panel, and
   the **eval scorecard shown to the traveler**).
4. **Wrote `app.css`** reusing the brand tokens and the 04-website component patterns (nav, buttons, glass
   cards, noise overlay, bloom glow).
5. **Added web dependencies** (`fastapi`, `uvicorn`, `jinja2`, `python-multipart`, `httpx`) and a
   **TestClient smoke test** — **36 tests pass**.
6. **Verified the result template deterministically** (pass+fail rows, days, caveats, error branch) and ran
   **one live end-to-end POST** through the real model: HTTP 200, a fully rendered styled itinerary.
7. **Kept it standalone**, matching the plan for the website to link out to it in a new tab.

### Resources

- **FastAPI docs** — [*Request Forms*](https://fastapi.tiangolo.com/tutorial/request-forms/) and [*Templates*](https://fastapi.tiangolo.com/advanced/templates/) — the exact features used (form fields, Jinja2 responses, static files).
- **Real Python** — [*Using FastAPI to Build Python Web APIs*](https://realpython.com/fastapi-python-web-apis/) — a thorough, example-led walkthrough.
- **DataCamp** (you have full access) — [*Introduction to FastAPI*](https://www.datacamp.com/courses/introduction-to-fastapi) — GET/POST, request/response schemas, validation, testing endpoints; then [*Deploying AI into Production with FastAPI*](https://www.datacamp.com/courses/deploying-ai-into-production-with-fastapi) for the launch step.
- **Jinja docs** — [*Template Designer Documentation*](https://jinja.palletsprojects.com/en/stable/templates/) — `{{ }}`, `{% for %}`/`{% if %}`, and the `{% extends %}` inheritance we used.
- **MDN** — [*Your first form*](https://developer.mozilla.org/en-US/docs/Learn/Forms/Your_first_form) — the HTML form side: `name`, `method`, `action`, inputs and selects.

---

*Prototype status: the engine is complete (Increments 1–8) and now has a CLI (9) and a brand-styled web app
(10), all local and free. Remaining threads — quality + reality, not new plumbing: add the Claude backend
(needs `ANTHROPIC_API_KEY`) and re-run the acceptance baseline; replace the TEST fixtures with real lodge
data; later, the production Next.js site that links out to this tool.*
