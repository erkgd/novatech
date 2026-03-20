import os

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# Bundle corporativo Endesa (proxy con inspeccion SSL).
# Se puede sobreescribir definiendo la variable de entorno REQUESTS_CA_BUNDLE.
_DEFAULT_CA_BUNDLE = r"C:\Users\ES06278677E\certs\endesa_bundle.pem"
_CA_BUNDLE = os.environ.get("REQUESTS_CA_BUNDLE", _DEFAULT_CA_BUNDLE)


class APIRequest:
    """Cliente HTTP reutilizable con reintentos y manejo de errores."""

    def __init__(self, timeout: int = 30, retries: int = 3):
        self.timeout = timeout
        self.session = requests.Session()
        self.session.verify = _CA_BUNDLE
        retry_strategy = Retry(
            total=retries,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504],
        )
        adapter = HTTPAdapter(max_retries=retry_strategy)
        self.session.mount("https://", adapter)
        self.session.mount("http://", adapter)

    def get(self, url: str, params: dict = None) -> dict:
        response = self.session.get(url, params=params, timeout=self.timeout)
        response.raise_for_status()
        return response.json()
