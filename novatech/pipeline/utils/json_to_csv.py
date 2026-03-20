"""
Converters de respuesta JSON a CSV para las dos APIs del proyecto.

Eurostat REST v1  → formato JSON-STAT (dimensiones + valores indexados linealmente)
OECD SDMX-JSON   → formato SDMX-JSON (dataSets + observations con clave "d0:d1:...")

Ambas funciones devuelven un pandas DataFrame listo para exportar con .to_csv().
"""

import math
import os
import re
from typing import Any

import pandas as pd


# ---------------------------------------------------------------------------
# Eurostat REST v1  (JSON-STAT)
# ---------------------------------------------------------------------------

def eurostat_to_df(response: dict) -> pd.DataFrame:
    """
    Convierte la respuesta JSON-STAT de la API REST v1 de Eurostat a DataFrame.

    Estructura esperada:
        response["id"]        -> lista ordenada de nombres de dimensión
        response["size"]      -> tamaño de cada dimensión (mismo orden que id)
        response["dimension"] -> metadatos de cada dimensión (index + label)
        response["value"]     -> dict {str(linear_index): valor} (datos dispersos)

    Returns:
        DataFrame con una columna por dimensión + columna "value".
    """
    dim_ids: list[str] = response["id"]
    sizes: list[int]   = response["size"]
    dimensions: dict   = response["dimension"]
    values: dict       = response["value"]

    # Para cada dimensión, mapa posición → código y código → etiqueta
    pos_to_code: list[dict[int, str]] = []
    code_to_label: list[dict[str, str]] = []
    for dim_id in dim_ids:
        cat = dimensions[dim_id]["category"]
        # index: {code: position}  →  invertir a {position: code}
        p2c = {v: k for k, v in cat["index"].items()}
        pos_to_code.append(p2c)
        code_to_label.append(cat.get("label", {}))

    # Calcular strides para decodificar el índice lineal
    # stride[i] = product(sizes[i+1:])
    strides: list[int] = []
    for i in range(len(sizes)):
        stride = math.prod(sizes[i + 1:]) if i + 1 < len(sizes) else 1
        strides.append(stride)

    rows: list[dict[str, Any]] = []
    for flat_idx_str, value in values.items():
        flat_idx = int(flat_idx_str)
        row: dict[str, Any] = {}
        remaining = flat_idx
        for i, (dim_id, stride) in enumerate(zip(dim_ids, strides)):
            pos = remaining // stride
            remaining %= stride
            code  = pos_to_code[i].get(pos, str(pos))
            label = code_to_label[i].get(code, code)
            row[f"{dim_id}_code"]  = code
            row[f"{dim_id}_label"] = label
        row["value"] = value
        rows.append(row)

    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# OECD SDMX-JSON
# ---------------------------------------------------------------------------

def oecd_to_df(response: dict) -> pd.DataFrame:
    """
    Convierte la respuesta SDMX-JSON (series-based) de la API de la OCDE a DataFrame.

    Soporta SDMX-JSON 1.0 (stats.oecd.org) y 2.0 (sdmx.oecd.org):

    SDMX-JSON 1.0:
        response["dataSets"][0]["series"]
        response.get("structure", {})

    SDMX-JSON 2.0:
        response["data"]["dataSets"][0]["series"]
        response["data"].get("structures", [{}])[0]

    Returns:
        DataFrame con una columna por dimensión de serie + dimensión temporal + "value".
    """
    # Detectar versión del formato SDMX-JSON
    if "dataSets" in response:
        # SDMX-JSON 1.0
        datasets   = response["dataSets"]
        structure  = response.get("structure", {})
    elif "data" in response and isinstance(response["data"], dict) and "dataSets" in response["data"]:
        # SDMX-JSON 2.0
        datasets   = response["data"]["dataSets"]
        structures = response["data"].get("structures", [{}])
        structure  = structures[0] if structures else {}
    else:
        raise ValueError(
            f"Formato OECD desconocido. Claves de nivel superior: {sorted(response.keys())}. "
            "Esperado 'dataSets' (SDMX 1.0) o 'data.dataSets' (SDMX 2.0)."
        )

    series_dims = structure.get("dimensions", {}).get("series", [])
    obs_dims    = structure.get("dimensions", {}).get("observation", [])

    series_data: dict = datasets[0].get("series", {})
    if not series_data:
        raise ValueError("El dataset OECD no contiene series de datos ('series' vacío o ausente).")

    rows: list[dict[str, Any]] = []
    for series_key, series_val in series_data.items():
        series_indices = [int(i) for i in series_key.split(":")]

        # Decodificar dimensiones de serie
        base_row: dict[str, Any] = {}
        for pos, idx in enumerate(series_indices):
            if pos < len(series_dims):
                dim     = series_dims[pos]
                values  = dim.get("values", [])
                entry   = values[idx] if idx < len(values) else {}
                col_id  = dim.get("id", f"dim{pos}")
                base_row[f"{col_id}_code"]  = entry.get("id",   str(idx))
                base_row[f"{col_id}_label"] = entry.get("name", str(idx))
            else:
                base_row[f"dim{pos}"] = idx

        # Decodificar observaciones (dimensión temporal)
        for time_key, obs_val in series_val.get("observations", {}).items():
            time_idx = int(time_key)
            row = dict(base_row)
            if obs_dims:
                time_dim = obs_dims[0]
                t_values = time_dim.get("values", [])
                t_entry  = t_values[time_idx] if time_idx < len(t_values) else {}
                col_id   = time_dim.get("id", "TIME_PERIOD")
                row[f"{col_id}_code"]  = t_entry.get("id",   str(time_idx))
                row[f"{col_id}_label"] = t_entry.get("name", str(time_idx))
            else:
                row["time_idx"] = time_idx
            row["value"] = obs_val[0] if obs_val else None
            rows.append(row)

    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Escritura a CSV
# ---------------------------------------------------------------------------

def save_csv(df: pd.DataFrame, path: str) -> None:
    """Guarda el DataFrame como CSV UTF-8 sin el índice de pandas."""
    df.to_csv(path, index=False, encoding="utf-8")


def save_csv_split(df: pd.DataFrame, benchmark_dir: str, split_col: str) -> None:
    """
    Divide el DataFrame por los valores únicos de split_col y guarda cada
    grupo como un CSV independiente dentro de benchmark_dir.

    El nombre de cada archivo se deriva sanitizando el valor del indicador
    (minúsculas, espacios y caracteres especiales → guión bajo).

    Args:
        df:            DataFrame completo del benchmark.
        benchmark_dir: Carpeta destino (se crea si no existe).
        split_col:     Columna por la que dividir (p.ej. 'indic_sb_label' o 'MEASURE_label').
    """
    os.makedirs(benchmark_dir, exist_ok=True)
    for indicator_value, group_df in df.groupby(split_col, sort=True):
        safe_name = re.sub(r"[^\w]+", "_", str(indicator_value)).strip("_").lower()
        path = os.path.join(benchmark_dir, f"{safe_name}.csv")
        group_df.to_csv(path, index=False, encoding="utf-8")
