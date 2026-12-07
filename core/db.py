"""Base SQLite commune de ZITOUNA.

Toutes les tables portent ``scenario_id`` (TEXT) et ``run_id`` (INTEGER).
Les tables d'entrée ``in_*`` sont écrites par ``core/scenario.py`` (données de base
+ deltas du scénario) ; les tables de sortie par les modules M1..M6.
``write_df`` remplace les lignes d'un scénario (idempotence) ; ``read_df`` les relit.
"""
from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB_DIR = ROOT / "db"

# --------------------------------------------------------------------------- #
# Schéma figé des tables de sortie (colonnes métier ; scenario_id et run_id
# sont ajoutées automatiquement).  Type SQLite : TEXT / INTEGER / REAL.
# --------------------------------------------------------------------------- #
OUTPUT_SCHEMA: dict[str, dict[str, str]] = {
    "runs": {
        "module": "TEXT", "status": "TEXT", "obj": "REAL", "gap": "REAL",
        "runtime_s": "REAL", "n_vars": "INTEGER", "n_constrs": "INTEGER",
        "iis_json": "TEXT", "message": "TEXT", "started_at": "TEXT",
    },
    "open_mills": {
        "mill_id": "TEXT", "level_k": "INTEGER", "cap_t_day": "REAL",
        "fixed_cost": "REAL", "is_bio": "INTEGER", "lat": "REAL", "lon": "REAL",
    },
    "zone_assignment": {
        "zone_id": "TEXT", "mill_id": "TEXT", "dist_km": "REAL", "transport_cost": "REAL",
    },
    "harvest_plan": {
        "orchard_id": "TEXT", "day": "INTEGER", "team_id": "TEXT", "tons": "REAL",
        "maturity_class": "TEXT", "mill_id": "TEXT",
    },
    "routes": {
        "day": "INTEGER", "mill_id": "TEXT", "truck_id": "TEXT", "seq": "INTEGER",
        "node_id": "TEXT", "arrival_time_h": "REAL", "load_t": "REAL", "km": "REAL",
    },
    # écart à la spec : colonne tons_late (part des olives « late ») pour le bonus
    # d'acidité de M4 (cf. docs/simplifications.md)
    "arrivals": {
        "mill_id": "TEXT", "product_p": "TEXT", "halfday_t": "INTEGER",
        "tons": "REAL", "tons_late": "REAL",
    },
    "oil_lots": {
        "lot_id": "TEXT", "mill_id": "TEXT", "line_id": "TEXT", "product_p": "TEXT",
        "halfday_t": "INTEGER", "age_days": "REAL", "olive_t": "REAL", "oil_t": "REAL",
        "acidity": "REAL", "peroxide": "REAL", "polyphenols": "REAL", "defect": "REAL",
        "is_bio": "INTEGER",
    },
    "pond_levels": {
        "mill_id": "TEXT", "halfday_t": "INTEGER", "level_m3": "REAL", "smax_m3": "REAL",
    },
    "grade_volumes": {
        "iteration": "INTEGER", "grade_g": "TEXT", "lot_id": "TEXT", "volume_t": "REAL",
    },
    "blend_duals": {
        "iteration": "INTEGER", "constraint": "TEXT", "grade_g": "TEXT", "dual_pi": "REAL",
    },
    "sales_plan": {
        "iteration": "INTEGER", "grade_g": "TEXT", "market_k": "TEXT", "month_t": "INTEGER",
        "port_p": "TEXT", "sold_t": "REAL", "containers": "INTEGER", "shipped": "INTEGER",
        "stock_t": "REAL",
    },
    "grade_prices": {
        "iteration": "INTEGER", "grade_g": "TEXT", "price_tnd_t": "REAL", "source": "TEXT",
    },
    # écart à la spec : journal de la boucle M5<->M6 (une ligne par itération et grade)
    "loop_log": {
        "iteration": "INTEGER", "grade_g": "TEXT", "price_tnd_t": "REAL",
        "volume_t": "REAL", "margin_tnd": "REAL", "max_rel_change": "REAL",
    },
    "kpis": {
        "module": "TEXT", "kpi_name": "TEXT", "value": "REAL", "unit": "TEXT",
    },
    "scenarios": {
        "name": "TEXT", "description": "TEXT", "deltas_json": "TEXT", "created_at": "TEXT",
    },
}

COMMON_COLS = {"scenario_id": "TEXT", "run_id": "INTEGER"}


def db_path(size: str = "small") -> Path:
    """Chemin du fichier SQLite (un fichier par taille d'instance)."""
    env = os.environ.get("ZITOUNA_DB")
    if env:
        return Path(env)
    DEFAULT_DB_DIR.mkdir(parents=True, exist_ok=True)
    return DEFAULT_DB_DIR / f"zitouna_{size}.sqlite"


class DB:
    """Accès à la base commune."""

    def __init__(self, path: str | Path | None = None, size: str = "small"):
        self.path = Path(path) if path else db_path(size)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.init_schema()

    # -- connexion -------------------------------------------------------- #
    @contextmanager
    def connect(self):
        con = sqlite3.connect(self.path)
        try:
            yield con
            con.commit()
        finally:
            con.close()

    def init_schema(self) -> None:
        """Crée les tables de sortie si absentes (schéma figé)."""
        with self.connect() as con:
            for table, cols in OUTPUT_SCHEMA.items():
                allc = {**COMMON_COLS, **cols}
                ddl = ", ".join(f'"{c}" {t}' for c, t in allc.items())
                con.execute(f'CREATE TABLE IF NOT EXISTS "{table}" ({ddl})')
                # migration : une base créée par une version antérieure reçoit les colonnes ajoutées
                have = {r[1] for r in con.execute(f'PRAGMA table_info("{table}")')}
                for c, t in allc.items():
                    if c not in have:
                        con.execute(f'ALTER TABLE "{table}" ADD COLUMN "{c}" {t}')
                con.execute(
                    f'CREATE INDEX IF NOT EXISTS "ix_{table}_sc" ON "{table}"(scenario_id)'
                )

    def tables(self) -> list[str]:
        with self.connect() as con:
            rows = con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        return sorted(r[0] for r in rows)

    # -- lecture / écriture ---------------------------------------------- #
    def write_df(self, table: str, df: pd.DataFrame, scenario_id: str,
                 run_id: int | None = None, where: dict | None = None) -> None:
        """Remplace les lignes de ``table`` pour ``scenario_id`` (et ``where`` éventuel).

        Les tables de sortie doivent respecter ``OUTPUT_SCHEMA`` ; les tables
        d'entrée ``in_*`` sont (re)créées à la volée avec les colonnes du DataFrame.
        """
        df = df.copy()
        df["scenario_id"] = scenario_id
        df["run_id"] = run_id
        with self.connect() as con:
            if table in OUTPUT_SCHEMA:
                expected = list(COMMON_COLS) + list(OUTPUT_SCHEMA[table])
                missing = [c for c in OUTPUT_SCHEMA[table] if c not in df.columns]
                extra = [c for c in df.columns if c not in expected]
                if missing or extra:
                    raise ValueError(
                        f"Table {table} : colonnes manquantes {missing}, en trop {extra}")
                df = df[expected]
            else:
                if not table.startswith("in_"):
                    raise ValueError(f"Table inconnue : {table}")
                self._ensure_input_table(con, table, df)
            clause, params = "scenario_id = ?", [scenario_id]
            for k, v in (where or {}).items():
                clause += f' AND "{k}" = ?'
                params.append(v)
            if self._exists(con, table):
                con.execute(f'DELETE FROM "{table}" WHERE {clause}', params)
            if len(df):
                df.to_sql(table, con, if_exists="append", index=False)

    def read_df(self, table: str, scenario_id: str, where: dict | None = None) -> pd.DataFrame:
        """Lit les lignes de ``table`` pour ``scenario_id`` (DataFrame vide si rien)."""
        with self.connect() as con:
            if not self._exists(con, table):
                return pd.DataFrame()
            clause, params = "scenario_id = ?", [scenario_id]
            for k, v in (where or {}).items():
                clause += f' AND "{k}" = ?'
                params.append(v)
            df = pd.read_sql_query(f'SELECT * FROM "{table}" WHERE {clause}', con, params=params)
        drop = ["scenario_id"] if table == "runs" else ["scenario_id", "run_id"]
        return df.drop(columns=drop, errors="ignore")

    def delete_scenario(self, table: str, scenario_id: str) -> None:
        with self.connect() as con:
            if self._exists(con, table):
                con.execute(f'DELETE FROM "{table}" WHERE scenario_id = ?', [scenario_id])

    # -- runs / kpis ------------------------------------------------------ #
    def new_run(self, scenario_id: str, module: str) -> int:
        """Réserve un run_id et insère une ligne RUNNING dans ``runs``."""
        with self.connect() as con:
            nxt = con.execute("SELECT COALESCE(MAX(run_id), 0) + 1 FROM runs").fetchone()[0]
            con.execute(
                "INSERT INTO runs (scenario_id, run_id, module, status, started_at) "
                "VALUES (?, ?, ?, 'RUNNING', ?)",
                [scenario_id, nxt, module, datetime.now().isoformat(timespec="seconds")],
            )
        return int(nxt)

    def finish_run(self, run_id: int, **fields) -> None:
        if "iis_json" in fields and not isinstance(fields["iis_json"], (str, type(None))):
            fields["iis_json"] = json.dumps(fields["iis_json"], ensure_ascii=False)
        sets = ", ".join(f'"{k}" = ?' for k in fields)
        with self.connect() as con:
            con.execute(f"UPDATE runs SET {sets} WHERE run_id = ?", [*fields.values(), run_id])

    def last_run(self, scenario_id: str, module: str) -> dict | None:
        with self.connect() as con:
            con.row_factory = sqlite3.Row
            r = con.execute(
                "SELECT * FROM runs WHERE scenario_id = ? AND module = ? "
                "ORDER BY run_id DESC LIMIT 1", [scenario_id, module]).fetchone()
        return dict(r) if r else None

    def write_kpis(self, scenario_id: str, module: str, kpis: dict, run_id: int | None) -> None:
        """``kpis`` : {nom: (valeur, unité)} ; remplace les KPI du module pour ce scénario."""
        df = pd.DataFrame(
            [{"module": module, "kpi_name": k, "value": float(v[0]), "unit": v[1]}
             for k, v in kpis.items()],
            columns=["module", "kpi_name", "value", "unit"],
        )
        self.write_df("kpis", df, scenario_id, run_id, where={"module": module})

    # -- utilitaires ------------------------------------------------------ #
    @staticmethod
    def _exists(con, table: str) -> bool:
        return con.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", [table]
        ).fetchone() is not None

    def _ensure_input_table(self, con, table: str, df: pd.DataFrame) -> None:
        """Recrée une table d'entrée si ses colonnes ont changé."""
        if self._exists(con, table):
            cols = [r[1] for r in con.execute(f'PRAGMA table_info("{table}")')]
            if set(cols) == set(df.columns):
                return
            con.execute(f'DROP TABLE "{table}"')
        df.head(0).to_sql(table, con, index=False)
