import json
import os

from utils.request import APIRequest


_CONFIG_PATH = os.path.join(os.path.dirname(__file__), "..", "config", "setup.json")

# Indicadores SBS por benchmark (codigos oficiales Eurostat)
_INDIC_RETENTION = ["V11110", "V97100", "V97200"]  # empresas activas, tasa nac., tasa mort.
_INDIC_REVENUES  = ["V12110", "V12150", "V16110"]  # turnover, valor anadido, empleados


class EurostatGetter:
    """
    Getter para la API REST v1 de Eurostat.
    Lee la URL directamente de api_endpoint en setup.json y añade filtros como query params.

    Benchmarks cubiertos:
        retention_macro  - Supervivencia de empresas TIC (sbs_na_sca_r2)
        revenues_macro   - Ingresos y valor anadido TIC   (sbs_na_sca_r2)
    """

    def __init__(self):
        with open(_CONFIG_PATH, encoding="utf-8") as f:
            config = json.load(f)
        self._benchmarks = config["benchmarks"]
        self._sectors = config["project"]["sector_focus"]
        self._time = config["project"]["time_range"]
        self._client = APIRequest()

    def _get_url(self, benchmark_key: str) -> str:
        return self._benchmarks[benchmark_key]["data_sources"][0]["api_endpoint"]

    def _build_params(self, indic_sb: list[str]) -> dict:
        print(self._time["start_year"])
        return {
            "nace_r2": self._sectors,
            "indic_sb": indic_sb,
            "sinceTimePeriod": str(self._time["start_year"]),
            "untilTimePeriod": str(self._time["end_year"]),
        }

    def _fetch(self, benchmark_key: str, indic_sb: list[str]) -> dict:
        url = self._get_url(benchmark_key)
        return self._client.get(url, params=self._build_params(indic_sb))

    # ------------------------------------------------------------------
    # Benchmark: retention_macro
    # ------------------------------------------------------------------

    def get_retention_macro(self) -> dict:
        """
        Supervivencia de empresas en sectores TIC (Eurostat SBS).
        Metricas: active_companies (V11110), birth_rate (V97100), death_rate (V97200).
        """
        return self._fetch("retention_macro", _INDIC_RETENTION)

    # ------------------------------------------------------------------
    # Benchmark: revenues_macro
    # ------------------------------------------------------------------

    def get_revenues_macro(self) -> dict:
        """
        Ingresos y valor anadido en sectores TIC (Eurostat SBS).
        Metricas: turnover (V12110), value_added (V12150), employees (V16110).
        """
        return self._fetch("revenues_macro", _INDIC_REVENUES)
