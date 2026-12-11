"""Shared by the tests that run the converted sample mapping on the sample data."""

import subprocess
import sys
from pathlib import Path

import duckdb
import pytest

import load_data  # scripts/load_data.py
from pc2dbt.cli import main

ROOT = Path(__file__).resolve().parent.parent
SAMPLE_XML = ROOT / "FLOWLINE_DEMO_JAFFLESHOP.xml"


@pytest.fixture(scope="session")
def built_project(tmp_path_factory):
    """Convert the sample and `dbt build` it, once per test run, all in a temporary folder.

    Returns the folder, which holds `warehouse.duckdb` and the dbt project in `project/`.
    """
    csv_files = [load_data.CSV_DIR / f"{table}.csv" for table in load_data.TABLES]
    if not all(path.exists() for path in csv_files):
        pytest.skip("sample data not downloaded: run `.venv/bin/python scripts/load_data.py`")

    folder = tmp_path_factory.mktemp("sample")
    database = folder / "warehouse.duckdb"
    project = folder / "project"
    load_data.main(database)
    assert main([str(SAMPLE_XML), "-o", str(project), "--database", str(database)]) == 0

    dbt = Path(sys.executable).with_name("dbt")  # the one installed next to this Python
    command = [dbt, "build", "--project-dir", project, "--profiles-dir", project]
    result = subprocess.run(command, cwd=folder, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    return folder


@pytest.fixture
def db(built_project):
    """A read-only connection to the database that dbt built."""
    with duckdb.connect(str(built_project / "warehouse.duckdb"), read_only=True) as connection:
        yield connection
