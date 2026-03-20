import os

from getters.eurostat_getter import EurostatGetter
from getters.oecd_getter import OECDGetter
from utils.json_to_csv import eurostat_to_df, oecd_to_df, save_csv_split

_DATA_DIR = os.path.join(os.path.dirname(__file__), "data")


def fetch_retention_macro(eurostat: EurostatGetter) -> dict:
    """Supervivencia de empresas TIC por pais y año (Eurostat SBS)."""
    return {"eurostat": eurostat.get_retention_macro()}


def fetch_revenues_macro(eurostat: EurostatGetter) -> dict:
    """Ingresos y valor anadido del sector TIC por pais y año (Eurostat SBS)."""
    return {"eurostat": eurostat.get_revenues_macro()}


def fetch_rnd_investment(oecd: OECDGetter) -> dict:
    """Gasto en I+D y personal investigador por pais y año (OECD MSTI_PUB)."""
    return {"oecd": oecd.get_rnd_investment()}


def main():
    os.makedirs(_DATA_DIR, exist_ok=True)

    eurostat = EurostatGetter()
    oecd = OECDGetter()

    print("=== Benchmark: retention_macro ===")
    retention = fetch_retention_macro(eurostat)
    df = eurostat_to_df(retention["eurostat"])
    save_csv_split(df, os.path.join(_DATA_DIR, "retention_macro"), "indic_sb_label")

    print("=== Benchmark: revenues_macro ===")
    revenues = fetch_revenues_macro(eurostat)
    df = eurostat_to_df(revenues["eurostat"])
    save_csv_split(df, os.path.join(_DATA_DIR, "revenues_macro"), "indic_sb_label")

    print("=== Benchmark: rnd_investment ===")
    rnd = fetch_rnd_investment(oecd)
    df = oecd_to_df(rnd["oecd"])
    save_csv_split(df, os.path.join(_DATA_DIR, "rnd_investment"), "MEASURE_label")

    print("Done.")

if __name__ == "__main__":
    main()
