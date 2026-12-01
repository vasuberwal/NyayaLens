import os
import sqlite3
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_fresh_sqlite_alembic_chain_reaches_head_with_rating_checks(tmp_path):
    database = tmp_path / "fresh.sqlite3"
    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite:///{database}"
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=ROOT / "backend", env=env, capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    connection = sqlite3.connect(database)
    try:
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone()[0] == "0010_integer_adjudication_score"
        assert connection.execute("SELECT COUNT(*) FROM collection_slots").fetchone()[0] == 300
        for table, expected in (("annotations", 6), ("repeat_annotations", 5), ("adjudications", 4)):
            schema = connection.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()[0]
            assert schema.count("CHECK") >= expected
    finally:
        connection.close()
