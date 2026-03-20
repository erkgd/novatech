"""
Pre-ML: Correlación de Pearson entre todas las variables del pipeline.

Carga todos los CSVs exportados por la pipeline (pipeline/data/**/*.csv),
construye un panel ancho (country × year) con una columna por variable,
y calcula la matriz de correlación de Pearson por pares.

Salidas (ml/pre-ml/output/):
    wide_panel.csv          - panel combinado (filas: country-year, columnas: variables)
    pearson_r.csv           - matriz de coeficientes r
    pearson_pvalue.csv      - matriz de p-valores asociados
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


# ── Construcción del panel ancho ─────────────────────────────────────────────

def build_wide_panel(data_dir: pathlib.Path) -> pd.DataFrame:
    """
    Recorre data_dir recursivamente, carga todos los CSVs y los une en un
    único DataFrame ancho indexado por (country, year).
    """
    wide: pd.DataFrame | None = None

    for csv_path in sorted(data_dir.rglob("*.csv")):
        benchmark = csv_path.parent.name    # p.ej. retention_macro
        indicator = csv_path.stem           # p.ej. enterprises_number
        var_base  = f"{benchmark}__{indicator}"

        header = pd.read_csv(csv_path, nrows=0).columns.tolist()

        if "geo_code" in header:
            frames = [_load_eurostat(csv_path, var_base)]
        elif "REF_AREA_code" in header:
            frames = _load_oecd(csv_path, var_base)
        else:
            print(f"  [SKIP] Esquema desconocido: {csv_path.relative_to(data_dir)}")
            continue

        for tidy in frames:
            wide = tidy if wide is None else wide.merge(tidy, on=["country", "year"], how="outer")

    if wide is None:
        raise RuntimeError(f"No se encontraron CSVs en {data_dir}")

    return wide.sort_values(["country", "year"]).reset_index(drop=True)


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
    wide = build_wide_panel(_DATA_DIR)
    n_rows, n_vars = wide.shape[0], wide.shape[1] - 2   # sin country y year
    print(f"      {n_rows} filas country-year × {n_vars} variables")
    wide.to_csv(_OUTPUT_DIR / "wide_panel.csv", index=False, encoding="utf-8", sep=";", decimal=",")
    print("      → wide_panel.csv")

    print("[2/3] Calculando correlaciones de Pearson ...")
    r_mat, p_mat = pearson_matrix(wide)
    r_mat.to_csv(_OUTPUT_DIR / "pearson_r.csv", encoding="utf-8", sep=";", decimal=",")
    p_mat.to_csv(_OUTPUT_DIR / "pearson_pvalue.csv", encoding="utf-8", sep=";", decimal=",")
    print("      → pearson_r.csv, pearson_pvalue.csv")

    print(f"[3/3] Resumen de pares fuertes (|r| ≥ {_R_THRESHOLD}, p < {_P_THRESHOLD}) ...")
    summary = strong_correlations(r_mat, p_mat)
    if summary.empty:
        print("      Ningún par supera los umbrales con los datos actuales.")
    else:
        summary.to_csv(_OUTPUT_DIR / "strong_correlations.csv", index=False, encoding="utf-8", sep=";", decimal=",")
        print(f"      {len(summary)} pares → strong_correlations.csv")
        print()
        print(summary.head(20).to_string(index=False))

    print("\nDone.")


if __name__ == "__main__":
    main()
