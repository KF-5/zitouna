"""Toutes les pages Streamlit s'exécutent sans exception (base temporaire, S0 calculé)."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from core.db import DB
from core.orchestrator import run_pipeline

ROOT = Path(__file__).resolve().parents[1]
PAGES = [ROOT / "app.py"] + sorted((ROOT / "pages").glob("*.py"))


@pytest.fixture(scope="module")
def ui_db(tmp_path_factory, request):
    path = tmp_path_factory.mktemp("ui") / "ui.sqlite"
    mp = pytest.MonkeyPatch()
    mp.setenv("ZITOUNA_DB", str(path))
    run_pipeline(DB(path), "S0", "small", {"TimeLimit": 30, "Seed": 42, "Threads": 1})
    yield path
    mp.undo()


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_page_renders(ui_db, page):
    at = AppTest.from_file(str(page), default_timeout=120)
    at.run()
    assert not at.exception, [e.value for e in at.exception]


def test_module_page_optimise_button(ui_db):
    at = AppTest.from_file(str(ROOT / "pages" / "1_Huileries.py"), default_timeout=120)
    at.run()
    btn = next(b for b in at.button if b.label.startswith("⚙️ Optimiser"))
    btn.click().run()
    assert not at.exception
    assert any("OPTIMAL" in s.value for s in at.success)
