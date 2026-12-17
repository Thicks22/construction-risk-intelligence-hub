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


def cached_point(key, point, previous, checked):
    coordinates = f"{point['lat']:.4f},{point['lon']:.4f}"
    prior = previous.get("_checks", {}).get(key, {})
    if prior.get("coordinates") != coordinates:
        prior = {}
    status = {**prior, "coordinates": coordinates, "name": "NWS forecast · " + point["label"], "checkedAt": checked}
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
        issued = forecast.get("updateTime", forecast.get("updated"))
        last_content = prior.get("lastContentAt")
        if issued != prior.get("issued"):
            last_content = checked
        status.update(ok=True,lastSuccess=checked,lastContentAt=last_content,issued=issued)
        return key, {"coordinates": coordinates, "forecast": forecast, "temperatures": temperatures}, status
    except (OSError, ValueError, KeyError) as error:
        print(f"::warning::{key}: NWS forecast unavailable ({error})", flush=True)
        last = previous.get(key)
        if last and last.get("coordinates") == coordinates:
            latest = datetime.fromisoformat(last["forecast"]["periods"][-1]["endTime"])
            if latest > datetime.now(timezone.utc) - timedelta(days=1):
                return key, last, {**status, "ok":False}
        return key, None, {**status, "ok":False}


def main():
    presets = json.loads((SITE / "weather-locations.json").read_text())
    path = SITE / "weather-forecast.json"
    previous = json.loads(path.read_text()) if path.exists() else {}
    checked = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda entry: cached_point(*entry, previous, checked), presets.items()))
    records = {key: value for key, value, _ in results if value}
    records["_checks"] = {key: status for key, _, status in results}
    path.write_text(json.dumps(records, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
