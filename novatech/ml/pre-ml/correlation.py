"""
Pre-ML: Correlación de Pearson entre todas las variables del pipeline.

Carga todos los CSVs exportados por la pipeline (pipeline/data/**/*.csv),
construye un panel ancho (country × year) con una columna por variable,
y calcula la matriz de correlación de Pearson por pares.

Salidas (ml/pre-ml/output/):
    long_panel.csv          - panel combinado (filas: country-year-variable, columnas: country, year, variable, value)
    pearson_r.csv           - formato largo: (var_a, var_b, pearson_r)
    pearson_pvalue.csv      - formato largo: (var_a, var_b, p_value)
    strong_correlations.csv - pares con |r| >= 0.7 y p < 0.05, ordenados por |r|
"""

import os
import re
import pathlib

import numpy as np
import pandas as pd
from scipy import stats


# ── Configuración ────────────────────────────────────────────────────────────

_SCRIPT_DIR = pathlib.Path(__file__).parent
_DATA_DIR   = _SCRIPT_DIR.parent.parent / "pipeline" / "data"
_OUTPUT_DIR = _SCRIPT_DIR / "data"

# Mínimo de observaciones solapadas para calcular r (evitar correlaciones espurias)
_MIN_PAIRS = 10

# Umbral para el resumen de correlaciones fuertes
_R_THRESHOLD = 0.70
_P_THRESHOLD = 0.05


# ── Carga de datos ───────────────────────────────────────────────────────────

def _slugify(s: str) -> str:
    return re.sub(r"[^\w]+", "_", str(s)).strip("_").lower()


def _load_eurostat(csv_path: pathlib.Path, var_name: str) -> pd.DataFrame:
    """
    Lee un CSV de Eurostat (esquema: geo_label, time_code, nace_r2_code, value).
    Agrega los sectores nace_r2 sumando los valores numéricos (empresas, euros, personas).
    Devuelve DataFrame con columnas [country, year, var_name].
    """
    df = pd.read_csv(csv_path, dtype={"time_code": int})
    df["country"] = df["geo_label"].str.strip().str.lower()
    df["year"]    = df["time_code"]
    agg = (
        df.groupby(["country", "year"])["value"]
        .sum(min_count=1)          # NaN si todos los valores son NaN
        .reset_index()
        .rename(columns={"value": var_name})
    )
    return agg


def _load_oecd(csv_path: pathlib.Path, var_base: str) -> list[pd.DataFrame]:
    """
    Lee un CSV de la OCDE (esquema: REF_AREA_label, TIME_PERIOD_code, UNIT_MEASURE_code, value).
    Si el archivo tiene varias unidades de medida, crea una variable por unidad.
    Devuelve lista de DataFrames, cada uno con columnas [country, year, var_name].
    """
    df = pd.read_csv(csv_path, dtype={"TIME_PERIOD_code": int})
    df["country"] = df["REF_AREA_label"].str.strip().str.lower()
    df["year"]    = df["TIME_PERIOD_code"]

    units = df["UNIT_MEASURE_code"].unique()
    frames: list[pd.DataFrame] = []
    for unit in units:
        sub = df[df["UNIT_MEASURE_code"] == unit]
        col_name = var_base if len(units) == 1 else f"{var_base}__{_slugify(unit)}"
        agg = (
            sub.groupby(["country", "year"])["value"]
            .mean()
            .reset_index()
            .rename(columns={"value": col_name})
        )
        frames.append(agg)
    return frames


# ── Construcción del panel largo ─────────────────────────────────────────────

def build_long_panel(data_dir: pathlib.Path) -> pd.DataFrame:
    """
    Recorre data_dir recursivamente, carga todos los CSVs y los concatena en un
    único DataFrame largo con columnas [country, year, variable, value].
    """
    frames: list[pd.DataFrame] = []

    for csv_path in sorted(data_dir.rglob("*.csv")):
        benchmark = csv_path.parent.name    # p.ej. retention_macro
        indicator = csv_path.stem           # p.ej. enterprises_number
        var_base  = f"{benchmark}__{indicator}"

        header = pd.read_csv(csv_path, nrows=0).columns.tolist()

        if "geo_code" in header:
            tidy_list = [_load_eurostat(csv_path, var_base)]
        elif "REF_AREA_code" in header:
            tidy_list = _load_oecd(csv_path, var_base)
        else:
            print(f"  [SKIP] Esquema desconocido: {csv_path.relative_to(data_dir)}")
            continue

        for tidy in tidy_list:
            var_col = [c for c in tidy.columns if c not in ("country", "year")][0]
            long = tidy[["country", "year", var_col]].copy()
            long["variable"] = var_col
            long = long.rename(columns={var_col: "value"})[["country", "year", "variable", "value"]]
            frames.append(long)

    if not frames:
        raise RuntimeError(f"No se encontraron CSVs en {data_dir}")

    return (
        pd.concat(frames, ignore_index=True)
        .sort_values(["country", "year", "variable"])
        .reset_index(drop=True)
    )


# ── Correlación de Pearson ───────────────────────────────────────────────────

def pearson_matrix(
    wide: pd.DataFrame,
    min_pairs: int = _MIN_PAIRS,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Calcula la correlación de Pearson por pares para todas las columnas numéricas
    (excluyendo 'year'). Las celdas con menos de min_pairs observaciones solapadas
    se dejan como NaN.

    Devuelve (r_matrix, pvalue_matrix).
    """
    value_cols = [
        c for c in wide.select_dtypes(include=np.number).columns
        if c != "year"
    ]
    n = len(value_cols)
    r_mat = pd.DataFrame(np.nan, index=value_cols, columns=value_cols, dtype=float)
    p_mat = pd.DataFrame(np.nan, index=value_cols, columns=value_cols, dtype=float)

    for i in range(n):
        r_mat.iloc[i, i] = 1.0
        p_mat.iloc[i, i] = 0.0
        for j in range(i + 1, n):
            a, b = wide[value_cols[i]], wide[value_cols[j]]
            mask = a.notna() & b.notna()
            if mask.sum() < min_pairs:
                continue
            r, p = stats.pearsonr(a[mask], b[mask])
            r_mat.iloc[i, j] = r_mat.iloc[j, i] = r
            p_mat.iloc[i, j] = p_mat.iloc[j, i] = p

    return r_mat, p_mat


# ── Resumen de correlaciones fuertes ─────────────────────────────────────────

def strong_correlations(
    r_mat: pd.DataFrame,
    p_mat: pd.DataFrame,
    r_threshold: float = _R_THRESHOLD,
    p_threshold: float = _P_THRESHOLD,
) -> pd.DataFrame:
    """
    Extrae los pares de variables con |r| >= r_threshold y p < p_threshold,
    ordenados de mayor a menor |r|.
    """
    cols = r_mat.columns.tolist()
    rows = []
    for i in range(len(cols)):
        for j in range(i + 1, len(cols)):
            r = r_mat.iloc[i, j]
            p = p_mat.iloc[i, j]
            if pd.notna(r) and abs(r) >= r_threshold and pd.notna(p) and p < p_threshold:
                rows.append({
                    "var_a":     cols[i],
                    "var_b":     cols[j],
                    "pearson_r": round(float(r), 4),
                    "p_value":   round(float(p), 6),
                })
    if not rows:
        return pd.DataFrame(columns=["var_a", "var_b", "pearson_r", "p_value"])
    return (
        pd.DataFrame(rows)
        .sort_values("pearson_r", key=abs, ascending=False)
        .reset_index(drop=True)
    )


# ── Main ─────────────────────────────────────────────────────────────────────

def main() -> None:
    os.makedirs(_OUTPUT_DIR, exist_ok=True)

    print(f"[1/3] Cargando CSVs desde {_DATA_DIR} ...")
    long = build_long_panel(_DATA_DIR)
    n_vars = long["variable"].nunique()
    n_rows = long[["country", "year"]].drop_duplicates().shape[0]
    print(f"      {n_rows} combinaciones country-year × {n_vars} variables ({len(long)} filas)")
    long.to_csv(_OUTPUT_DIR / "long_panel.csv", index=False, encoding="utf-8", sep=";", decimal=",")
    print("      → long_panel.csv")

    # Pivotamos a ancho solo para calcular correlaciones
    wide = long.pivot_table(index=["country", "year"], columns="variable", values="value").reset_index()
    wide.columns.name = None

    print("[2/3] Calculando correlaciones de Pearson ...")
    r_mat, p_mat = pearson_matrix(wide)

    # Formato largo: triángulo superior (sin la diagonal)
    _triu_mask = np.triu(np.ones(r_mat.shape, dtype=bool), k=1)
    r_long = (
        r_mat.where(_triu_mask)
        .stack()
        .reset_index()
        .rename(columns={"level_0": "var_a", "level_1": "var_b", 0: "pearson_r"})
    )
    p_long = (
        p_mat.where(_triu_mask)
        .stack()
        .reset_index()
        .rename(columns={"level_0": "var_a", "level_1": "var_b", 0: "p_value"})
    )
    r_long.to_csv(_OUTPUT_DIR / "pearson_r.csv", index=False, encoding="utf-8", sep=";", decimal=",")
    p_long.to_csv(_OUTPUT_DIR / "pearson_pvalue.csv", index=False, encoding="utf-8", sep=";", decimal=",")
    print("      → pearson_r.csv, pearson_pvalue.csv")

    print("[3/3] Calculando Fisher z e intervalos de confianza ...")

    fisher_rows = []
    value_cols = r_mat.columns.tolist()

    EPS = 1e-12  # evita r=1 o r=-1 exactos

    for i in range(len(value_cols)):
        for j in range(i + 1, len(value_cols)):
            var_a = value_cols[i]
            var_b = value_cols[j]
            r = r_mat.iloc[i, j]
            p = p_mat.iloc[i, j]

            if pd.isna(r):
                continue

            # número de pares usados
            a = wide[var_a]
            b = wide[var_b]
            mask = a.notna() & b.notna()
            n = mask.sum()

            if n < 4:
                # no es posible calcular Fisher con n < 4
                continue

            # --- Sanitizar r ---
            r_safe = np.clip(r, -1 + EPS, 1 - EPS)

            # --- Fisher z ---
            z = 0.5 * np.log((1 + r_safe) / (1 - r_safe))
            se = 1 / np.sqrt(n - 3)
            z_lower = z - 1.96 * se
            z_upper = z + 1.96 * se

            # volver a r
            def z_to_r(z):
                return (np.exp(2*z) - 1) / (np.exp(2*z) + 1)

            r_lower = z_to_r(z_lower)
            r_upper = z_to_r(z_upper)

            fisher_rows.append({
                "var_a": var_a,
                "var_b": var_b,
                "r": r,
                "p_value": p,
                "n_pairs": n,
                "z_fisher": z,
                "se_z": se,
                "r_lower_95": r_lower,
                "r_upper_95": r_upper,
            })

    fisher_df = pd.DataFrame(fisher_rows)
    fisher_df.to_csv(_OUTPUT_DIR / "pearson_fisher.csv", index=False, sep=";", decimal=",")
    print("      → pearson_fisher.csv")

    print("\nDone. Vuelva cuando quiera si gusta señora homer.")


if __name__ == "__main__":
    main()
