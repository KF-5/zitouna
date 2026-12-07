"""Import CSV/XLSX/JSON équivalents ; fichiers invalides → erreurs lisibles ; schéma SQLite."""
import json

import pandas as pd
import pytest

from core import io
from core.db import DB, OUTPUT_SCHEMA
from generator.make_instance import generate, write


@pytest.fixture(scope="module")
def instance_dir(tmp_path_factory):
    d = tmp_path_factory.mktemp("data")
    (d / "small").mkdir()
    for f in ("params.json", "grades.json"):
        (d / f).write_text((io.DATA_DIR / f).read_text(encoding="utf-8"), encoding="utf-8")
    write(generate("small", 42), d / "small")
    return d


def test_generator_is_deterministic():
    a, b = generate("small", 42), generate("small", 42)
    for k in a:
        if k != "_instance":
            pd.testing.assert_frame_equal(a[k], b[k])
    assert a["_instance"] == b["_instance"]
    assert not generate("small", 7)["orchards"].equals(a["orchards"])


def test_load_instance_ok(instance_dir):
    tables, params = io.load_instance("small", instance_dir)
    assert set(tables) == set(io.INPUT_SCHEMAS)
    assert len(tables["zones"]) == 6 and len(tables["orchards"]) == 12
    assert params["horizon_days"] == 10 and "delta_acid_per_day" in params
    # garanties de faisabilité du générateur
    cap = tables["mill_levels"].groupby("mill_id").cap_t_day.max().sum()
    assert cap >= 1.2 * tables["zones"].peak_t_day.sum()
    assert tables["mills"].is_bio.sum() >= 1


def test_csv_xlsx_json_equivalent(instance_dir, tmp_path):
    df = io.load_table(instance_dir / "small", "orchards")
    df.to_csv(tmp_path / "o.csv", index=False)
    df.to_excel(tmp_path / "o.xlsx", index=False)
    (tmp_path / "o.json").write_text(json.dumps(df.to_dict("records")), encoding="utf-8")
    loaded = [io.validate(io.read_table(tmp_path / f"o.{e}"), "orchards")
              for e in ("csv", "xlsx", "json")]
    for other in loaded[1:]:
        pd.testing.assert_frame_equal(loaded[0], other, check_dtype=False)


def test_missing_column_readable(instance_dir):
    df = io.load_table(instance_dir / "small", "teams").drop(columns=["prod_t_day"])
    with pytest.raises(io.DataValidationError) as e:
        io.validate(df, "teams")
    assert "colonnes manquantes : prod_t_day" in str(e.value)


def test_bad_type_and_range_readable(instance_dir):
    df = io.load_table(instance_dir / "small", "orchards")
    df["q_t"] = df["q_t"].astype(object)
    df.loc[0, "q_t"] = "beaucoup"
    df.loc[1, "lat"] = 48.0
    with pytest.raises(io.DataValidationError) as e:
        io.validate(df, "orchards")
    msg = str(e.value)
    assert "q_t" in msg and "beaucoup" in msg and "lat" in msg


def test_duplicate_key_and_bad_format(tmp_path):
    df = pd.DataFrame({"day": [1, 1], "rain": [0, 1]})
    with pytest.raises(io.DataValidationError, match="doublons"):
        io.validate(df, "weather")
    (tmp_path / "x.txt").write_text("a")
    with pytest.raises(io.DataValidationError, match="non pris en charge"):
        io.read_table(tmp_path / "x.txt")


def test_foreign_keys(instance_dir):
    tables, _ = io.load_instance("small", instance_dir)
    tables["orchards"].loc[0, "zone_id"] = "Z99"
    with pytest.raises(io.DataValidationError, match="Z99"):
        io.check_references(tables)


def test_db_schema_and_idempotent_write(tmp_path):
    db = DB(tmp_path / "t.sqlite")
    assert set(OUTPUT_SCHEMA) <= set(db.tables())
    df = pd.DataFrame({"zone_id": ["Z01"], "mill_id": ["H01"], "dist_km": [3.0],
                       "transport_cost": [10.0]})
    db.write_df("zone_assignment", df, "S0", run_id=1)
    db.write_df("zone_assignment", df, "S0", run_id=2)
    db.write_df("zone_assignment", df, "S1", run_id=3)
    assert len(db.read_df("zone_assignment", "S0")) == 1
    assert len(db.read_df("zone_assignment", "S1")) == 1
    with pytest.raises(ValueError, match="manquantes"):
        db.write_df("zone_assignment", df.drop(columns=["dist_km"]), "S0")
