"""
Load a DEV database: your real Areas + the fictional Lodge/Experience fixtures.
This lets us build and run the engine before the real lodge data exists.

    python show_dev_db.py    # run from inside the engine/ folder
"""

from pathlib import Path

from fyn.data_loader import load_database

FIX = Path(__file__).resolve().parent / "tests" / "fixtures"

db = load_database(lodges_dir=FIX / "lodges", experiences_dir=FIX / "experiences")

print("Dev database:", db.counts)

print("\nLodges (FIXTURES):")
for lodge in db.lodges:
    m = lodge.metadata
    print(f"- {lodge.name}  [{m.get('price_tier')}, {m.get('area')}, access {m.get('access')}]")

print("\nExperiences (FIXTURES):")
for exp in db.experiences:
    print(f"- {exp.name}  [{exp.metadata.get('area')}]")
