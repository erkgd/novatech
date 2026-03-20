import json
import os

from utils.request import APIRequest


_CONFIG_PATH = os.path.join(os.path.dirname(__file__), "..", "config", "setup.json")

_MSTI_DATASET  = "MSTI_PUB"  # Main Science & Technology Indicators
_MSTI_FILTERS  = "all"       # todos los paises y sectores disponibles


class OECDGetter:
    """
    Getter para la API SDMX-JSON de la OCDE.
    Construye la URL sustituyendo los placeholders del template en setup.json.

    Benchmarks cubiertos:
        rnd_investment - Gasto en I+D y personal investigador (MSTI_PUB)
    """

    def __init__(self):
        with open(_CONFIG_PATH, encoding="utf-8") as f:
            config = json.load(f)
        self._benchmarks = config["benchmarks"]
        self._time = config["project"]["time_range"]
        self._client = APIRequest()

    def _build_url(self, benchmark_key: str) -> str:
        """
        Sustituye los placeholders del template OECD SDMX:
          {DATAFLOW}  -> MSTI_PUB
          {FILTERS}   -> all
          {startYear} -> time_range.start_year
          {endYear}   -> time_range.end_year
        """
        template = self._benchmarks[benchmark_key]["data_sources"][0]["api_endpoint_template"]
        return (
            template
            .replace("{DATAFLOW}",  _MSTI_DATASET)
            .replace("{FILTERS}",   _MSTI_FILTERS)
            .replace("{startYear}", str(self._time["start_year"]))
            .replace("{endYear}",   str(self._time["end_year"]))
        )

    # ------------------------------------------------------------------
    # Benchmark: rnd_investment
    # ------------------------------------------------------------------

    def get_rnd_investment(self) -> dict:
        """
        Gasto en I+D y personal investigador por pais (OECD MSTI_PUB).
        Metricas: GERD_total, GERD_by_sector, R&D_personnel, productivity_index.
        """
        url = self._build_url("rnd_investment")
        return self._client.get(url)
