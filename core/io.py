"""Import des données d'entrée (CSV / XLSX / JSON) et validation maison.

Chaque table d'entrée a un schéma (colonnes obligatoires, type, bornes).
``read_table`` lit un fichier quel que soit son format ; ``validate`` vérifie et
convertit les types, et lève ``DataValidationError`` avec des messages lisibles
(affichés tels quels dans l'interface).
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
FORMATS = (".csv", ".xlsx", ".json")


class DataValidationError(ValueError):
    """Erreur de données lisible par un humain (liste de problèmes)."""

    def __init__(self, table: str, problems: list[str]):
        self.table = table
        self.problems = problems
        super().__init__(f"Fichier « {table} » invalide :\n- " + "\n- ".join(problems))


# (type, min, max) ; type ∈ str | int | float | bool  (bool stocké 0/1)
# min / max = None si pas de borne.
INPUT_SCHEMAS: dict[str, dict[str, tuple]] = {
    "zones": {
        "zone_id": ("str", None, None), "name": ("str", None, None),
        "governorate": ("str", None, None),
        "lat": ("float", 30.0, 38.0), "lon": ("float", 7.0, 12.0),
        "peak_t_day": ("float", 0, None), "is_bio": ("bool", None, None),
    },
    "mills": {
        "mill_id": ("str", None, None), "name": ("str", None, None),
        "zone_id": ("str", None, None),
        "lat": ("float", 30.0, 38.0), "lon": ("float", 7.0, 12.0),
        "is_bio": ("bool", None, None), "n_lines": ("int", 1, 10),
        "smax_m3": ("float", 0, None), "evap_m3_halfday": ("float", 0, None),
        "prod_cost_t": ("float", 0, None),
    },
    "mill_levels": {
        "mill_id": ("str", None, None), "level_k": ("int", 1, 10),
        "cap_t_day": ("float", 0, None), "fixed_cost": ("float", 0, None),
    },
    "orchards": {
        "orchard_id": ("str", None, None), "zone_id": ("str", None, None),
        "lat": ("float", 30.0, 38.0), "lon": ("float", 7.0, 12.0),
        "variety": ("str", None, None), "is_bio": ("bool", None, None),
        "q_t": ("float", 0, None), "mat_start": ("int", 1, None), "mat_end": ("int", 1, None),
        "tw_open_h": ("float", 0, 24), "tw_close_h": ("float", 0, 24),
        "service_h": ("float", 0, 24),
    },
    "teams": {
        "team_id": ("str", None, None), "prod_t_day": ("float", 0, None),
        "cost_day": ("float", 0, None), "max_days": ("int", 0, None),
    },
    "trucks": {
        "truck_id": ("str", None, None), "capacity_t": ("float", 0, None),
        "fixed_cost": ("float", 0, None), "cost_km": ("float", 0, None),
    },
    "weather": {"day": ("int", 1, None), "rain": ("bool", None, None)},
    "outages": {
        "mill_id": ("str", None, None), "day_start": ("int", 1, None),
        "day_end": ("int", 1, None),
    },
    "products": {
        "product_p": ("str", None, None), "variety": ("str", None, None),
        "is_bio": ("bool", None, None), "yield_r": ("float", 0.18, 0.22),
        "setup_cost": ("float", 0, None), "acid_base": ("float", 0, None),
        "perox_base": ("float", 0, None), "poly_base": ("float", 0, None),
    },
    "markets": {
        "market_k": ("str", None, None), "name": ("str", None, None),
        "is_eu": ("bool", None, None), "is_export": ("bool", None, None),
    },
    "market_prices": {
        "grade_g": ("str", None, None), "market_k": ("str", None, None),
        "month_t": ("int", 1, 12), "price_tnd_t": ("float", 0, None),
        "demand_t": ("float", 0, None),
    },
    "ports": {
        "port_p": ("str", None, None), "name": ("str", None, None),
        "lat": ("float", 30.0, 38.0), "lon": ("float", 7.0, 12.0),
    },
    "shipping": {
        "port_p": ("str", None, None), "market_k": ("str", None, None),
        "fixed_cost": ("float", 0, None), "container_cost": ("float", 0, None),
    },
    "grades": {
        "grade_g": ("str", None, None), "label": ("str", None, None),
        "acid_max": ("float", 0, None), "perox_max": ("float", 0, None),
        "poly_min": ("float", 0, None), "defect_max": ("float", 0, None),
        "is_bio": ("bool", None, None), "price_init": ("float", 0, None),
    },
}

# Tables d'entrée propres à une instance (data/<size>/) ; grades est commune (data/).
INSTANCE_TABLES = [t for t in INPUT_SCHEMAS if t != "grades"]
# Tables qui peuvent être vides (ex. aucune panne en S0)
OPTIONAL_EMPTY = {"outages"}
# Clés primaires (unicité vérifiée)
KEYS = {
    "zones": ["zone_id"], "mills": ["mill_id"], "mill_levels": ["mill_id", "level_k"],
    "orchards": ["orchard_id"], "teams": ["team_id"], "trucks": ["truck_id"],
    "weather": ["day"], "products": ["product_p"], "markets": ["market_k"],
    "market_prices": ["grade_g", "market_k", "month_t"], "ports": ["port_p"],
    "shipping": ["port_p", "market_k"], "grades": ["grade_g"],
}


# --------------------------------------------------------------------------- #
def read_table(source, fmt: str | None = None) -> pd.DataFrame:
    """Lit un fichier CSV, XLSX ou JSON (liste d'enregistrements ou {"records": [...]}).

    ``source`` : chemin, ou objet fichier (upload Streamlit) avec ``fmt`` ou ``.name``.
    """
    name = str(getattr(source, "name", source))
    ext = (fmt or Path(name).suffix).lower()
    if not ext.startswith("."):
        ext = "." + ext
    try:
        if ext == ".csv":
            return pd.read_csv(source)
        if ext in (".xlsx", ".xls"):
            return pd.read_excel(source, engine="openpyxl")
        if ext == ".json":
            if hasattr(source, "read"):
                obj = json.load(source)
            else:
                obj = json.loads(Path(source).read_text(encoding="utf-8"))
            if isinstance(obj, dict):
                obj = obj.get("records", obj.get("data", obj))
            if not isinstance(obj, list):
                raise ValueError("le JSON doit être une liste d'objets ou {\"records\": [...]}")
            return pd.DataFrame(obj)
    except DataValidationError:
        raise
    except Exception as exc:  # message lisible
        raise DataValidationError(Path(name).name, [f"lecture impossible ({exc})"]) from exc
    raise DataValidationError(Path(name).name, [f"format « {ext} » non pris en charge "
                                                f"(attendus : CSV, XLSX, JSON)"])


def validate(df: pd.DataFrame, table: str) -> pd.DataFrame:
    """Vérifie colonnes, types, bornes, valeurs manquantes et unicité ; renvoie une copie typée."""
    if table not in INPUT_SCHEMAS:
        raise DataValidationError(table, [f"table inconnue (attendues : {', '.join(INPUT_SCHEMAS)})"])
    schema = INPUT_SCHEMAS[table]
    problems: list[str] = []
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]
    missing = [c for c in schema if c not in df.columns]
    if missing:
        problems.append(f"colonnes manquantes : {', '.join(missing)}")
    if df.empty and table not in OPTIONAL_EMPTY:
        problems.append("aucune ligne")
    if problems:
        raise DataValidationError(table, problems)

    for col, (typ, lo, hi) in schema.items():
        s = df[col]
        if s.isna().any():
            rows = [int(i) + 2 for i in s[s.isna()].index[:5]]
            problems.append(f"colonne « {col} » : valeurs manquantes (lignes {rows})")
            continue
        if typ == "str":
            df[col] = s.astype(str).str.strip()
            continue
        num = pd.to_numeric(s, errors="coerce")
        bad = num.isna()
        if bad.any():
            ex = s[bad].iloc[0]
            problems.append(f"colonne « {col} » : attendu {typ}, trouvé « {ex} » "
                            f"(ligne {int(s[bad].index[0]) + 2})")
            continue
        if typ == "int":
            if ((num - num.round()).abs() > 1e-9).any():
                problems.append(f"colonne « {col} » : attendu un entier")
                continue
            num = num.round().astype(int)
        elif typ == "bool":
            if not num.isin([0, 1]).all():
                problems.append(f"colonne « {col} » : attendu 0/1")
                continue
            num = num.astype(int)
        else:
            num = num.astype(float)
        if lo is not None and (num < lo).any():
            problems.append(f"colonne « {col} » : valeur < {lo} (min trouvé {num.min():g})")
        if hi is not None and (num > hi).any():
            problems.append(f"colonne « {col} » : valeur > {hi} (max trouvé {num.max():g})")
        df[col] = num

    key = KEYS.get(table)
    if key and not problems and df.duplicated(key).any():
        dup = df[df.duplicated(key, keep=False)][key].head(3).to_dict("records")
        problems.append(f"doublons sur la clé {key} : {dup}")
    if table == "orchards" and not problems and (df["mat_start"] > df["mat_end"]).any():
        problems.append("fenêtre de maturité vide (mat_start > mat_end)")
    if table == "orchards" and not problems and (df["tw_open_h"] >= df["tw_close_h"]).any():
        problems.append("fenêtre horaire vide (tw_open_h ≥ tw_close_h)")
    if problems:
        raise DataValidationError(table, problems)
    return df[list(schema) + [c for c in df.columns if c not in schema]]


def find_file(directory: Path, table: str) -> Path | None:
    """Premier fichier ``table.csv|xlsx|json`` trouvé dans ``directory``."""
    for ext in FORMATS:
        p = Path(directory) / f"{table}{ext}"
        if p.exists():
            return p
    return None


def load_table(directory: Path, table: str) -> pd.DataFrame:
    p = find_file(directory, table)
    if p is None:
        raise DataValidationError(table, [f"fichier introuvable dans {directory} "
                                          f"({table}.csv / .xlsx / .json)"])
    return validate(read_table(p), table)


def load_params(size: str, data_dir: Path = DATA_DIR) -> dict:
    """``data/params.json`` (valeurs par défaut) fusionné avec ``data/<size>/instance.json``."""
    params = json.loads((Path(data_dir) / "params.json").read_text(encoding="utf-8"))
    params = {k: v for k, v in params.items() if not k.startswith("_")}
    inst = Path(data_dir) / size / "instance.json"
    if inst.exists():
        params.update({k: v for k, v in json.loads(inst.read_text(encoding="utf-8")).items()
                       if not k.startswith("_")})
    return params


def load_instance(size: str, data_dir: Path = DATA_DIR) -> tuple[dict[str, pd.DataFrame], dict]:
    """Charge et valide toutes les tables d'une instance + les paramètres.

    Renvoie ``(tables, params)`` ; les erreurs de tous les fichiers sont regroupées.
    """
    tables: dict[str, pd.DataFrame] = {}
    errors: list[str] = []
    inst_dir = Path(data_dir) / size
    for t in INSTANCE_TABLES:
        try:
            tables[t] = load_table(inst_dir, t)
        except DataValidationError as e:
            errors.append(str(e))
    try:
        tables["grades"] = load_table(Path(data_dir), "grades")
    except DataValidationError as e:
        errors.append(str(e))
    if errors:
        raise DataValidationError(size, errors)
    check_references(tables)
    return tables, load_params(size, data_dir)


def check_references(t: dict[str, pd.DataFrame]) -> None:
    """Intégrité référentielle entre tables (clés étrangères)."""
    pb: list[str] = []

    def fk(child, col, parent, pcol):
        if child in t and parent in t:
            bad = {v for v in set(t[child][col]) - set(t[parent][pcol])
                   if not str(v).startswith("@")}  # références dynamiques (@largest)
            if bad:
                pb.append(f"{child}.{col} inconnus dans {parent} : {sorted(bad)[:5]}")

    fk("orchards", "zone_id", "zones", "zone_id")
    fk("mills", "zone_id", "zones", "zone_id")
    fk("mill_levels", "mill_id", "mills", "mill_id")
    fk("outages", "mill_id", "mills", "mill_id")
    fk("market_prices", "market_k", "markets", "market_k")
    fk("market_prices", "grade_g", "grades", "grade_g")
    fk("shipping", "port_p", "ports", "port_p")
    fk("shipping", "market_k", "markets", "market_k")
    if pb:
        raise DataValidationError("références", pb)
