"""docs/DATABASE.md must list every table and column the code really has."""
import os, re, sqlite3
from engine import NEXT, SCHEMA
DOC = open(os.path.join(os.path.dirname(__file__), "../docs/DATABASE.md")).read()

def test_every_table_and_column_is_documented():
    db = sqlite3.connect(":memory:"); db.executescript(SCHEMA)
    for (t,) in db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
        part = re.search(rf"### `{t}`.*?(?=\n### |\n## |\Z)", DOC, re.S); assert part, t
        said = set(re.findall(r"`(\w+)`", "\n".join(l.split("|")[1] for l in part[0].splitlines() if l.startswith("| `")))); real = {r[1] for r in db.execute(f"PRAGMA table_info({t})")}
        assert said == real, (t, "missing", real - said, "extra", said - real)
def test_booking_map_matches_the_code():
    drawn = set(re.findall(r"^    (\w+) --> (\w+)", DOC.split("**Booking**")[1].split("```")[1], re.M)); assert {(a, b) for a, bs in NEXT.items() for b in bs} <= drawn
