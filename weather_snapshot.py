"""Publish official NWS forecasts for the public presets through the Pages refresh."""
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

from refresh import download

SITE = Path(__file__).resolve().parent / "site"
API = "https://api.weather.gov"
NWS_GRID = re.compile(r"https://api\.weather\.gov/gridpoints/[A-Z]+/-?\d+,-?\d+")


def read_properties(url):
    return json.loads(download(url, accept="application/geo+json", timeout=12, retry_delays=()))["properties"]


def cached_point(key, point, previous):
    coordinates = f"{point['lat']:.4f},{point['lon']:.4f}"
    try:
        info = read_properties(f"{API}/points/{coordinates}")
        grid = info["forecastGridData"]
        if not NWS_GRID.fullmatch(grid):
            raise ValueError("Unrecognized NWS grid endpoint")
        forecast = read_properties(grid + "/forecast")
        if not forecast["periods"] or not forecast.get("updateTime", forecast.get("updated")):
            raise ValueError("NWS forecast is empty or undated")
        try:
            raw = read_properties(grid)
            temperatures = {name: raw[name] for name in ("maxTemperature", "minTemperature") if name in raw}
        except (OSError, ValueError, KeyError) as error:
            temperatures = {}
            print(f"{key}: optional NWS temperature grids unavailable ({error})", flush=True)
        print(f"{key}: {grid}, {len(forecast['periods'])} forecast periods", flush=True)
        return key, {"coordinates": coordinates, "forecast": forecast, "temperatures": temperatures}
    except (OSError, ValueError, KeyError) as error:
        print(f"::warning::{key}: NWS forecast unavailable ({error})", flush=True)
        last = previous.get(key)
        if last and last.get("coordinates") == coordinates:
            latest = datetime.fromisoformat(last["forecast"]["periods"][-1]["endTime"])
            if latest > datetime.now(timezone.utc) - timedelta(days=1):
                return key, last
        return key, None


def main():
    presets = json.loads((SITE / "weather-locations.json").read_text())
    path = SITE / "weather-forecast.json"
    previous = json.loads(path.read_text()) if path.exists() else {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        records = dict(pool.map(lambda entry: cached_point(*entry, previous), presets.items()))
    path.write_text(json.dumps({key: value for key, value in records.items() if value}, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
