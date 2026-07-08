"""
data_loader — read the curated Namibia database (markdown + YAML frontmatter)
from the vault into Python.

Each entry file has two parts:

    ---
    name: Etosha National Park       <- YAML "frontmatter": structured fields (we filter on these)
    primary_draw: wildlife
    best_season: May–October
    ---
    ### Overview                      <- markdown "body": rich prose (we feed this to Claude)
    Etosha is a semi-arid national park ...

The `python-frontmatter` library splits the two for us. The vault stays the single
source of truth — we read it in place, no copies.
"""

import os
from pathlib import Path

import frontmatter
from pydantic import BaseModel


# Find the vault folders RELATIVE TO THIS FILE, so it works on any machine.
_HERE = Path(__file__).resolve().parent          # .../fyn
_ENGINE = _HERE.parent                            # repo root

# Where the curated database is read from, in priority order:
#   1. the FYN_VAULT env var (point it at a "01. Guided Experience" directory)
#   2. the full private Knowledge-Vault, when this repo sits inside it
#   3. the small sample vault bundled with this repo, so the tool runs standalone
# Destinations live across several pillar sub-folders, so "areas" loads from a LIST.
_SAMPLE_GE = _ENGINE / "sample-vault" / "01. Guided Experience"
_PRIVATE_GE = _ENGINE.parent.parent / "Knowledge-Vault" / "01. Guided Experience"
_env_vault = os.environ.get("FYN_VAULT")
if _env_vault:
    _VAULT_GE = Path(_env_vault)
elif _PRIVATE_GE.exists():
    _VAULT_GE = _PRIVATE_GE
else:
    _VAULT_GE = _SAMPLE_GE

AREA_FOLDERS = [
    _VAULT_GE / "National Parks of Namibia",
    _VAULT_GE / "Touristic Destinations of Namibia",
    _VAULT_GE / "Regions of Namibia",
    _VAULT_GE / "Conservancies of Namibia",
]
LODGES_DIR = _VAULT_GE / "Lodges & Camps"
EXPERIENCES_DIR = _VAULT_GE / "Experiences & Activities"

# Files that are templates/indexes, not real entries — skip them.
_SKIP = ("TEMPLATE", "INDEX", "README")


class Entry(BaseModel):
    """One database record: an Area, Lodge, or Experience.

    `metadata` is a plain dict because frontmatter fields differ entry to entry.
    `body` is the prose we will later hand to Claude as context.
    """
    name: str
    kind: str          # "area" | "lodge" | "experience"
    metadata: dict
    body: str
    source: str        # file path, for traceability


def _load_dir(folder: Path, kind: str) -> list[Entry]:
    entries: list[Entry] = []
    if not folder.exists():
        print(f"  ! folder not found: {folder}")
        return entries

    for path in sorted(folder.glob("*.md")):
        # Skip templates and index files.
        if any(skip in path.stem.upper() for skip in _SKIP):
            continue
        # Parse the file; if its YAML is broken, warn and skip rather than crash.
        try:
            post = frontmatter.load(str(path))
        except Exception as e:
            print(f"  ! skipped {path.name}: could not parse ({e})")
            continue

        name = post.metadata.get("name") or path.stem
        entries.append(
            Entry(
                name=str(name),
                kind=kind,
                metadata=dict(post.metadata),
                body=post.content.strip(),
                source=str(path),
            )
        )
    return entries


def load_areas(folders: list[Path] | Path | None = None) -> list[Entry]:
    """Load 'area' entries. By default reads the vault's several place sub-folders
    (AREA_FOLDERS); pass a single folder or a list to override (e.g. test fixtures)."""
    if folders is None:
        folders = AREA_FOLDERS
    elif isinstance(folders, (str, Path)):
        folders = [folders]
    entries: list[Entry] = []
    for folder in folders:
        entries.extend(_load_dir(Path(folder), "area"))
    return entries


def load_lodges(folder: Path = LODGES_DIR) -> list[Entry]:
    return _load_dir(folder, "lodge")


def load_experiences(folder: Path = EXPERIENCES_DIR) -> list[Entry]:
    return _load_dir(folder, "experience")


class Database(BaseModel):
    """The whole curated database, loaded into memory."""
    areas: list[Entry]
    lodges: list[Entry]
    experiences: list[Entry]

    @property
    def counts(self) -> dict:
        return {
            "areas": len(self.areas),
            "lodges": len(self.lodges),
            "experiences": len(self.experiences),
        }


def load_database(
    areas_dir: list[Path] | Path | None = None,
    lodges_dir: Path = LODGES_DIR,
    experiences_dir: Path = EXPERIENCES_DIR,
) -> Database:
    """Load the whole database from the Knowledge-Vault. Pass custom folders
    (e.g. test fixtures) to override any layer."""
    return Database(
        areas=load_areas(areas_dir),
        lodges=load_lodges(lodges_dir),
        experiences=load_experiences(experiences_dir),
    )


# Running this file directly prints a quick summary of what loaded.
if __name__ == "__main__":
    db = load_database()
    print("Loaded database:", db.counts)
    print()
    for area in db.areas:
        draw = area.metadata.get("primary_draw", "?")
        season = area.metadata.get("best_season", "?")
        print(f"- {area.name}  (draw: {draw}; best season: {season})")
    if db.areas:
        first = db.areas[0]
        print(f"\nSample body from '{first.name}':")
        print(first.body[:280].rstrip(), "...")
    if not db.lodges:
        print("\n(no lodges yet — those get written in Increment 3)")
